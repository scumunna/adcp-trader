"""Command-line entry point: plan, buy, monitor.

    adcp-trader plan examples/brief.example.yaml --mock
    adcp-trader buy  examples/brief.example.yaml --mock --approve
    adcp-trader monitor mock_buy_ctv_sports_q3 --mock
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import typer
import yaml
from rich.console import Console
from rich.table import Table

from .client import AdcpTraderClient
from .guardrails import GuardrailEngine, GuardrailError
from .models import Brief
from .planner import build_plan
from .selection import rank_products

app = typer.Typer(add_completion=False, help="A guardrailed buyer-side agent for AdCP.")
console = Console()


def _load_env() -> None:
    """Minimal .env loader so we do not add a dependency for five lines."""
    env = Path(".env")
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, val = line.partition("=")
            import os

            os.environ.setdefault(key.strip(), val.strip())


def _load_brief(path: Path) -> Brief:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise typer.BadParameter(f"Brief not found: {path}") from exc
    except yaml.YAMLError as exc:
        raise typer.BadParameter(f"Brief is not valid YAML: {exc}") from exc
    return Brief(**data)


async def _make_plan(brief: Brief, mock: bool):
    client = AdcpTraderClient(mock=mock)
    engine = GuardrailEngine(brief.guardrails)
    products = await client.discover(brief)
    products = engine.filter_products(products)
    recommendations = rank_products(products, brief)
    plan = build_plan(recommendations, brief)
    return client, engine, plan


def _render_plan(plan, brief: Brief) -> None:
    table = Table(title=f"Dry-run media plan: {brief.name}")
    table.add_column("Product")
    table.add_column("Channel")
    table.add_column("Score", justify="right")
    table.add_column("Budget", justify="right")
    table.add_column("Why")
    for r in plan.recommendations:
        table.add_row(r.product.name, r.product.channel, f"{r.score:.2f}",
                      f"${r.allocated_budget:,.0f}", r.rationale)
    console.print(table)
    console.print(
        f"Total ${plan.total_budget:,.0f}  |  daily ${plan.daily_budget:,.0f}  |  "
        f"est. impressions {plan.expected_impressions or 0:,}"
    )
    for note in plan.notes:
        console.print(f"  - {note}")


@app.command()
def plan(brief_file: Path, mock: bool = typer.Option(False, help="Use sample inventory.")) -> None:
    """Discover, rank, and produce a dry-run plan. Read-only, no spend."""
    _load_env()
    brief = _load_brief(brief_file)
    _, engine, media_plan = asyncio.run(_make_plan(brief, mock))
    _render_plan(media_plan, brief)
    violations = engine.check_plan(media_plan)
    if violations:
        console.print("[bold yellow]Guardrail warnings:[/]")
        for v in violations:
            console.print(f"  ! {v}")


@app.command()
def buy(
    brief_file: Path,
    mock: bool = typer.Option(False, help="Use sample inventory and a mock buy."),
    approve: bool = typer.Option(False, "--approve", help="Explicit human approval to spend."),
) -> None:
    """Plan, enforce guardrails, and (only with --approve) create the media buy."""
    _load_env()
    brief = _load_brief(brief_file)
    client, engine, media_plan = asyncio.run(_make_plan(brief, mock))
    _render_plan(media_plan, brief)
    try:
        engine.gate_buy(media_plan, approved=approve)
    except GuardrailError as exc:
        console.print(f"[bold red]Buy refused:[/] {exc}")
        raise typer.Exit(code=1)
    media_buy_id = asyncio.run(client.create_buy(media_plan, brief.brand_domain))
    engine.audit("buy_executed", media_plan, {"media_buy_id": media_buy_id, "approved_by_human": True})
    console.print(f"[bold green]Buy created:[/] {media_buy_id} (logged to audit_log.jsonl)")


@app.command()
def monitor(
    media_buy_id: str,
    mock: bool = typer.Option(False, help="Use a mock delivery response."),
    elapsed: float = typer.Option(0.5, help="Fraction of the flight elapsed (0..1)."),
) -> None:
    """Read delivery for a buy and print optimization recommendations. Read-only."""
    _load_env()
    client = AdcpTraderClient(mock=mock)
    from .models import MediaPlan

    delivery = asyncio.run(client.delivery(media_buy_id))
    # A real run would reload the saved plan for this buy; here we use an empty shell.
    from .monitor import delivery_recommendations

    shell = MediaPlan(brief_name=media_buy_id, recommendations=[], total_budget=float(delivery.get("budget", 0) or 0), daily_budget=0.0)
    for rec in delivery_recommendations(delivery, shell, elapsed):
        console.print(f"  - {rec}")


if __name__ == "__main__":
    app()
