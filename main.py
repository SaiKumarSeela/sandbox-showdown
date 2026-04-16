"""
╔══════════════════════════════════════════════════════════════════════╗
║          THE SANDBOX SHOWDOWN — Secure Agent Code Execution          ║
║          Swap providers with: SANDBOX_PROVIDER=e2b python main.py   ║
╚══════════════════════════════════════════════════════════════════════╝
"""

import os
import asyncio
import time
import sys
from dotenv import load_dotenv
load_dotenv()  # loads .env file if present
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.live import Live
from rich import box

from core.registry import ProviderRegistry
from core.task_runner import TaskRunner
from core.benchmark import BenchmarkResult, BenchmarkReport
from tasks.financial_analysis import FINANCIAL_ANALYSIS_TASK

console = Console()
UNICODE_OK = (getattr(sys.stdout, "encoding", "") or "").lower().startswith("utf")


def ui_text(unicode_text: str, ascii_text: str) -> str:
    return unicode_text if UNICODE_OK else ascii_text

PROVIDER = os.getenv("SANDBOX_PROVIDER", "e2b").lower()

AVAILABLE_PROVIDERS = ["e2b", "modal", "koyeb", "alibaba", "nvidia", "demo"]


def print_banner():
    console.print(
        Panel.fit(
            f"[bold yellow]{ui_text('🏖️  THE SANDBOX SHOWDOWN', 'THE SANDBOX SHOWDOWN')}[/bold yellow]\n"
            f"[dim]{ui_text('Secure Agent Code Execution — 5 Providers, 1 Task, Zero Fear', 'Secure Agent Code Execution - 5 Providers, 1 Task, Zero Fear')}[/dim]\n\n"
            f"[green]Active Provider:[/green] [bold cyan]{PROVIDER.upper()}[/bold cyan]\n"
            "[dim]Switch with: SANDBOX_PROVIDER=modal python main.py[/dim]",
            border_style="yellow",
            padding=(1, 4),
        )
    )


def validate_provider():
    if PROVIDER not in AVAILABLE_PROVIDERS:
        console.print(
            f"[red]{ui_text('❌', 'ERROR')} Unknown provider: '{PROVIDER}'[/red]\n"
            f"[yellow]Available: {', '.join(AVAILABLE_PROVIDERS)}[/yellow]"
        )
        raise SystemExit(1)

    registry = ProviderRegistry()
    provider_class = registry.get(PROVIDER)

    api_key_env = provider_class.REQUIRED_ENV_VAR
    if api_key_env and not os.getenv(api_key_env):
        console.print(
            f"[red]{ui_text('❌', 'ERROR')} Missing required environment variable: {api_key_env}[/red]\n"
            f"[yellow]Set it with: export {api_key_env}=your_key_here[/yellow]"
        )
        raise SystemExit(1)

    return provider_class


async def run_benchmark():
    print_banner()
    validate_provider()

    registry = ProviderRegistry()
    provider_class = registry.get(PROVIDER)

    console.print(f"\n[bold]{ui_text('📋', 'Task')} Task:[/bold] {FINANCIAL_ANALYSIS_TASK.name}")
    console.print(f"[bold]{ui_text('🔒', 'Security')} Security:[/bold] {FINANCIAL_ANALYSIS_TASK.security_profile}")
    console.print(f"[bold]{ui_text('📦', 'Provider')} Provider:[/bold] {provider_class.DISPLAY_NAME}\n")

    runner = TaskRunner(provider_class=provider_class)

    console.print(f"[yellow]{ui_text('⚡', '...')} Initializing sandbox...[/yellow]")
    start = time.perf_counter()

    result: BenchmarkResult = await runner.run(FINANCIAL_ANALYSIS_TASK)
    elapsed = time.perf_counter() - start

    report = BenchmarkReport(result=result, provider=PROVIDER, elapsed=elapsed)
    report.print_to_console(console)
    report.save_to_disk(Path("reports"))

    complete_text = (
        "[bold green]✅ Benchmark complete.[/bold green]\n"
        if UNICODE_OK else
        "[bold green]Benchmark complete.[/bold green]\n"
    )
    console.print(
        Panel(
            complete_text + f"Report saved to [cyan]reports/{PROVIDER}_report.md[/cyan]",
            border_style="green",
        )
    )


def run_all_providers():
    """Demo mode: print a comparison table without actually running (for video demo)."""
    print_banner()

    table = Table(
        title="Provider Comparison Matrix",
        box=box.DOUBLE_EDGE,
        border_style="yellow",
        header_style="bold magenta",
    )
    table.add_column("Provider", style="cyan bold")
    table.add_column("Cold Start", justify="center")
    table.add_column("Isolation Model", justify="center")
    table.add_column("Network Control", justify="center")
    table.add_column("Host FS Access", justify="center")
    table.add_column("Founder Verdict", style="bold")

    rows = [
        ("E2B", "~500ms", "microVM (Firecracker)", "✅ Block egress", "❌ Zero", "🏆 Best for AI coding agents"),
        ("Modal", "<1s", "gVisor + containers", "✅ Granular rules", "❌ Zero", "🏆 Best for scale (50k+ sessions)"),
        ("Koyeb", "~1-2s", "ephemeral containers", "⚠️  Partial", "❌ Zero", "✅ Best EU compliance story"),
        ("Alibaba", "~1s", "OpenSandbox VM", "✅ Allowlist", "❌ Zero", "✅ Best for APAC/China deployments"),
        ("NVIDIA", "~2s", "OpenShell + GPU ns", "⚠️  Limited", "❌ Zero", "✅ Best for ML/GPU workloads"),
    ]
    for row in rows:
        table.add_row(*row)

    console.print(table)
    console.print(
        "\n[dim]Run a single provider with: SANDBOX_PROVIDER=e2b python main.py[/dim]"
    )


if __name__ == "__main__":
    import sys

    if "--compare" in sys.argv:
        run_all_providers()
    else:
        asyncio.run(run_benchmark())