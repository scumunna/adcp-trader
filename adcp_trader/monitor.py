"""Read delivery for a live buy and turn it into optimization recommendations.

Read-and-recommend: this never changes a live buy. It tells the human what it would
do, and why. Acting on a recommendation stays a deliberate, separate step.
"""

from __future__ import annotations

from .models import MediaPlan


def delivery_recommendations(delivery: dict, plan: MediaPlan, elapsed_fraction: float) -> list[str]:
    """Compare delivery against the plan and return plain-language recommendations.

    elapsed_fraction is how far through the flight we are (0..1), used to judge pacing.
    """
    recs: list[str] = []

    if delivery.get("status") == "mock":
        return ["Mock delivery: connect a live AdCP agent (drop --mock) to evaluate real pacing."]

    spend = float(delivery.get("spend", 0) or 0)
    expected_spend = plan.total_budget * max(min(elapsed_fraction, 1.0), 0.0)

    if expected_spend <= 0:
        return ["Flight has not started, no pacing signal yet."]

    ratio = spend / expected_spend
    if ratio < 0.85:
        recs.append(
            f"Underpacing: spent {spend:.0f} vs {expected_spend:.0f} expected "
            f"({ratio:.0%}). Check approvals, bid competitiveness, and audience size."
        )
    elif ratio > 1.15:
        recs.append(
            f"Overpacing: spent {spend:.0f} vs {expected_spend:.0f} expected "
            f"({ratio:.0%}). Consider tightening daily caps to protect the flight."
        )
    else:
        recs.append(f"On pace ({ratio:.0%} of expected spend). No action needed.")

    # TODO: layer in per-line KPI checks (CPA vs target, supply-quality drift) and
    #       lean on the programmatic-skills troubleshooting playbook for diagnosis.
    return recs
