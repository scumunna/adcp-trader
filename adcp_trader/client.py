"""Thin adapter over the official `adcp` Python SDK (v6.x).

Wired to the real SDK surface:
  discovery -> get_products(GetProductsRequest)         -> response.products
  buy       -> create_media_buy(CreateMediaBuyRequest)  -> response.media_buy_id
  delivery  -> get_media_buy_delivery(GetMediaBuyDeliveryRequest)

A real AdCP Product is rich (pricing_options, channels, forecast). We map the few fields the
trader brain needs and default the supply signals (reach, hops, deal type) that AdCP does not
carry natively; those are meant to be enriched from a supply-path source before the supply rule
is trusted on live inventory (see the companion spo-auditor project). A `--mock` path returns
sample inventory so the flow is demoable with no live agent.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

from .models import Brief, MediaPlan, Product

# Sample inventory used in mock mode (loosely shaped like get_products output).
# Chosen to exercise the trader brain: a cheap-but-long-supply-path line and a pristine
# but tiny 1P segment should both rank below clean, well-sized inventory.
_MOCK_PRODUCTS = [
    {"id": "olv_sports_direct", "name": "Online Video - Sports (Direct PMP)", "channel": "video", "cpm": 14.0, "supply_quality": 0.85, "reach": 12_000_000, "supply_hops": 1, "authorized": True, "deal_type": "pmp"},
    {"id": "ctv_sports_premium", "name": "Premium CTV - Live Sports", "channel": "ctv", "cpm": 32.0, "supply_quality": 0.95, "reach": 8_000_000, "supply_hops": 1, "authorized": True, "deal_type": "pmp"},
    {"id": "ctv_sports_std", "name": "Standard CTV - Sports Content", "channel": "ctv", "cpm": 24.0, "supply_quality": 0.88, "reach": 6_000_000, "supply_hops": 2, "authorized": True, "deal_type": "open"},
    {"id": "audio_sports_pods", "name": "Audio - Sports Podcasts (PG)", "channel": "audio", "cpm": 18.0, "supply_quality": 0.90, "reach": 3_000_000, "supply_hops": 1, "authorized": True, "deal_type": "pg"},
    {"id": "olv_arbitrage", "name": "Online Video - Cheap Open Exchange", "channel": "video", "cpm": 5.0, "supply_quality": 0.50, "reach": 25_000_000, "supply_hops": 5, "authorized": True, "deal_type": "open"},
    {"id": "crm_retargeting_1p", "name": "1P CRM Retargeting Segment", "channel": "video", "cpm": 35.0, "supply_quality": 0.92, "reach": 25_000, "supply_hops": 0, "authorized": True, "deal_type": "pg"},
    {"id": "mfa_run_of_network", "name": "Run of Network Video", "channel": "video", "cpm": 1.5, "supply_quality": 0.25, "reach": 50_000_000, "supply_hops": 5, "authorized": False, "deal_type": "open"},
]


def _from_mock(payload: dict) -> Product:
    """Map a flat mock payload into our normalized Product."""
    return Product(
        id=str(payload.get("id") or payload.get("name", "unknown")),
        name=str(payload.get("name", "unnamed")),
        channel=str(payload.get("channel", "")),
        cpm=payload.get("cpm"),
        supply_quality=float(payload.get("supply_quality", 1.0)),
        reach=payload.get("reach"),
        supply_hops=int(payload.get("supply_hops", 0)),
        authorized=bool(payload.get("authorized", True)),
        deal_type=str(payload.get("deal_type", "open")),
        raw=payload,
    )


def _from_sdk(p) -> Product:
    """Map a real adcp Product into our normalized Product (best-effort).

    CPM and the pricing_option_id come from the first pricing option. The supply signals the
    trader brain uses (reach, hops, deal type) are not native AdCP fields and default here;
    enrich them from a supply-path source before trusting the supply rule on live inventory.
    """
    raw = p.model_dump() if hasattr(p, "model_dump") else dict(p)
    channels = raw.get("channels") or []
    options = raw.get("pricing_options") or []
    cpm = None
    if options:
        opt = options[0]
        for key in ("fixed_cpm", "cpm", "rate", "price"):
            val = opt.get(key) if isinstance(opt, dict) else getattr(opt, key, None)
            if isinstance(val, (int, float)):
                cpm = float(val)
                break
    return Product(
        id=str(raw.get("product_id") or raw.get("name", "unknown")),
        name=str(raw.get("name", "unnamed")),
        channel=str(channels[0]) if channels else "",
        cpm=cpm,
        supply_quality=1.0,  # AdCP has no native supply-quality; enrich externally
        raw=raw,
    )


def _pricing_option_id(product: Product) -> str | None:
    """The pricing_option_id the agent advertised for this product (required to buy)."""
    if not isinstance(product.raw, dict):
        return None
    options = product.raw.get("pricing_options")
    if options and isinstance(options[0], dict):
        opt = options[0]
        return opt.get("pricing_option_id") or opt.get("id") or opt.get("option_id")
    return product.raw.get("pricing_option_id")


class AdcpTraderClient:
    """Buyer-side wrapper. Discovers products, creates buys, reads delivery."""

    def __init__(self, mock: bool = False) -> None:
        self.mock = mock
        self.agent_id = os.getenv("ADCP_AGENT_ID", "sales_agent_1")
        self.agent_uri = os.getenv("ADCP_AGENT_URI", "")
        self.auth_token = os.getenv("ADCP_AUTH_TOKEN") or None
        self.account_id = os.getenv("ADCP_ACCOUNT_ID", "")
        if not mock and not self.agent_uri:
            raise ValueError(
                "No ADCP_AGENT_URI set. Run with --mock, or copy .env.example to .env "
                "and point it at an AdCP sales agent."
            )

    def _config(self):
        from adcp import AgentConfig

        return AgentConfig(
            id=self.agent_id, agent_uri=self.agent_uri, protocol="mcp", auth_token=self.auth_token
        )

    async def discover(self, brief: Brief) -> list[Product]:
        """get_products: natural-language inventory discovery."""
        query = brief.audience or brief.objective
        if self.mock:
            return [_from_mock(p) for p in _MOCK_PRODUCTS]

        from adcp import ADCPClient, GetProductsRequest

        try:
            async with ADCPClient(self._config()) as client:
                resp = await client.get_products(GetProductsRequest(brief=query, buying_mode="brief"))
        except Exception as exc:  # noqa: BLE001 - surface a clean error to the CLI
            raise RuntimeError(f"get_products failed against {self.agent_uri}: {exc}") from exc
        if getattr(resp, "errors", None):
            raise RuntimeError(f"get_products returned errors: {resp.errors}")
        return [_from_sdk(p) for p in (getattr(resp, "products", None) or [])]

    async def create_buy(self, plan: MediaPlan, brief: Brief) -> str:
        """create_media_buy: reserve the planned packages. Caller must have gated this."""
        if self.mock:
            return f"mock_buy_{plan.brief_name.lower().replace(' ', '_')}"

        if not self.account_id:
            raise RuntimeError(
                "No ADCP_ACCOUNT_ID set. A media buy needs your account (billing identity) with "
                "the sales agent. Set it in .env."
            )

        from adcp import ADCPClient, AccountReference, BrandReference, CreateMediaBuyRequest
        from adcp.types.generated_poc.core.start_timing import StartTiming
        from adcp.types.generated_poc.media_buy.package_request import PackageRequest

        packages = []
        for r in plan.recommendations:
            option_id = _pricing_option_id(r.product)
            if not option_id:
                raise RuntimeError(
                    f"Product {r.product.id} has no pricing_option_id; it must come from the live "
                    "get_products response. Discover against a real agent before buying."
                )
            packages.append(
                PackageRequest(product_id=r.product.id, budget=float(r.allocated_budget), pricing_option_id=option_id)
            )

        start = datetime(brief.flight_start.year, brief.flight_start.month, brief.flight_start.day, tzinfo=timezone.utc)
        end = datetime(brief.flight_end.year, brief.flight_end.month, brief.flight_end.day, tzinfo=timezone.utc)
        request = CreateMediaBuyRequest(
            idempotency_key=str(uuid.uuid4()),
            account=AccountReference(account_id=self.account_id),
            brand=BrandReference(domain=brief.brand_domain),
            packages=packages,
            start_time=StartTiming(start),
            end_time=end,
        )
        try:
            async with ADCPClient(self._config()) as client:
                resp = await client.create_media_buy(request)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"create_media_buy failed: {exc}") from exc
        return str(getattr(resp, "media_buy_id", None) or getattr(resp, "task_id", "unknown"))

    async def delivery(self, media_buy_id: str) -> dict:
        """get_media_buy_delivery: real-time performance for a live buy."""
        if self.mock:
            return {"media_buy_id": media_buy_id, "spend": 0.0, "impressions": 0, "status": "mock"}

        from adcp import ADCPClient, GetMediaBuyDeliveryRequest

        async with ADCPClient(self._config()) as client:
            resp = await client.get_media_buy_delivery(GetMediaBuyDeliveryRequest(media_buy_ids=[media_buy_id]))
        return resp.model_dump() if hasattr(resp, "model_dump") else {"value": str(resp)}
