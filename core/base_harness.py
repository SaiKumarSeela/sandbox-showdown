"""
core/base_harness.py
────────────────────
Abstract base class defining the Sandbox Harness contract.
Every provider must implement: init(), execute(), teardown().
"""

from __future__ import annotations

import abc
import dataclasses
from typing import Any, Optional


@dataclasses.dataclass
class ExecutionResult:
    """Standardized result object returned by every harness."""
    stdout: str
    stderr: str
    exit_code: int
    artifacts: dict[str, bytes]   # filename → raw bytes (plots, CSVs, etc.)
    duration_ms: float
    sandbox_id: Optional[str] = None
    provider: str = "unknown"

    @property
    def success(self) -> bool:
        return self.exit_code == 0

    def summary(self) -> str:
        status = "✅ SUCCESS" if self.success else f"❌ FAILED (exit {self.exit_code})"
        return (
            f"{status} | {self.duration_ms:.0f}ms | "
            f"sandbox={self.sandbox_id} | artifacts={list(self.artifacts.keys())}"
        )


@dataclasses.dataclass
class SecurityConfig:
    """
    Declarative security posture applied to each sandbox.
    Providers map these flags to their native security primitives.
    """
    block_internet: bool = True
    allowed_domains: list[str] = dataclasses.field(default_factory=list)
    readonly_host_fs: bool = True          # no host filesystem access
    drop_capabilities: bool = True         # drop Linux caps
    no_new_privileges: bool = True
    memory_limit_mb: int = 512
    cpu_limit_cores: float = 1.0
    execution_timeout_seconds: int = 120
    allowed_env_vars: list[str] = dataclasses.field(
        default_factory=lambda: ["HOME", "PATH", "LANG"]
    )
    # Secrets are injected via the provider's secret store, never in env strings
    secret_refs: list[str] = dataclasses.field(default_factory=list)

    # PyPI mirror allowlist — prevents supply-chain attacks via unknown indexes
    pip_index_url: str = "https://pypi.org/simple"
    allowed_pip_packages: Optional[list[str]] = None  # None = any; list = allowlist

    def to_summary(self) -> str:
        internet = "BLOCKED" if self.block_internet else f"RESTRICTED → {self.allowed_domains}"
        return (
            f"internet={internet} | host_fs=NONE | "
            f"mem={self.memory_limit_mb}MB | cpu={self.cpu_limit_cores}cores | "
            f"timeout={self.execution_timeout_seconds}s"
        )


class BaseSandboxHarness(abc.ABC):
    """
    Abstract harness all providers must implement.

    Usage pattern (also exposed via TaskRunner):
        harness = SomeProviderHarness(security_config)
        await harness.init()
        try:
            result = await harness.execute(code, data_files)
        finally:
            await harness.teardown()
    """

    # Subclasses declare these as class-level attributes
    DISPLAY_NAME: str = "Unknown Provider"
    REQUIRED_ENV_VAR: Optional[str] = None   # API key env var name

    def __init__(self, security_config: Optional[SecurityConfig] = None):
        self.security_config = security_config or SecurityConfig()
        self._sandbox_id: Optional[str] = None
        self._initialized: bool = False

    @abc.abstractmethod
    async def init(self) -> None:
        """
        Provision the sandbox environment.
        Must set self._sandbox_id when available.
        Must set self._initialized = True on success.
        """

    @abc.abstractmethod
    async def execute(
        self,
        code: str,
        data_files: Optional[dict[str, bytes]] = None,
        install_packages: Optional[list[str]] = None,
    ) -> ExecutionResult:
        """
        Upload data_files, install_packages, then run code.
        Returns a standardized ExecutionResult.
        """

    @abc.abstractmethod
    async def teardown(self) -> None:
        """
        Destroy sandbox, release all cloud resources.
        Must be idempotent — safe to call multiple times.
        """

    async def __aenter__(self):
        await self.init()
        return self

    async def __aexit__(self, *_):
        await self.teardown()

    @property
    def sandbox_id(self) -> Optional[str]:
        return self._sandbox_id