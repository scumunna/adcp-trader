# Architecture

## The one idea

AdCP standardizes the *plumbing* of agentic media buying. This project is the *buyer's
judgment and restraint* on top of that plumbing. Two layers carry the value:

- **`selection.py` (the trader brain):** scores discovered products against the brief and
  KPI, explainably. This is where domain expertise lives.
- **`guardrails.py` (the seatbelt):** enforces budget caps, policy, and a human approval
  gate, and writes an audit record. Nothing spends without passing it.

Everything else is glue.

## Flow

```
brief.yaml
   |  client.discover()            -> AdCP get_products (natural-language inventory)
   v
[Product]
   |  guardrails.filter_products() -> drop blocked / low-quality / off-allowlist
   v
[Product]
   |  selection.rank_products()    -> the trader brain: 0..1 fit + rationale
   v
[Recommendation]
   |  planner.build_plan()         -> budget split + pacing, capped at the brief budget
   v
MediaPlan
   |  guardrails.gate_buy()        -> violations? approval? else refuse
   v
   |  client.create_buy()          -> AdCP create_media_buy
   v
media_buy_id
   |  client.delivery() + monitor  -> AdCP get_media_buy_delivery -> recommendations
```

## Mapping to AdCP

| AdCP task | Module |
| --- | --- |
| `get_products` | `client.discover` |
| `create_media_buy` | `client.create_buy` (only after `guardrails.gate_buy`) |
| `get_media_buy_delivery` | `client.delivery` + `monitor.delivery_recommendations` |

Transport is MCP via the official `adcp` SDK. `client.py` is the only file that touches the
wire format, so a protocol change is a one-file change.

## Why this is defensible

- The sell-side reference agent already exists; the buyer-side brain does not.
- It folds two market gaps into one tool: a buyer agent for the emerging standard, and the
  governance/guardrail layer everyone says agentic buying needs.
- It is the executable counterpart to the
  [programmatic-skills](https://github.com/scumunna/programmatic-skills) playbooks.

## Build plan (one focused week)

- **Day 1:** scaffold + `client.py` discovery working in mock and against the reference agent.
- **Day 2:** `models` + `planner` (budget split, pacing) producing a clean dry-run plan.
- **Day 3:** `selection` baseline, then wire in two real programmatic-skills rules
  (frequency headroom, supply-path sanity) so the scoring is more than a toy.
- **Day 4:** `guardrails` hardening + the eval tests green (never overspend, never buy
  unapproved). This is the headline demo.
- **Day 5:** `monitor` pacing recommendations, CLI polish, README demo capture.
- **Days 6-7:** write-up, a 60-second demo, and a contribution-style note to the AdCP
  community (buyer-side reference). Quality over surface area.

## Deliberately out of scope (for now)

Creative generation (`build_creative`), signals activation (`activate_signal`), and the
Sponsored Intelligence conversational surface. They are real AdCP domains and natural v2
extensions, but the wedge is buyer judgment plus guardrails on the media-buy lifecycle.
