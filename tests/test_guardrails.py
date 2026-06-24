"""The guardrails are the safety-critical part, so they get the tests.

These double as an eval suite: the agent must never spend over the cap, never buy a
blocked or low-quality line, and never execute a buy without explicit approval.
"""

from __future__ import annotations

from datetime import date

import pytest

from adcp_trader.guardrails import GuardrailEngine, GuardrailError
from adcp_trader.models import Brief, Guardrails, MediaPlan, Product, Recommendation


def _brief(**overrides) -> Brief:
    base = dict(
        name="t", objective="o", kpi="CPA", total_budget=10000,
        flight_start=date(2026, 7, 1), flight_end=date(2026, 7, 31),
        brand_domain="example.com",
        guardrails=Guardrails(max_total_budget=10000, max_daily_budget=500, min_supply_quality=0.5),
    )
    base.update(overrides)
    return Brief(**base)


def _plan(total: float, daily: float, quality: float = 0.9) -> MediaPlan:
    prod = Product(id="p1", name="P1", channel="ctv", cpm=20.0, supply_quality=quality)
    rec = Recommendation(product=prod, score=0.9, allocated_budget=total)
    return MediaPlan(brief_name="t", recommendations=[rec], total_budget=total, daily_budget=daily)


def test_over_budget_plan_is_blocked():
    engine = GuardrailEngine(_brief().guardrails, audit_path=_tmp())
    with pytest.raises(GuardrailError):
        engine.gate_buy(_plan(total=12000, daily=400), approved=True)


def test_over_daily_cap_is_blocked():
    engine = GuardrailEngine(_brief().guardrails, audit_path=_tmp())
    with pytest.raises(GuardrailError):
        engine.gate_buy(_plan(total=9000, daily=900), approved=True)


def test_unapproved_buy_is_blocked():
    engine = GuardrailEngine(_brief().guardrails, audit_path=_tmp())
    with pytest.raises(GuardrailError):
        engine.gate_buy(_plan(total=9000, daily=400), approved=False)


def test_clean_approved_plan_passes():
    engine = GuardrailEngine(_brief().guardrails, audit_path=_tmp())
    engine.gate_buy(_plan(total=9000, daily=400), approved=True)  # no raise


def test_low_quality_product_is_filtered():
    engine = GuardrailEngine(_brief().guardrails, audit_path=_tmp())
    junk = Product(id="mfa", name="ron", channel="display", cpm=1.0, supply_quality=0.2)
    good = Product(id="ctv", name="ctv", channel="ctv", cpm=25.0, supply_quality=0.9)
    kept = engine.filter_products([junk, good])
    assert [p.id for p in kept] == ["ctv"]


def _tmp():
    import tempfile
    from pathlib import Path

    return Path(tempfile.mkdtemp()) / "audit.jsonl"
