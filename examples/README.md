# Running AdCP Trader

## Mock mode (no network)

```bash
pip install -e .
adcp-trader plan examples/brief.example.yaml --mock
adcp-trader buy  examples/brief.example.yaml --mock            # refused: needs approval
adcp-trader buy  examples/brief.example.yaml --mock --approve  # passes the gate
adcp-trader monitor mock_buy_q3_ctv_sports_signups --mock
```

In mock mode the client returns six sample products (including one low-quality
run-of-network line that the guardrails filter out at `min_supply_quality: 0.5`).

## Against a real AdCP sales agent

1. Copy `.env.example` to `.env` and set `ADCP_AGENT_URI` (and `ADCP_AUTH_TOKEN` if needed).
2. Drop the `--mock` flag.

To stand up an agent to buy from, the open reference sell-side implementation is
[adcontextprotocol/salesagent](https://github.com/adcontextprotocol/salesagent). Point
`ADCP_AGENT_URI` at it once it is running.

## Note on the SDK surface

`adcp_trader/client.py` is a thin adapter over the official `adcp` package. AdCP is an
emerging standard, so confirm the exact response attribute paths (marked with TODO) against
the SDK version you install, and adjust the mapping in `client.py` only.
