"""
core/benchmark.py
─────────────────
BenchmarkResult dataclass + BenchmarkReport renderer.
Outputs Rich console tables and Markdown files for the demo.
"""

from __future__ import annotations

import dataclasses
import sys
from pathlib import Path
from typing import Optional
from datetime import datetime

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

from core.base_harness import ExecutionResult, SecurityConfig

UNICODE_OK = (getattr(sys.stdout, "encoding", "") or "").lower().startswith("utf")


def ui_text(unicode_text: str, ascii_text: str) -> str:
    return unicode_text if UNICODE_OK else ascii_text


@dataclasses.dataclass
class BenchmarkResult:
    provider: str
    task_name: str
    phases: dict[str, float]          # phase_name → milliseconds
    result: Optional[ExecutionResult]
    error: Optional[str]
    security_config: SecurityConfig

    @property
    def total_ms(self) -> float:
        return sum(self.phases.values())

    @property
    def success(self) -> bool:
        return self.error is None and self.result is not None and self.result.success


class BenchmarkReport:
    def __init__(self, result: BenchmarkResult, provider: str, elapsed: float):
        self.result = result
        self.provider = provider
        self.elapsed = elapsed

    def print_to_console(self, console: Console) -> None:
        r = self.result

        # Status panel
        if r.success:
            status_color = "green"
            status_icon = ui_text("✅", "OK")
            status_text = "TASK SUCCEEDED"
        else:
            status_color = "red"
            status_icon = ui_text("❌", "ERROR")
            status_text = f"TASK FAILED — {r.error or r.result.stderr[:200]}"

        console.print(
            Panel(
                f"{status_icon} [bold {status_color}]{status_text}[/bold {status_color}]",
                border_style=status_color,
            )
        )

        # Timing table
        timing_table = Table(
            title=ui_text("⏱  Phase Timings", "Phase Timings"),
            box=box.SIMPLE_HEAVY,
            border_style="cyan",
        )
        timing_table.add_column("Phase", style="bold")
        timing_table.add_column("Duration", justify="right")

        for phase, ms in r.phases.items():
            timing_table.add_row(phase.replace("_ms", ""), f"{ms:.0f} ms")

        timing_table.add_row("[bold]TOTAL[/bold]", f"[bold]{r.total_ms:.0f} ms[/bold]")
        console.print(timing_table)

        # Security config
        console.print(
            Panel(
                f"[dim]{r.security_config.to_summary()}[/dim]",
                title=ui_text("🔒 Security Posture", "Security Posture"),
                border_style="yellow",
            )
        )

        # Output preview
        if r.result:
            if r.result.stdout:
                console.print(
                    Panel(
                        r.result.stdout[:800],
                        title=ui_text("📤 stdout", "stdout"),
                        border_style="dim",
                    )
                )
            if r.result.artifacts:
                console.print(
                    f"[green]{ui_text('📦', 'Artifacts')} Artifacts:[/green] {list(r.result.artifacts.keys())}"
                )

    def save_to_disk(self, reports_dir: Path) -> None:
        reports_dir.mkdir(exist_ok=True)
        r = self.result

        md = f"""# Sandbox Showdown Report — {r.provider}

**Task**: {r.task_name}
**Date**: {datetime.now().isoformat()}
**Result**: {'✅ SUCCESS' if r.success else '❌ FAILED'}

## Phase Timings

| Phase | Duration |
|-------|----------|
"""
        for phase, ms in r.phases.items():
            md += f"| {phase.replace('_ms', '')} | {ms:.0f} ms |\n"
        md += f"| **TOTAL** | **{r.total_ms:.0f} ms** |\n"

        md += f"""
## Security Configuration

```
{r.security_config.to_summary()}
```

## Output
"""
        if r.result:
            if r.result.stdout:
                md += f"\n```\n{r.result.stdout[:2000]}\n```\n"
            if r.result.stderr:
                md += f"\n**stderr**:\n```\n{r.result.stderr[:2000]}\n```\n"
            if r.result.artifacts:
                artifact_dir = reports_dir / f"{self.provider}_artifacts"
                artifact_dir.mkdir(exist_ok=True)
                md += "\n**Artifacts**:\n"
                for filename, content in r.result.artifacts.items():
                    artifact_path = artifact_dir / filename
                    artifact_path.write_bytes(content)
                    md += f"- {filename} → `{artifact_path.as_posix()}`\n"
        if r.error:
            md += f"\n**Error**: {r.error}\n"

        path = reports_dir / f"{self.provider}_report.md"
        path.write_text(md, encoding="utf-8")