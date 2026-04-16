"""
providers/alibaba_harness.py
─────────────────────────────
Alibaba OpenSandbox Harness
• Isolation: OpenSandbox VM with seccomp + namespace layers
• Security: Allowlist-based network, process-level syscall filtering
• Key differentiator: Best for APAC deployments, China data residency, OSS fork option
• SDK: pip install opensandbox (from Alibaba GitHub: alibaba/OpenSandbox)

Docs: https://github.com/alibaba/OpenSandbox/tree/main/sdks
"""

from __future__ import annotations

import os
import time
import json
from typing import Optional

from core.base_harness import BaseSandboxHarness, ExecutionResult, SecurityConfig


class AlibabaHarness(BaseSandboxHarness):
    DISPLAY_NAME = "Alibaba OpenSandbox (APAC)"
    REQUIRED_ENV_VAR = "ALIBABA_ACCESS_KEY_ID"  # also needs ALIBABA_ACCESS_KEY_SECRET

    # OpenSandbox security hardening config
    # Maps to the OpenSandbox SecurityPolicy spec
    SECURITY_POLICY = {
        "network": {
            "mode": "allowlist",
            "allowed_hosts": [],        # empty = no internet; add PyPI for install phase
            "blocked_ports": list(range(1, 1024)),  # block all privileged ports
        },
        "filesystem": {
            "readonly_paths": ["/etc", "/usr", "/bin", "/sbin", "/lib"],
            "writable_paths": ["/sandbox", "/tmp"],
            "hidden_paths": ["/proc/1", "/sys/kernel"],
        },
        "process": {
            "no_new_privileges": True,
            "drop_capabilities": [
                "CAP_SYS_ADMIN", "CAP_NET_ADMIN", "CAP_SYS_PTRACE",
                "CAP_SYS_MODULE", "CAP_SYS_RAWIO", "CAP_MKNOD",
            ],
            "seccomp_profile": "restricted",  # blocks ~300 dangerous syscalls
        },
        "resources": {
            "memory_mb": 512,
            "cpu_cores": 1.0,
            "pids_limit": 64,           # limits fork bombs
            "disk_mb": 1024,
        },
    }

    def __init__(self, security_config: Optional[SecurityConfig] = None):
        super().__init__(security_config)
        self._client = None
        self._sandbox_id_internal = None

    async def init(self) -> None:
        """
        Create an OpenSandbox instance via Alibaba Cloud SDK.
        OpenSandbox is also available as a self-hosted OSS deployment.
        """
        try:
            # OpenSandbox Python SDK (from alibaba/OpenSandbox repo)
            from opensandbox import SandboxClient, SandboxConfig
        except ImportError:
            raise ImportError(
                "Alibaba OpenSandbox SDK not installed.\n"
                "Install from: pip install opensandbox\n"
                "Or clone: https://github.com/alibaba/OpenSandbox/tree/main/sdks"
            )

        config = SandboxConfig(
            access_key_id=os.environ["ALIBABA_ACCESS_KEY_ID"],
            access_key_secret=os.environ.get("ALIBABA_ACCESS_KEY_SECRET", ""),
            region=os.getenv("ALIBABA_REGION", "cn-hangzhou"),  # default APAC region
            security_policy=self.SECURITY_POLICY,
        )

        self._client = SandboxClient(config)
        response = await self._client.create_sandbox(
            runtime="python3.11",
            timeout_seconds=self.security_config.execution_timeout_seconds,
            tags={"project": "sandbox-showdown", "env": "demo"},
        )

        self._sandbox_id_internal = response.sandbox_id
        self._sandbox_id = response.sandbox_id
        self._initialized = True

        # Wait for sandbox to enter RUNNING state
        await self._client.wait_for_ready(
            sandbox_id=self._sandbox_id_internal,
            timeout=30,
        )

    async def execute(
        self,
        code: str,
        data_files: Optional[dict[str, bytes]] = None,
        install_packages: Optional[list[str]] = None,
    ) -> ExecutionResult:
        if not self._initialized or self._client is None:
            raise RuntimeError("Sandbox not initialized.")

        t0 = time.perf_counter()
        sandbox_id = self._sandbox_id_internal

        # ── Upload data files ─────────────────────────────────────────────
        if data_files:
            for filename, content in data_files.items():
                await self._client.upload_file(
                    sandbox_id=sandbox_id,
                    remote_path=f"/sandbox/data/{filename}",
                    content=content,
                )

        # ── Install packages (with PyPI temporarily allowed) ──────────────
        # OpenSandbox supports dynamic network policy updates
        if install_packages:
            await self._client.update_network_policy(
                sandbox_id=sandbox_id,
                allowed_hosts=["pypi.org", "files.pythonhosted.org"],
            )
            pkg_str = " ".join(install_packages)
            await self._client.exec(
                sandbox_id=sandbox_id,
                command=f"pip install -q {pkg_str}",
            )
            # Re-lock network after install — no internet for execution phase
            await self._client.update_network_policy(
                sandbox_id=sandbox_id,
                allowed_hosts=[],  # full block
            )

        # ── Execute code ───────────────────────────────────────────────────
        await self._client.exec(
            sandbox_id=sandbox_id,
            command="mkdir -p /sandbox/output",
        )

        exec_result = await self._client.exec_code(
            sandbox_id=sandbox_id,
            code=code,
            language="python",
            timeout=self.security_config.execution_timeout_seconds,
        )

        # ── Collect artifacts ──────────────────────────────────────────────
        artifacts: dict[str, bytes] = {}
        try:
            file_list = await self._client.list_files(
                sandbox_id=sandbox_id,
                path="/sandbox/output",
            )
            for f in file_list:
                data = await self._client.download_file(
                    sandbox_id=sandbox_id,
                    remote_path=f.path,
                )
                artifacts[f.name] = data
        except Exception:
            pass

        duration_ms = (time.perf_counter() - t0) * 1000

        return ExecutionResult(
            stdout=exec_result.stdout or "",
            stderr=exec_result.stderr or "",
            exit_code=exec_result.exit_code,
            artifacts=artifacts,
            duration_ms=duration_ms,
            sandbox_id=self._sandbox_id,
            provider="alibaba",
        )

    async def teardown(self) -> None:
        """
        Destroy the OpenSandbox VM. All resources are released.
        OSS option: self-hosted OpenSandbox can be deployed on Alibaba Cloud ECS or K8s.
        """
        if self._client is not None and self._sandbox_id_internal is not None:
            try:
                await self._client.delete_sandbox(self._sandbox_id_internal)
            except Exception:
                pass
            self._client = None
            self._sandbox_id_internal = None
            self._initialized = False


# ══════════════════════════════════════════════════════════════════════════════
# FOUNDER'S FRICTION REPORT — Alibaba OpenSandbox
# ══════════════════════════════════════════════════════════════════════════════
FOUNDERS_REPORT = """
## Alibaba OpenSandbox — Founder's Friction Report

### The "Untrusted Code" Problem It Solves
Alibaba OpenSandbox is the only option here that's **open source**. For founders
who need to self-host due to data sovereignty, compliance, or cost at scale,
they can fork and run OpenSandbox on their own cloud.

Security architecture:
• **Layered isolation**: VM-level isolation + namespace separation + seccomp.
  The seccomp profile blocks ~300 dangerous syscalls at the kernel level.
  Even if an agent crafts a kernel exploit, it cannot execute the syscall.

• **Dynamic network policy**: Unlike most sandboxes, OpenSandbox lets you
  lock/unlock network access programmatically during execution. Install packages
  with PyPI access, then revoke it before running untrusted code. This prevents
  exfiltration via installed libraries.

• **PID limits**: `pids_limit=64` prevents fork bombs. A malicious `os.fork()`
  loop exhausts PID space and is killed, not the host.

• **OSS escape hatch**: If Alibaba's cloud is unavailable, you deploy the open
  source version on your own Kubernetes cluster. No vendor lock-in for the
  security-critical isolation layer.

### vs. Raw Docker
| Risk | Raw Docker | OpenSandbox |
|------|-----------|-------------|
| Dangerous syscalls (ptrace, mknod) | ⚠️ Available | ✅ Blocked via seccomp |
| Fork bomb crashes host | ⚠️ Yes | ✅ PID limits |
| Agent installs + phones home | ⚠️ Possible | ✅ Network locked during exec |
| Self-host option | ❌ You manage | ✅ OSS, K8s-native |

### Production Deployment Steps
1. Option A (Cloud): Create Alibaba Cloud account, enable OpenSandbox service
2. Option B (Self-host): Clone alibaba/OpenSandbox, deploy via Helm chart
3. Set `ALIBABA_ACCESS_KEY_ID` + `ALIBABA_ACCESS_KEY_SECRET` in vault
4. Choose region: `cn-hangzhou` (China), `ap-southeast-1` (APAC)
5. Customize `SECURITY_POLICY` above — start with most restrictive, open as needed
6. For production pip installs: pre-bake a sandbox image with deps to avoid
   the network-open-for-install pattern
7. Enable OpenSandbox audit logging for compliance trail
"""