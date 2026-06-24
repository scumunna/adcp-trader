# AdCP Trader

A buyer-side trading agent for the [Ad Context Protocol (AdCP)](https://docs.adcontextprotocol.org).
It brings a real trader's judgment and hard guardrails to agentic media buying.

## The gap this fills

AdCP is the emerging open standard (built on Anthropic's MCP) that lets AI agents discover
inventory, buy media, and report on delivery across advertising platforms. The sell-side
reference agent already exists ([adcontextprotocol/salesagent](https://github.com/adcontextprotocol/salesagent)),
and there is an official Python client SDK.

What does not exist yet is the **buyer's brain**. The protocol gives you `get_products`,
`create_media_buy`, and `get_media_buy_delivery`, but nothing decides:

- which products actually fit the brief and the KPI,
- how to split budget and pace across them,
- and, critically, what stops an agent from overspending or buying something off-policy.

AdCP Trader is that layer. It plans and recommends like a trader, and it refuses to spend a
dollar without passing hard budget caps, a policy engine, and a human approval gate.

## How it works

```
brief  ->  discover (get_products)  ->  rank & recommend (trader brain)
       ->  dry-run media plan  ->  guardrails + human approval
       ->  create_media_buy  ->  monitor delivery  ->  optimization recommendations
```

Read-and-recommend by default. A human approves any spend. Hard budget caps and a policy engine
enforce it. This matches where the industry and the security guidance sit in 2026 (human in
front of high-impact actions).

## Quickstart (mock mode, no live agent needed)

```bash
pip install -e .

# discover, rank, and produce a dry-run plan against sample inventory
adcp-trader plan examples/brief.example.yaml --mock

# same, but evaluate the guardrails and require explicit approval to "buy"
adcp-trader buy examples/brief.example.yaml --mock            # blocked: needs --approve
adcp-trader buy examples/brief.example.yaml --mock --approve  # passes the gate, logs the action
```

Point it at a real AdCP agent by dropping `--mock` and setting the agent URI in `.env`
(see `.env.example`). To run against the open reference sales agent, see `examples/README.md`.

## What maps to what

| AdCP task | Where it lives here |
| --- | --- |
| `get_products` | `adcp_trader/client.py` (discovery) |
| `create_media_buy` | `adcp_trader/client.py`, gated by `adcp_trader/guardrails.py` |
| `get_media_buy_delivery` | `adcp_trader/monitor.py` |

The two layers that are the actual value are `adcp_trader/selection.py` (the trader brain)
and `adcp_trader/guardrails.py` (the seatbelt that enforces budget, policy, and approval).
Selection already applies two real rules from the
[programmatic-skills](https://github.com/scumunna/programmatic-skills) playbooks, reach-and-frequency
headroom and supply-path sanity, so a cheap-but-long-supply-path line and a pristine-but-tiny 1P
segment both get correctly down-ranked. Add more rules the same way.

## Relationship to Programmatic Skills

The selection logic is the executable counterpart to the
[programmatic-skills](https://github.com/scumunna/programmatic-skills) playbooks (bid strategy,
reach and frequency, brand safety, supply-path sanity). Those skills tell an assistant how to
reason; this agent acts on that reasoning, through a protocol, behind a guardrail.

## Status

Early reference MVP. AdCP is an emerging standard whose surface is still moving, so treat the
client wrapper as a thin, replaceable adapter over the official `adcp` SDK.

## License

MIT. See [LICENSE](LICENSE).
