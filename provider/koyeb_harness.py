"""
providers/koyeb_harness.py
──────────────────────────
Koyeb Sandbox Harness
• Isolation: Ephemeral containerized environments on Koyeb infrastructure
• Security: No persistent state, controlled lifecycle, EU data residency option
• Key differentiator: Easiest EU GDPR compliance story; joining Mistral AI ecosystem
• SDK: pip install koyeb-sdk (Python Sandbox SDK)

Note: Koyeb is joining Mistral AI — this is the play for EU-regulated startups.
Docs: https://www.koyeb.com/docs/sandboxes
"""

from __future__ import annotations

import os
import time
from typing import Optional

from core.base_harness import BaseSandboxHarness, ExecutionResult, SecurityConfig


class KoyebHarness(BaseSandboxHarness):
    DISPLAY_NAME = "Koyeb (Ephemeral containers, EU)"
    REQUIRED_ENV_VAR = "KOYEB_API_KEY"

    # Security hardening for Koyeb sandboxes
    # Koyeb uses ephemeral containers — state is wiped on sandbox termination
    SANDBOX_CONFIG = {
        "region": os.getenv("KOYEB_REGION", "fra"),  # fra=Frankfurt for EU residency
        "instance_type": "nano",   # smallest footprint — principle of least privilege
    }

    def __init__(self, security_config: Optional[SecurityConfig] = None):
        super().__init__(security_config)
        self._sandbox = None

    async def init(self) -> None:
        """
        Create a Koyeb sandbox via the Python SDK.
        Sandboxes are ephemeral — no state persists between sessions.
        """
        try:
            from koyeb.sandbox import Sandbox
        except ImportError:
            raise ImportError(
                "Koyeb SDK not installed. Run: pip install koyeb-sdk\n"
                "Note: The Koyeb Python Sandbox SDK is in beta."
            )

        self._sandbox = await Sandbox.create(
            api_key=os.environ["KOYEB_API_KEY"],
            region=self.SANDBOX_CONFIG["region"],
            instance_type=self.SANDBOX_CONFIG["instance_type"],
            # Koyeb sandboxes use the default sandbox image (Ubuntu 22.04 + Python 3)
            # Custom images can be specified for pre-installed deps
        )

        # Wait for the sandbox to be ready + TCP proxy available
        await self._sandbox.wait()

        self._sandbox_id = self._sandbox.id
        self._initialized = True

    async def execute(
        self,
        code: str,
        data_files: Optional[dict[str, bytes]] = None,
        install_packages: Optional[list[str]] = None,
    ) -> ExecutionResult:
        if not self._initialized or self._sandbox is None:
            raise RuntimeError("Sandbox not initialized.")

        t0 = time.perf_counter()

        # ── Upload data files ─────────────────────────────────────────────
        if data_files:
            for filename, content in data_files.items():
                await self._sandbox.fs.mkdir("/sandbox/data", parents=True, exist_ok=True)
                await self._sandbox.fs.write(
                    f"/sandbox/data/{filename}", content
                )

        # ── Create output directory ────────────────────────────────────────
        await self._sandbox.run("mkdir -p /sandbox/output")

        # ── Install packages ───────────────────────────────────────────────
        if install_packages:
            pkg_str = " ".join(install_packages)
            install_result = await self._sandbox.run(
                f"pip install -q {pkg_str} "
                f"--index-url {self.security_config.pip_index_url}"
            )

        # ── Write and execute code ─────────────────────────────────────────
        code_path = "/sandbox/task.py"
        await self._sandbox.fs.write(code_path, code.encode())

        result = await self._sandbox.run(
            f"python3 {code_path}",
            timeout=self.security_config.execution_timeout_seconds,
        )

        # ── Collect artifacts ──────────────────────────────────────────────
        artifacts: dict[str, bytes] = {}
        try:
            entries = await self._sandbox.fs.list("/sandbox/output")
            for entry in entries:
                data = await self._sandbox.fs.read(entry.path)
                artifacts[entry.name] = data
        except Exception:
            pass

        duration_ms = (time.perf_counter() - t0) * 1000

        return ExecutionResult(
            stdout=result.stdout or "",
            stderr=result.stderr or "",
            exit_code=result.exit_code,
            artifacts=artifacts,
            duration_ms=duration_ms,
            sandbox_id=self._sandbox_id,
            provider="koyeb",
        )

    async def teardown(self) -> None:
        """
        Delete the Koyeb sandbox. All ephemeral state is destroyed.
        Koyeb also auto-deletes sandboxes that exceed their TTL.
        """
        if self._sandbox is not None:
            try:
                await self._sandbox.delete()
            except Exception:
                pass
            self._sandbox = None
            self._initialized = False


# ══════════════════════════════════════════════════════════════════════════════
# FOUNDER'S FRICTION REPORT — Koyeb
# ══════════════════════════════════════════════════════════════════════════════
FOUNDERS_REPORT = """
## Koyeb — Founder's Friction Report

### The "Untrusted Code" Problem It Solves
Koyeb's strategic differentiator is its **EU data residency story**. It's joining
Mistral AI, meaning it becomes the native sandbox for Mistral-powered agents in
regulated European markets (GDPR, DORA, financial data directives).

For founders building in fintech, health, or legal AI in Europe, this is the
sandbox story that actually survives a compliance review:

• **Data residency**: Deploy in Frankfurt (`fra`) to guarantee all execution
  happens on EU soil. Customer financial data never leaves the EU.

• **Ephemeral by contract**: Koyeb sandboxes are explicitly ephemeral per their
  API contract, not just "we promise we'll clean up." This makes GDPR data
  minimization compliance auditable.

• **No host FS exposure**: Koyeb's sandbox model provides no volume mounts
  to the underlying host. Agent code cannot traverse outside `/sandbox/`.

• **Mistral AI integration path**: As Koyeb + Mistral merge, expect tight
  integration between le Chat, Mistral models, and Koyeb sandbox execution.
  For EU founders, this is the vertically integrated stack.

### vs. Raw Docker on a VPS
| Risk | Self-hosted VPS | Koyeb |
|------|----------------|-------|
| EU data residency audit trail | ⚠️ Manual setup | ✅ Native |
| GDPR data deletion compliance | ⚠️ Build yourself | ✅ Ephemeral |
| Container escape → host access | ⚠️ Possible | ✅ Managed infra boundary |
| DevOps overhead | ⚠️ High | ✅ Zero |

### Production Deployment Steps
1. `pip install koyeb-sdk` and create an account at koyeb.com
2. Set `KOYEB_API_KEY` from your Koyeb dashboard
3. Set `KOYEB_REGION=fra` for EU data residency (Frankfurt)
4. For production: create a custom sandbox image with deps pre-installed
5. Implement TTL: set a max sandbox age and auto-delete in teardown
6. For GDPR audits: log sandbox lifecycle events to your audit system
7. Contact Koyeb enterprise for DPA (Data Processing Agreement) documentation
"""