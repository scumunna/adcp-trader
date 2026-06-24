"""The trader brain: score AdCP products against the brief and KPI.

This is the part that is genuinely yours. It now encodes two real rules from the
programmatic-skills playbooks, not just a channel/CPM blend:

  1. Reach-and-frequency headroom. A small unique audience over-frequencies fast, so it
     cannot absorb much budget before the average frequency blows the cap. We compute the
     spend at which a line would hit the brief's frequency cap and penalize lines that
     cannot carry a meaningful budget share. (skill: reach-and-frequency-planning)

  2. Supply-path sanity. Prefer short, authorized, deal-based supply: fewer intermediary
     hops, a seller authorized in sellers.json / ads.txt, and a direct deal (PG or PMP)
     over the open exchange. (skills: supply-path optimization, brand-safety-and-suitability)

Both are explainable on purpose: a reviewer can read exactly why a product ranked where
it did. Tune the weights below per objective, and add rules (e.g. deal-floor competitiveness,
viewability) the same way.
"""

from __future__ import annotations

from .models import Brief, Product, Recommendation

# KPIs where a lower CPM is directly better (efficiency goals).
_EFFICIENCY_KPIS = {"cpm", "cpa", "cpc", "cpcv", "cpv"}

# Rough budget share a single line might carry, used only to judge frequency headroom.
TARGET_LINES = 4

# Direct deals are cleaner supply than the open exchange.
_DEAL_QUALITY = {"pg": 1.0, "pmp": 0.9, "open": 0.65}

# Blend weights. The two new rules (supply, frequency) deliberately carry the majority,
# because that is the judgment a real trader applies beyond price and channel.
_W_CHANNEL = 0.20
_W_EFFICIENCY = 0.15
_W_SUPPLY = 0.35
_W_FREQUENCY = 0.30


def _channel_fit(product: Product, brief: Brief) -> float:
    """1.0 if the product is in a preferred channel, a soft 0.6 if no preference given."""
    if not brief.channels:
        return 0.6
    return 1.0 if product.channel.lower() in {c.lower() for c in brief.channels} else 0.2


def _efficiency_fit(product: Product, brief: Brief) -> float:
    """Reward cheaper CPMs for efficiency KPIs; price matters less for reach goals."""
    if product.cpm is None:
        return 0.5
    if brief.kpi.lower() in _EFFICIENCY_KPIS:
        return 1.0 / (1.0 + product.cpm / 10.0)
    return 0.6


def frequency_headroom(product: Product, brief: Brief) -> tuple[float, str]:
    """Can this line absorb its budget share without exceeding the frequency cap?

    max_spend_at_cap is the spend at which average frequency would reach the cap, given
    the product's unique reach and CPM. If that is below the budget a line is likely to
    carry, the product is too small and gets penalized.
    """
    if product.reach is None or not product.cpm:
        return 0.6, "freq n/a"
    target_line_budget = brief.total_budget / TARGET_LINES
    impressions_at_cap = product.reach * brief.frequency_cap
    max_spend_at_cap = impressions_at_cap / 1000.0 * product.cpm
    headroom = min(1.0, max_spend_at_cap / target_line_budget) if target_line_budget else 1.0
    return round(headroom, 2), f"freq {headroom:.2f} (holds ${max_spend_at_cap:,.0f} at {brief.frequency_cap:.0f}x)"


def supply_path_sanity(product: Product) -> tuple[float, str]:
    """Score the cleanliness of the supply path: hops, authorization, deal type, quality."""
    hops_factor = max(0.0, 1.0 - 0.15 * product.supply_hops)
    auth_factor = 1.0 if product.authorized else 0.3
    deal_factor = _DEAL_QUALITY.get(product.deal_type.lower(), 0.65)
    score = round(
        0.30 * hops_factor + 0.25 * auth_factor + 0.20 * deal_factor + 0.25 * product.supply_quality, 2
    )
    auth = "authorized" if product.authorized else "UNAUTHORIZED"
    hop_word = "hop" if product.supply_hops == 1 else "hops"
    return score, f"supply {score:.2f} ({product.supply_hops} {hop_word}, {auth}, {product.deal_type})"


def score_product(product: Product, brief: Brief) -> tuple[float, str]:
    """Return a 0..1 fit score and a short, human-readable rationale."""
    channel = _channel_fit(product, brief)
    efficiency = _efficiency_fit(product, brief)
    supply, supply_txt = supply_path_sanity(product)
    freq, freq_txt = frequency_headroom(product, brief)

    score = round(
        _W_CHANNEL * channel
        + _W_EFFICIENCY * efficiency
        + _W_SUPPLY * supply
        + _W_FREQUENCY * freq,
        3,
    )
    rationale = (
        f"{product.channel or 'n/a'} {channel:.1f} | {supply_txt} | {freq_txt} "
        f"| {brief.kpi} eff {efficiency:.2f}"
    )
    return score, rationale


def rank_products(products: list[Product], brief: Brief) -> list[Recommendation]:
    """Score and sort products best-first. Budget is allocated later, in planner.py."""
    recs = []
    for p in products:
        score, rationale = score_product(p, brief)
        recs.append(Recommendation(product=p, score=score, rationale=rationale))
    recs.sort(key=lambda r: r.score, reverse=True)
    return recs
