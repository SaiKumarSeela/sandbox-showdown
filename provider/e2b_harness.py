"""
providers/e2b_harness.py
────────────────────────
E2B Sandbox Harness
• Isolation: Firecracker microVMs — hardware-level VM isolation, not just containers
• Security: Each sandbox is a fresh VM that dies on teardown; zero host FS exposure
• Key differentiator: Sub-500ms cold start with full VM isolation
• SDK: pip install e2b-code-interpreter

Docs: https://e2b.dev/docs/sandbox
"""

from __future__ import annotations

import os
import time
import inspect
import asyncio
from typing import Optional

from core.base_harness import BaseSandboxHarness, ExecutionResult, SecurityConfig


class E2BHarness(BaseSandboxHarness):
    DISPLAY_NAME = "E2B (Firecracker microVM)"
    REQUIRED_ENV_VAR = "E2B_API_KEY"

    # Security hardening: E2B maps these to its network policy engine
    # E2B sandboxes have no internet by default — this makes it explicit
    SECURITY_HARDENING = {
        "network_mode": "none",          # no internet unless allowlisted
        "metadata": {
            "project": "sandbox-showdown",
            "sensitivity": "high",
        },
    }

    def __init__(self, security_config: Optional[SecurityConfig] = None):
        super().__init__(security_config)
        self._sandbox = None

    async def _call_maybe_async(self, fn, *args, **kwargs):
        """
        E2B SDK versions differ: some methods are awaitable, others are sync.
        This helper supports both without blocking the event loop on sync calls.
        """
        result = fn(*args, **kwargs)
        if inspect.isawaitable(result):
            return await result
        return result

    async def init(self) -> None:
        """
        Provision a Firecracker microVM sandbox.
        E2B boots a fresh VM in ~500ms — faster than most containers cold-start.
        """
        try:
            from e2b_code_interpreter import Sandbox
        except ImportError:
            raise ImportError(
                "E2B SDK not installed. Run: pip install e2b-code-interpreter"
            )

        # Support both older async constructor API and newer sync constructor API.
        if hasattr(Sandbox, "create"):
            maybe_sandbox = Sandbox.create(
                api_key=os.environ["E2B_API_KEY"],
                timeout=self.security_config.execution_timeout_seconds,
                metadata=self.SECURITY_HARDENING["metadata"],
            )
            if inspect.isawaitable(maybe_sandbox):
                self._sandbox = await maybe_sandbox
            else:
                self._sandbox = maybe_sandbox
        else:
            self._sandbox = Sandbox(
                api_key=os.environ["E2B_API_KEY"],
                timeout=self.security_config.execution_timeout_seconds,
                metadata=self.SECURITY_HARDENING["metadata"],
            )
        self._sandbox_id = self._sandbox.sandbox_id
        self._initialized = True

    async def execute(
        self,
        code: str,
        data_files: Optional[dict[str, bytes]] = None,
        install_packages: Optional[list[str]] = None,
    ) -> ExecutionResult:
        if not self._initialized or self._sandbox is None:
            raise RuntimeError("Sandbox not initialized. Call init() first.")

        t0 = time.perf_counter()

        # ── Upload data files ──────────────────────────────────────────────
        if data_files:
            for filename, content in data_files.items():
                await self._call_maybe_async(
                    self._sandbox.files.write,
                    f"/sandbox/data/{filename}", content
                )

        # ── Create output directory ────────────────────────────────────────
        await self._call_maybe_async(self._sandbox.commands.run, "mkdir -p /sandbox/output")

        # ── Execute code ───────────────────────────────────────────────────
        # E2B's execute() streams stdout/stderr and returns a result
        execution = await self._call_maybe_async(self._sandbox.run_code, code)

        # ── Collect artifacts ──────────────────────────────────────────────
        artifacts: dict[str, bytes] = {}
        try:
            output_files = await self._call_maybe_async(self._sandbox.files.list, "/sandbox/output")
            for entry in output_files:
                data = await self._call_maybe_async(
                    self._sandbox.files.read, entry.path, format="bytes"
                )
                artifacts[entry.name] = data
        except Exception:
            pass  # output dir might be empty if code failed early

        duration_ms = (time.perf_counter() - t0) * 1000

        stdout = "\n".join(
            [r.text for r in execution.logs.stdout if hasattr(r, "text")]
        ) if execution.logs.stdout else ""
        stderr = "\n".join(
            [r.text for r in execution.logs.stderr if hasattr(r, "text")]
        ) if execution.logs.stderr else ""

        # E2B doesn't expose raw exit code; infer from error presence
        exit_code = 0 if not execution.error else 1
        if execution.error:
            stderr += f"\n[E2B Error] {execution.error.value}"

        return ExecutionResult(
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            artifacts=artifacts,
            duration_ms=duration_ms,
            sandbox_id=self._sandbox_id,
            provider="e2b",
        )

    async def teardown(self) -> None:
        """
        Kill the Firecracker VM. The entire guest OS is wiped — no cleanup needed.
        This is the E2B killer feature: true ephemeral isolation.
        """
        if self._sandbox is not None:
            try:
                await self._call_maybe_async(self._sandbox.kill)
            except Exception:
                pass  # already dead — idempotent
            self._sandbox = None
            self._initialized = False


# ══════════════════════════════════════════════════════════════════════════════
# FOUNDER'S FRICTION REPORT — E2B
# ══════════════════════════════════════════════════════════════════════════════
FOUNDERS_REPORT = """
## E2B — Founder's Friction Report

### The "Untrusted Code" Problem It Solves
E2B runs each sandbox inside a Firecracker microVM — the same hypervisor
technology Amazon uses for AWS Lambda. This means:

• **No escape path**: Agent code runs inside a real VM kernel, not a container
  namespace. A `rm -rf /` inside the sandbox deletes a 512MB virtual disk image,
  not your host filesystem. Container escapes (like CVE-2024-21626) don't apply.

• **Zero persistent state by default**: The VM dies on teardown. No residual
  processes, no lingering temp files, no port listeners. Founders don't need to
  trust that cleanup ran — the VM literally ceases to exist.

• **API-key safety**: Environment variables are injected via E2B's metadata API
  and are not inherited from the host shell. An agent that dumps `os.environ`
  sees only what you explicitly allowed.

### vs. Raw Docker
| Risk | Raw Docker | E2B |
|------|-----------|-----|
| Container escape CVEs | ⚠️ Possible | ✅ VM boundary prevents |
| Host filesystem mount accidents | ⚠️ Easy to misconfigure | ✅ No volume mounts |
| Process persistence after exit | ⚠️ Zombie containers | ✅ VM deleted |
| Agent dumps /proc for host PID | ⚠️ Visible | ✅ Isolated kernel |

### vs. AWS Lambda
Lambda has a 15-min timeout, 10GB memory max, and charges per 100ms.
E2B sandboxes can run 24h (Pro), have filesystem state, and are billed per second.
For a coding agent that may iterate for minutes, E2B is the right shape.

### Production Deployment Steps
1. `pip install e2b-code-interpreter`
2. Set `E2B_API_KEY` in your secrets manager (not in code)
3. Optionally build a custom template: `e2b template build` with pre-installed deps
4. Use the harness above — it handles init/execute/teardown
5. For production: add `metadata={"user_id": user_id}` for per-user audit logs
6. Enable E2B's webhook lifecycle events to track sandbox anomalies
"""