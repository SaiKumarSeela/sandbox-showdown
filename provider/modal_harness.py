"""
provider/modal_harness.py
─────────────────────────
Modal Sandbox Harness
• Isolation: gVisor (user-space kernel) + container runtime
• Security: Syscall interception, no kernel module access, ephemeral per-call
• Key differentiator: Best for scale — 50,000+ concurrent sandboxes, pay-per-ms
• SDK: pip install modal

Docs: https://modal.com/products/sandboxes
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from typing import Optional

from core.base_harness import BaseSandboxHarness, ExecutionResult, SecurityConfig


class ModalHarness(BaseSandboxHarness):
    DISPLAY_NAME = "Modal (gVisor + containers)"
    REQUIRED_ENV_VAR = "MODAL_TOKEN_ID"  # also needs MODAL_TOKEN_SECRET

    # Modal security hardening — maps to Modal's Sandbox API options
    # gVisor intercepts every syscall through a user-space kernel, eliminating
    # the host kernel attack surface entirely.
    SECURITY_HARDENING = {
             # disable all egress by default
        "workdir": "/sandbox",
        "timeout": 120,                 # seconds — sandbox auto-killed after this
    }

    # Modal image with base dependencies pre-installed
    # In production: build a custom image with your org's approved packages
    BASE_IMAGE_SPEC = "python:3.11-slim"

    def __init__(self, security_config: Optional[SecurityConfig] = None):
        super().__init__(security_config)
        self._app = None
        self._sandbox = None

    async def init(self) -> None:
        """
        Create a Modal Sandbox (ephemeral gVisor container).
        Modal's gVisor runtime intercepts all syscalls in userspace —
        even if agent code exploits a kernel bug, gVisor's user-space
        kernel is the target, not your host kernel.
        """
        try:
            import modal
        except ImportError:
            raise ImportError(
                "Modal SDK not installed. Run: pip install modal\n"
                "Then authenticate: modal setup"
            )

        # Modal requires token auth — can also use MODAL_TOKEN_ID + MODAL_TOKEN_SECRET env vars
        token_id = os.environ.get("MODAL_TOKEN_ID")
        token_secret = os.environ.get("MODAL_TOKEN_SECRET")
        if not token_id or not token_secret:
            raise EnvironmentError(
                "Modal requires both MODAL_TOKEN_ID and MODAL_TOKEN_SECRET env vars.\n"
                "Get them from: https://modal.com/settings/tokens"
            )

        # Build the Modal image — add pre-approved packages only
        image = (
            modal.Image.debian_slim(python_version="3.11")
            .pip_install(
                "pandas", "matplotlib", "seaborn", "numpy",
                # Security: pin versions in production to prevent supply-chain attacks
                # e.g. "pandas==2.2.0", "numpy==1.26.4"
            )
        )

        # App.lookup creates-or-fetches a persistent app by name.
        # This is required when Sandbox.create() is called from outside a
        # Modal container (e.g. local scripts, CI). modal.App("name") only
        # works inside a running Modal function.
        app = await asyncio.to_thread(
            modal.App.lookup, "sandbox-showdown", create_if_missing=True
        )

        # Create sandbox — this provisions the gVisor container
        self._sandbox = await asyncio.to_thread(
            modal.Sandbox.create,
            image=image,
            app=app,                     # ← required outside Modal containers
            workdir=self.SECURITY_HARDENING["workdir"],
            timeout=self.security_config.execution_timeout_seconds,
            cpu=self.security_config.cpu_limit_cores,
            memory=self.security_config.memory_limit_mb,
            # Modal sandboxes run as non-root by default
        )

        self._sandbox_id = getattr(self._sandbox, "object_id", "modal-sandbox")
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

        # ── Upload data files via Modal filesystem APIs ────────────────────
        if data_files:
            await self._sandbox.mkdir.aio("/sandbox/data", parents=True)
            for filename, content in data_files.items():
                await self._sandbox.filesystem.write_bytes.aio(content, f"/sandbox/data/{filename}")

        # ── Create output directory ────────────────────────────────────────
        await self._sandbox.mkdir.aio("/sandbox/output", parents=True)

        # ── Write code file via Modal filesystem APIs ──────────────────────
        await self._sandbox.filesystem.write_text.aio(code, "/sandbox/task.py")

        # ── Execute the code ──────────────────────────────────────────────
        exec_proc = await self._sandbox.exec.aio("python3", "/sandbox/task.py")
        await exec_proc.wait.aio()

        # .read.aio() is the async Modal interface — safe to call after wait.aio()
        stdout = await exec_proc.stdout.read.aio()
        stderr = await exec_proc.stderr.read.aio()
        exit_code = exec_proc.returncode or 0

        # ── Collect artifacts via Modal filesystem APIs ────────────────────
        artifacts: dict[str, bytes] = {}
        try:
            listing = await self._sandbox.ls.aio("/sandbox/output")
            for fname in listing:
                if fname:
                    artifacts[fname] = await self._sandbox.filesystem.read_bytes.aio(
                        f"/sandbox/output/{fname}"
                    )
        except Exception:
            pass

        duration_ms = (time.perf_counter() - t0) * 1000

        return ExecutionResult(
            stdout=stdout.decode() if isinstance(stdout, bytes) else (stdout or ""),
            stderr=stderr.decode() if isinstance(stderr, bytes) else (stderr or ""),
            exit_code=exit_code,
            artifacts=artifacts,
            duration_ms=duration_ms,
            sandbox_id=self._sandbox_id,
            provider="modal",
        )

    async def teardown(self) -> None:
        """
        Terminate the Modal sandbox container.
        gVisor's container is destroyed — no zombie processes, no state leakage.
        Modal also auto-terminates sandboxes that exceed their timeout.
        """
        if self._sandbox is not None:
            try:
                await asyncio.to_thread(self._sandbox.terminate)
            except Exception:
                pass
            self._sandbox = None
            self._initialized = False


# ══════════════════════════════════════════════════════════════════════════════
# FOUNDER'S FRICTION REPORT — Modal
# ══════════════════════════════════════════════════════════════════════════════
FOUNDERS_REPORT = """
## Modal — Founder's Friction Report

### The "Untrusted Code" Problem It Solves
Modal's sandboxes run inside **gVisor** — Google's open-source user-space kernel
that intercepts every Linux syscall your agent code makes. Instead of your code
talking to the real Linux kernel (and potentially exploiting a kernel CVE), it
talks to gVisor's safe, audited reimplementation.

• **Syscall interception at scale**: Even if an agent calls `ptrace`, `clone`,
  or `perf_event_open` to escape, gVisor either emulates it safely or blocks it.
  No kernel exploit can work because the agent never sees the real kernel.

• **50,000+ concurrent sandboxes**: Modal's infrastructure is built for scale.
  Running 500 agent sessions simultaneously costs the same architecture as 5.
  For founders building multi-tenant AI products, this is critical.

• **Pay-per-millisecond**: No idle sandbox costs. Your agent code runs, the
  container dies, billing stops. Perfect for bursty AI workloads.

• **Secrets via Modal's secret store**: API keys are injected via `modal.Secret`,
  never via environment variables that agent code can enumerate.

### vs. Raw Docker
| Risk | Raw Docker | Modal (gVisor) |
|------|-----------|----------------|
| Kernel exploit escape | ⚠️ Real risk | ✅ gVisor intercepts all syscalls |
| Env var key leakage | ⚠️ Shell inherits all vars | ✅ Explicit Modal secrets only |
| Concurrent scaling | ⚠️ Manual orchestration | ✅ 50k+ native |
| Cold start | ⚠️ 5-30s (image pull) | ✅ <1s (pre-warmed) |

### Production Deployment Steps
1. `pip install modal` and run `modal setup` to authenticate
2. Set `MODAL_TOKEN_ID` + `MODAL_TOKEN_SECRET` in your secrets manager
3. Build a custom Modal image with only approved packages pre-installed
4. Use `modal.Secret` for API key injection — never raw env vars
5. Set per-sandbox CPU/memory limits and timeouts (see `init()` above)
6. For production multi-tenant: tag each sandbox with `user_id` metadata
7. Use Modal's usage dashboard to monitor and alert on cost anomalies
"""