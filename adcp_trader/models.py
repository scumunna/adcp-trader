"""Typed data contracts that flow through the agent.

These are intentionally protocol-agnostic. `client.py` maps the official AdCP SDK
responses into these, so the rest of the agent never depends on the wire format.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class Guardrails(BaseModel):
    """Hard limits the agent may never cross. Enforced in guardrails.py."""

    max_total_budget: float = Field(..., description="Absolute spend ceiling for this brief.")
    max_daily_budget: float | None = Field(None, description="Optional per-day ceiling.")
    allowed_channels: list[str] | None = Field(None, description="If set, only these channels.")
    blocked_domains: list[str] = Field(default_factory=list, description="Never buy these sellers.")
    min_supply_quality: float = Field(0.0, description="0..1 floor on a product's supply score.")
    require_approval: bool = Field(True, description="A human must approve before any buy.")


class Brief(BaseModel):
    """What the buyer wants. The input to the whole flow."""

    name: str
    objective: str = Field(..., description="Plain-language goal, e.g. 'drive signups'.")
    kpi: str = Field(..., description="The metric that matters, e.g. 'CPA', 'CPCV', 'reach'.")
    kpi_target: float | None = Field(None, description="Target value for the KPI, if known.")
    total_budget: float
    flight_start: date
    flight_end: date
    audience: str = Field("", description="Natural-language audience, passed to get_products.")
    channels: list[str] = Field(default_factory=list, description="Preferred channels.")
    frequency_cap: float = Field(8.0, description="Target average frequency ceiling for reach planning.")
    brand_domain: str = Field(..., description="Advertiser domain, required by create_media_buy.")
    guardrails: Guardrails


class Product(BaseModel):
    """A normalized AdCP product (a buyable unit of inventory)."""

    id: str
    name: str
    channel: str = ""
    cpm: float | None = None
    supply_quality: float = Field(1.0, description="0..1 heuristic, higher is cleaner supply.")
    reach: int | None = Field(None, description="Available unique audience, for frequency planning.")
    supply_hops: int = Field(0, description="Intermediaries between buyer and publisher (schain length).")
    authorized: bool = Field(True, description="Seller authorized in sellers.json / ads.txt.")
    deal_type: str = Field("open", description="pg, pmp, or open.")
    raw: dict = Field(default_factory=dict, description="The untouched SDK product payload.")


class Recommendation(BaseModel):
    """A product the trader brain would buy, with its reasoning and budget share."""

    product: Product
    score: float = Field(..., description="0..1 fit against the brief and KPI.")
    allocated_budget: float = 0.0
    rationale: str = ""


class MediaPlan(BaseModel):
    """A dry-run plan: what would be bought, how it paces, what to expect."""

    brief_name: str
    recommendations: list[Recommendation]
    total_budget: float
    daily_budget: float
    expected_impressions: int | None = None
    notes: list[str] = Field(default_factory=list)
