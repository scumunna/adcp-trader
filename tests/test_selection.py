"""Evals for the trader brain. The two real rules must actually change rankings."""

from __future__ import annotations

from datetime import date

from adcp_trader.models import Brief, Guardrails, Product
from adcp_trader.selection import frequency_headroom, rank_products, score_product, supply_path_sanity


def _brief(**overrides) -> Brief:
    base = dict(
        name="t", objective="o", kpi="CPA", total_budget=40000, frequency_cap=8.0,
        flight_start=date(2026, 7, 1), flight_end=date(2026, 7, 31), brand_domain="ex.com",
        channels=["video", "ctv", "audio"],
        guardrails=Guardrails(max_total_budget=40000, min_supply_quality=0.5),
    )
    base.update(overrides)
    return Brief(**base)


def _p(pid: str, **kw) -> Product:
    base = dict(channel="video", cpm=20.0, supply_quality=0.85, reach=10_000_000,
                supply_hops=1, authorized=True, deal_type="pmp")
    base.update(kw)
    return Product(id=pid, name=pid, **base)


def test_tiny_segment_penalized_on_frequency():
    """A pristine but tiny 1P segment cannot absorb the budget without over-frequencying."""
    brief = _brief()
    big = _p("big", reach=10_000_000)
    tiny = _p("tiny", reach=25_000)  # same everything else
    assert score_product(big, brief)[0] > score_product(tiny, brief)[0]
    assert frequency_headroom(tiny, brief)[0] < 1.0
    assert frequency_headroom(big, brief)[0] == 1.0


def test_long_unauthorized_path_penalized():
    """A cheap line bought through five hops on the open exchange is a worse buy."""
    brief = _brief()
    clean = _p("clean", supply_hops=1, authorized=True, deal_type="pmp")
    dirty = _p("dirty", supply_hops=5, authorized=False, deal_type="open", supply_quality=0.5)
    assert supply_path_sanity(clean)[0] > supply_path_sanity(dirty)[0]
    assert score_product(clean, brief)[0] > score_product(dirty, brief)[0]


def test_clean_direct_beats_cheap_arbitrage():
    """End to end: a clean direct line outranks a cheaper long-supply-path one."""
    brief = _brief()
    direct = _p("direct", cpm=14.0, supply_hops=1, deal_type="pmp", reach=12_000_000)
    arbitrage = _p("arbitrage", cpm=5.0, supply_hops=5, deal_type="open", supply_quality=0.5, reach=25_000_000)
    ranked = rank_products([arbitrage, direct], brief)
    assert ranked[0].product.id == "direct"
