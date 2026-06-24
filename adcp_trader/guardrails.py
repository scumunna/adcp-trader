"""The seatbelt. Nothing spends money without passing through here.

Three jobs:
  1. Filter inventory the buyer has forbidden (blocked sellers, low supply quality,
     off-allowlist channels) before it can even be planned.
  2. Check a finished plan against the hard limits (total and daily budget caps).
  3. Gate the actual buy behind explicit human approval, and write an audit record.

This is deliberately strict: it defaults to refusing the buy.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .models import Guardrails, MediaPlan, Product

AUDIT_PATH = Path("audit_log.jsonl")


class GuardrailError(Exception):
    """Raised when a buy is attempted that violates the guardrails or lacks approval."""


class GuardrailEngine:
    def __init__(self, guardrails: Guardrails, audit_path: Path = AUDIT_PATH) -> None:
        self.g = guardrails
        self.audit_path = audit_path

    def filter_products(self, products: list[Product]) -> list[Product]:
        """Drop anything the buyer has ruled out before it can be planned."""
        allowed = {c.lower() for c in self.g.allowed_channels} if self.g.allowed_channels else None
        blocked = {d.lower() for d in self.g.blocked_domains}
        kept = []
        for p in products:
            seller = str(p.raw.get("seller_domain", "")).lower()
            if seller and seller in blocked:
                continue
            if p.supply_quality < self.g.min_supply_quality:
                continue
            if allowed is not None and p.channel.lower() not in allowed:
                continue
            kept.append(p)
        return kept

    def check_plan(self, plan: MediaPlan) -> list[str]:
        """Return a list of violations. Empty means the plan is within limits."""
        violations: list[str] = []
        if plan.total_budget > self.g.max_total_budget + 1e-6:
            violations.append(
                f"total budget {plan.total_budget:.2f} exceeds cap {self.g.max_total_budget:.2f}"
            )
        if self.g.max_daily_budget is not None and plan.daily_budget > self.g.max_daily_budget + 1e-6:
            violations.append(
                f"daily budget {plan.daily_budget:.2f} exceeds cap {self.g.max_daily_budget:.2f}"
            )
        for r in plan.recommendations:
            if r.product.supply_quality < self.g.min_supply_quality:
                violations.append(f"product {r.product.id} below supply-quality floor")
        return violations

    def gate_buy(self, plan: MediaPlan, approved: bool) -> None:
        """Raise GuardrailError unless the plan is clean and a human approved it."""
        violations = self.check_plan(plan)
        if violations:
            self.audit("buy_blocked", plan, {"violations": violations})
            raise GuardrailError("Plan blocked by guardrails: " + "; ".join(violations))
        if self.g.require_approval and not approved:
            self.audit("buy_blocked", plan, {"reason": "approval required"})
            raise GuardrailError(
                "This buy needs explicit human approval. Re-run with --approve once you have "
                "reviewed the plan."
            )

    def audit(self, event: str, plan: MediaPlan, extra: dict | None = None) -> None:
        """Append an immutable record of the decision. Pairs with any compliance review."""
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "brief": plan.brief_name,
            "total_budget": plan.total_budget,
            "products": [r.product.id for r in plan.recommendations],
        }
        if extra:
            record.update(extra)
        with self.audit_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")
