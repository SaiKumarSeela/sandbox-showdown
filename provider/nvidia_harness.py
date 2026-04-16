"""
providers/nvidia_harness.py
───────────────────────────
NVIDIA OpenShell Harness
• Isolation: OpenShell with GPU namespace isolation + container runtime
• Security: CUDA context isolation, GPU memory partition, no cross-tenant GPU access
• Key differentiator: Only sandbox with first-class GPU support for ML agent workflows
• SDK: pip install nvidia-openshell-sdk (from NVIDIA developer portal)

Docs: https://docs.nvidia.com/openshell/get-started
"""

from __future__ import annotations

import os
import time
from typing import Optional

from core.base_harness import BaseSandboxHarness, ExecutionResult, SecurityConfig


class NvidiaHarness(BaseSandboxHarness):
    DISPLAY_NAME = "NVIDIA OpenShell (GPU-accelerated)"
    REQUIRED_ENV_VAR = "NVIDIA_OPENSHELL_API_KEY"

    # OpenShell security configuration
    # GPU namespacing ensures agent code cannot access other tenants' GPU memory
    OPENSHELL_CONFIG = {
        "runtime": "nvidia",
        "gpu": {
            "enabled": os.getenv("NVIDIA_GPU_ENABLED", "false").lower() == "true",
            "device": os.getenv("NVIDIA_GPU_DEVICE", "0"),
            "memory_limit_mb": int(os.getenv("NVIDIA_GPU_MEMORY_MB", "4096")),
            "mig_enabled": False,  # Multi-Instance GPU — enable for H100 in production
        },
        "security": {
            "no_host_ipc": True,        # Blocks IPC namespace sharing with host
            "no_host_network": True,    # Forces network isolation
            "read_only_rootfs": False,  # Agent needs to write to /sandbox
            "seccomp_profile": "nvidia-restricted",
            "user": "sandbox",          # Non-root execution
        },
        "resources": {
            "memory_mb": 4096,          # More memory for ML workloads
            "cpu_cores": 2.0,
            "timeout_seconds": 300,     # Longer timeout for ML jobs
        },
    }

    def __init__(self, security_config: Optional[SecurityConfig] = None):
        super().__init__(security_config)
        self._shell = None
        self._session_token = None

    async def init(self) -> None:
        """
        Initialize an NVIDIA OpenShell session.
        OpenShell provides GPU namespace isolation — each session has its own
        CUDA context that cannot access other sessions' GPU memory.
        """
        try:
            from nvidia.openshell import OpenShellClient, ShellConfig
        except ImportError:
            raise ImportError(
                "NVIDIA OpenShell SDK not installed.\n"
                "Install: pip install nvidia-openshell-sdk\n"
                "Or see: https://docs.nvidia.com/openshell/get-started"
            )

        client = OpenShellClient(
            api_key=os.environ["NVIDIA_OPENSHELL_API_KEY"],
            endpoint=os.getenv(
                "NVIDIA_OPENSHELL_ENDPOINT",
                "https://api.openshell.nvidia.com"
            ),
        )

        config = ShellConfig(
            image="nvcr.io/nvidia/python:3.11-slim",
            gpu_config=self.OPENSHELL_CONFIG["gpu"] if self.OPENSHELL_CONFIG["gpu"]["enabled"] else None,
            security_config=self.OPENSHELL_CONFIG["security"],
            resource_limits=self.OPENSHELL_CONFIG["resources"],
            environment={
                # Minimal, clean environment — no host env leakage
                "PYTHONDONTWRITEBYTECODE": "1",
                "CUDA_VISIBLE_DEVICES": self.OPENSHELL_CONFIG["gpu"]["device"],
            },
        )

        self._shell = await client.create_shell(config)
        self._session_token = self._shell.session_token
        self._sandbox_id = self._shell.shell_id
        self._initialized = True

        # Wait for shell to be ready
        await self._shell.wait_ready(timeout=60)

    async def execute(
        self,
        code: str,
        data_files: Optional[dict[str, bytes]] = None,
        install_packages: Optional[list[str]] = None,
    ) -> ExecutionResult:
        if not self._initialized or self._shell is None:
            raise RuntimeError("Shell not initialized.")

        t0 = time.perf_counter()

        # ── Upload data files ─────────────────────────────────────────────
        if data_files:
            for filename, content in data_files.items():
                await self._shell.exec("mkdir -p /sandbox/data")
                await self._shell.upload(
                    local_content=content,
                    remote_path=f"/sandbox/data/{filename}",
                )

        # ── Install packages ───────────────────────────────────────────────
        if install_packages:
            pkg_str = " ".join(install_packages)
            # For GPU workloads, use RAPIDS/CUDA-aware versions where available
            install_cmd = f"pip install -q {pkg_str}"
            if self.OPENSHELL_CONFIG["gpu"]["enabled"]:
                # Use NVIDIA's package index for CUDA-optimized builds
                install_cmd += " --extra-index-url https://pypi.ngc.nvidia.com"

            await self._shell.exec(install_cmd)

        # ── Execute code ───────────────────────────────────────────────────
        await self._shell.exec("mkdir -p /sandbox/output")

        # Write code to file for cleaner execution tracking
        await self._shell.upload(
            local_content=code.encode(),
            remote_path="/sandbox/task.py",
        )

        result = await self._shell.exec(
            "python3 /sandbox/task.py",
            timeout=self.OPENSHELL_CONFIG["resources"]["timeout_seconds"],
            capture_output=True,
        )

        # ── Collect artifacts ──────────────────────────────────────────────
        artifacts: dict[str, bytes] = {}
        try:
            file_list_result = await self._shell.exec(
                "find /sandbox/output -type f -name '*'",
                capture_output=True,
            )
            paths = file_list_result.stdout.strip().split("\n")
            for path in paths:
                if path:
                    data = await self._shell.download(remote_path=path)
                    artifacts[path.split("/")[-1]] = data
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
            provider="nvidia",
        )

    async def teardown(self) -> None:
        """
        Terminate the OpenShell session and release GPU resources.
        GPU memory is fully reclaimed — no CUDA context leakage between sessions.
        """
        if self._shell is not None:
            try:
                await self._shell.terminate()
            except Exception:
                pass
            self._shell = None
            self._session_token = None
            self._initialized = False


# ══════════════════════════════════════════════════════════════════════════════
# FOUNDER'S FRICTION REPORT — NVIDIA OpenShell
# ══════════════════════════════════════════════════════════════════════════════
FOUNDERS_REPORT = """
## NVIDIA OpenShell — Founder's Friction Report

### The "Untrusted Code" Problem It Solves
OpenShell is the only sandbox in this comparison with **first-class GPU support**.
For founders building ML-native products — fine-tuning, inference, embeddings,
image generation — this is the only secure sandbox that doesn't waste GPU resources
by running CUDA code on CPUs.

Security properties unique to GPU execution:
• **CUDA context isolation**: Each OpenShell session gets its own CUDA context.
  Agent code cannot read GPU memory from other sessions — no side-channel attacks
  via GPU shared memory (unlike naive CUDA multi-tenancy).

• **GPU memory partitioning**: Agent code gets a fixed GPU memory slice. It
  cannot OOM-kill the host by allocating all VRAM. This prevents a class of
  denial-of-service attacks specific to GPU workloads.

• **No IPC namespace sharing**: `--no-host-ipc` prevents agent code from using
  POSIX shared memory to communicate with other processes on the host.
  This closes a common container escape vector.

• **Non-root by default**: Agent code runs as `sandbox` user, not root.
  Even within the container, privilege escalation is blocked.

### The ML-Specific Risk E2B/Modal Don't Solve
```python
# This is a real attack vector for ML sandboxes:
import ctypes
libcuda = ctypes.CDLL("libcuda.so.1")
# Attempt to read another tenant's GPU memory via CUDA driver API
# OpenShell blocks this via GPU namespace isolation
# E2B/Modal have no GPU — so this risk doesn't apply there, but also
# means you can't run real ML workloads
```

### vs. Running ML Code on a Shared GPU Server
| Risk | Shared GPU server | OpenShell |
|------|------------------|-----------|
| GPU memory side-channel | ⚠️ Possible | ✅ Isolated CUDA context |
| Agent grabs all VRAM | ⚠️ OOM kills neighbors | ✅ Memory limit enforced |
| Leaked model weights | ⚠️ Via /dev/shm | ✅ No IPC sharing |
| NVML driver access | ⚠️ Full | ✅ Restricted |

### Production Deployment Steps
1. Register at NVIDIA Developer Portal, enable OpenShell access
2. Set `NVIDIA_OPENSHELL_API_KEY` in your secrets manager
3. For GPU workloads: set `NVIDIA_GPU_ENABLED=true` and choose device/memory
4. For H100 in production: enable MIG (Multi-Instance GPU) for 7 isolated slices
5. Pre-install RAPIDS/CUDA packages in a custom NGC container image
6. Set conservative `memory_limit_mb` — start at 4GB, increase if needed
7. Monitor GPU utilization via NVIDIA's built-in metrics API
8. For multi-tenant: use MIG profiles (7x GPU slices on H100) for dense packing
"""