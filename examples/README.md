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

`adcp_trader/client.py` is wired to the official `adcp` package (v6.x): discovery reads
`response.products`, a buy builds a `PackageRequest` (product_id + budget + pricing_option_id)
into `create_media_buy`, and delivery uses `media_buy_ids`. One honest caveat: AdCP products do
not carry supply signals (reach, hops, deal type), so on live inventory those default and the
supply and frequency rules go neutral until you enrich them from a supply-path source. That
enrichment is exactly what the companion spo-auditor produces.
