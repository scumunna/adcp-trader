"""Turn ranked recommendations into a concrete, paced, budget-bounded media plan.

The plan never exceeds the brief's total budget. Budget is split across the top
recommendations in proportion to their score, then the plan is paced evenly across
the flight. Guardrails re-check the result before anything is bought.
"""

from __future__ import annotations

from .models import Brief, MediaPlan, Recommendation

DEFAULT_MAX_LINES = 4  # keep a plan focused; tune per objective


def build_plan(
    recommendations: list[Recommendation],
    brief: Brief,
    max_lines: int = DEFAULT_MAX_LINES,
) -> MediaPlan:
    """Allocate budget across the strongest recommendations and pace the flight."""
    chosen = [r for r in recommendations if r.score > 0][:max_lines]
    if not chosen:
        return MediaPlan(
            brief_name=brief.name,
            recommendations=[],
            total_budget=0.0,
            daily_budget=0.0,
            notes=["No products cleared the trader brain for this brief."],
        )

    budget = min(brief.total_budget, brief.guardrails.max_total_budget)
    score_sum = sum(r.score for r in chosen) or 1.0
    for r in chosen:
        r.allocated_budget = round(budget * (r.score / score_sum), 2)

    days = max((brief.flight_end - brief.flight_start).days, 1)
    total = round(sum(r.allocated_budget for r in chosen), 2)
    impressions = sum(
        int(r.allocated_budget / r.product.cpm * 1000) for r in chosen if r.product.cpm
    )

    return MediaPlan(
        brief_name=brief.name,
        recommendations=chosen,
        total_budget=total,
        daily_budget=round(total / days, 2),
        expected_impressions=impressions or None,
        notes=[
            f"Allocated across {len(chosen)} line(s), paced over {days} day(s).",
            "Read-and-recommend: nothing is bought until a human approves.",
        ],
    )
