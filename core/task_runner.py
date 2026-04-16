"""
core/task_runner.py
───────────────────
Orchestrates the full sandbox lifecycle:
  init → upload data → install deps → execute → collect artifacts → teardown

Handles errors gracefully so teardown always runs.
"""

from __future__ import annotations

import time
from typing import Type

from core.base_harness import BaseSandboxHarness, ExecutionResult, SecurityConfig
from core.benchmark import BenchmarkResult
from tasks.financial_analysis import SandboxTask


class TaskRunner:
    def __init__(
        self,
        provider_class: Type[BaseSandboxHarness],
        security_config: SecurityConfig | None = None,
    ):
        self.provider_class = provider_class
        self.security_config = security_config or SecurityConfig(
            block_internet=True,
            allowed_domains=["pypi.org", "files.pythonhosted.org"],
            readonly_host_fs=True,
            drop_capabilities=True,
            memory_limit_mb=512,
            cpu_limit_cores=1.0,
            execution_timeout_seconds=120,
        )

    async def run(self, task: SandboxTask) -> BenchmarkResult:
        harness: BaseSandboxHarness = self.provider_class(self.security_config)

        phases: dict[str, float] = {}
        error: str | None = None
        result: ExecutionResult | None = None

        # ── INIT ──────────────────────────────────────────────────────────
        t0 = time.perf_counter()
        try:
            await harness.init()
            phases["init_ms"] = (time.perf_counter() - t0) * 1000
        except Exception as exc:
            phases["init_ms"] = (time.perf_counter() - t0) * 1000
            error = f"INIT FAILED: {exc}"
            return BenchmarkResult(
                provider=self.provider_class.DISPLAY_NAME,
                task_name=task.name,
                phases=phases,
                result=None,
                error=error,
                security_config=self.security_config,
            )

        # ── EXECUTE ───────────────────────────────────────────────────────
        t1 = time.perf_counter()
        try:
            result = await harness.execute(
                code=task.code,
                data_files=task.data_files,
                install_packages=task.required_packages,
            )
            phases["execute_ms"] = (time.perf_counter() - t1) * 1000
        except Exception as exc:
            phases["execute_ms"] = (time.perf_counter() - t1) * 1000
            error = f"EXECUTE FAILED: {exc}"
        finally:
            # ── TEARDOWN ─────────────────────────────────────────────────
            t2 = time.perf_counter()
            try:
                await harness.teardown()
                phases["teardown_ms"] = (time.perf_counter() - t2) * 1000
            except Exception as exc:
                phases["teardown_ms"] = (time.perf_counter() - t2) * 1000
                # teardown failure is logged but doesn't override execution error
                print(f"[warn] teardown error (sandbox may be orphaned): {exc}")

        return BenchmarkResult(
            provider=self.provider_class.DISPLAY_NAME,
            task_name=task.name,
            phases=phases,
            result=result,
            error=error,
            security_config=self.security_config,
        )