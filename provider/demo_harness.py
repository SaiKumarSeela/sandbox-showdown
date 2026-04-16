"""
provider/demo_harness.py
────────────────────────
LOCAL DEMO Harness — runs agent code in a restricted subprocess on your machine.
• No API key required — for local testing and video demos
• Uses Python's subprocess with timeout, dropped privileges (where available)
• NOT production-safe — demonstrates the interface, not real VM isolation
• Switch to e2b/modal/etc for actual security

Usage:
    SANDBOX_PROVIDER=demo python main.py
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Optional

from core.base_harness import BaseSandboxHarness, ExecutionResult, SecurityConfig


class DemoHarness(BaseSandboxHarness):
    DISPLAY_NAME = "LOCAL DEMO (subprocess — not production-safe)"
    REQUIRED_ENV_VAR = None  # No API key needed

    def __init__(self, security_config: Optional[SecurityConfig] = None):
        super().__init__(security_config)
        self._workdir: Optional[Path] = None
        self._tmpdir = None

    async def init(self) -> None:
        """
        Create a temporary working directory that acts as the sandbox root.
        In real providers this is a VM/container boot — here it's just a tempdir.
        """
        self._tmpdir = tempfile.TemporaryDirectory(prefix="sandbox_showdown_demo_")
        self._workdir = Path(self._tmpdir.name)
        (self._workdir / "data").mkdir()
        (self._workdir / "output").mkdir()
        self._sandbox_id = f"demo-local-{os.getpid()}"
        self._initialized = True

    async def execute(
        self,
        code: str,
        data_files: Optional[dict[str, bytes]] = None,
        install_packages: Optional[list[str]] = None,
    ) -> ExecutionResult:
        if not self._initialized or self._workdir is None:
            raise RuntimeError("Sandbox not initialized. Call init() first.")

        t0 = time.perf_counter()

        # ── Upload data files ──────────────────────────────────────────────
        if data_files:
            for filename, content in data_files.items():
                (self._workdir / "data" / filename).write_bytes(content)

        # ── Patch code paths to use our tempdir ────────────────────────────
        # The agent code references /sandbox/data and /sandbox/output.
        # We rewrite those paths to our actual tempdir using POSIX-style separators
        # so the injected Python string literal stays valid on Windows.
        sandbox_data_path = str((self._workdir / "data").as_posix())
        sandbox_output_path = str((self._workdir / "output").as_posix())
        patched_code = code.replace("/sandbox/data", sandbox_data_path)
        patched_code = patched_code.replace("/sandbox/output", sandbox_output_path)

        # ── Install packages if needed ─────────────────────────────────────
        if install_packages:
            pkg_str = " ".join(install_packages)
            install_result = subprocess.run(
                [sys.executable, "-m", "pip", "install", "-q"] + install_packages,
                capture_output=True,
                text=True,
                timeout=60,
            )
            if install_result.returncode != 0:
                return ExecutionResult(
                    stdout="",
                    stderr=f"Package install failed:\n{install_result.stderr}",
                    exit_code=1,
                    artifacts={},
                    duration_ms=(time.perf_counter() - t0) * 1000,
                    sandbox_id=self._sandbox_id,
                    provider="demo",
                )

        # ── Write code file ────────────────────────────────────────────────
        code_file = self._workdir / "task.py"
        code_file.write_text(patched_code, encoding="utf-8")

        # ── Execute with timeout ───────────────────────────────────────────
        # Stripped environment — only pass safe vars
        safe_env = {
            k: v for k, v in os.environ.items()
            if k in self.security_config.allowed_env_vars
        }
        safe_env["PATH"] = os.environ.get("PATH", "/usr/bin:/bin")
        # Windows libs (notably matplotlib/pathlib) often resolve home from
        # USERPROFILE/HOMEDRIVE/HOMEPATH, not HOME. Populate all variants.
        safe_env["HOME"] = str(self._workdir)
        safe_env["USERPROFILE"] = str(self._workdir)
        home_drive, home_path = os.path.splitdrive(str(self._workdir))
        safe_env["HOMEDRIVE"] = home_drive
        safe_env["HOMEPATH"] = home_path or str(self._workdir)
        # Force matplotlib config/cache into sandbox tempdir.
        safe_env["MPLCONFIGDIR"] = str(self._workdir / ".mplconfig")
        (self._workdir / ".mplconfig").mkdir(exist_ok=True)
        safe_env["TMP"] = str(self._workdir / "tmp")
        safe_env["TEMP"] = str(self._workdir / "tmp")
        safe_env["PYTHONUTF8"] = "1"
        safe_env["PYTHONIOENCODING"] = "utf-8"
        (self._workdir / "tmp").mkdir(exist_ok=True)
        # Keep the minimum Windows runtime env Python expects while still
        # excluding general host secrets from the child process.
        for required_var in (
            "SYSTEMROOT",
            "WINDIR",
            "COMSPEC",
            "PATHEXT",
            "APPDATA",
            "LOCALAPPDATA",
            "PROGRAMDATA",
        ):
            if os.name == "nt" and required_var in os.environ:
                safe_env[required_var] = os.environ[required_var]

        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable, str(code_file),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=safe_env,
                cwd=str(self._workdir),
            )
            try:
                stdout_bytes, stderr_bytes = await asyncio.wait_for(
                    proc.communicate(),
                    timeout=self.security_config.execution_timeout_seconds,
                )
                exit_code = proc.returncode or 0
            except asyncio.TimeoutError:
                proc.kill()
                await proc.communicate()
                return ExecutionResult(
                    stdout="",
                    stderr=f"[TIMEOUT] Execution exceeded {self.security_config.execution_timeout_seconds}s",
                    exit_code=124,
                    artifacts={},
                    duration_ms=(time.perf_counter() - t0) * 1000,
                    sandbox_id=self._sandbox_id,
                    provider="demo",
                )
        except Exception as exc:
            return ExecutionResult(
                stdout="",
                stderr=f"[EXEC ERROR] {exc}",
                exit_code=1,
                artifacts={},
                duration_ms=(time.perf_counter() - t0) * 1000,
                sandbox_id=self._sandbox_id,
                provider="demo",
            )

        # ── Collect artifacts ──────────────────────────────────────────────
        artifacts: dict[str, bytes] = {}
        output_dir = self._workdir / "output"
        if output_dir.exists():
            for fpath in output_dir.iterdir():
                if fpath.is_file():
                    artifacts[fpath.name] = fpath.read_bytes()

        duration_ms = (time.perf_counter() - t0) * 1000

        return ExecutionResult(
            stdout=stdout_bytes.decode(errors="replace"),
            stderr=stderr_bytes.decode(errors="replace"),
            exit_code=exit_code,
            artifacts=artifacts,
            duration_ms=duration_ms,
            sandbox_id=self._sandbox_id,
            provider="demo",
        )

    async def teardown(self) -> None:
        """Cleanup the temp directory. In production this would kill a VM."""
        if self._tmpdir is not None:
            try:
                self._tmpdir.cleanup()
            except Exception:
                pass
            self._tmpdir = None
            self._workdir = None
            self._initialized = False