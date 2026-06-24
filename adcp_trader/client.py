"""Thin adapter over the official `adcp` Python SDK.

Keep this layer deliberately small. AdCP is still moving, so when the SDK shape
changes you should only have to touch this file. Everything downstream speaks the
normalized models in models.py.

A `--mock` path returns sample inventory so the whole flow is demoable with no live
agent. Swap in a real AdCP sales agent by setting ADCP_AGENT_URI in .env.
"""

from __future__ import annotations

import os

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


def _to_product(payload: dict) -> Product:
    """Map one SDK/mock product payload into our normalized Product."""
    return Product(
        id=str(payload.get("id") or payload.get("product_id") or payload.get("name", "unknown")),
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


class AdcpTraderClient:
    """Buyer-side wrapper. Discovers products, creates buys, reads delivery."""

    def __init__(self, mock: bool = False) -> None:
        self.mock = mock
        self.agent_id = os.getenv("ADCP_AGENT_ID", "sales_agent_1")
        self.agent_uri = os.getenv("ADCP_AGENT_URI", "")
        self.auth_token = os.getenv("ADCP_AUTH_TOKEN") or None
        if not mock and not self.agent_uri:
            raise ValueError(
                "No ADCP_AGENT_URI set. Run with --mock, or copy .env.example to .env "
                "and point it at an AdCP sales agent."
            )

    def _config(self):
        # Imported lazily so --mock works without the SDK installed.
        from adcp import AgentConfig

        return AgentConfig(
            id=self.agent_id,
            agent_uri=self.agent_uri,
            protocol="mcp",
            auth_token=self.auth_token,
        )

    async def discover(self, brief: Brief) -> list[Product]:
        """get_products: natural-language inventory discovery."""
        query = brief.audience or brief.objective
        if self.mock:
            return [_to_product(p) for p in _MOCK_PRODUCTS]

        from adcp import ADCPClient, GetProductsRequest

        try:
            async with ADCPClient(self._config()) as client:
                result = await client.get_products(
                    GetProductsRequest(brief=query, buying_mode="brief")
                )
        except Exception as exc:  # noqa: BLE001 - surface a clean error to the CLI
            raise RuntimeError(f"get_products failed against {self.agent_uri}: {exc}") from exc
        if not getattr(result, "success", False):
            raise RuntimeError(f"get_products returned no success: {result}")
        # TODO: confirm the exact attribute path for products against the installed SDK.
        return [_to_product(_as_dict(p)) for p in result.data.products]

    async def create_buy(self, plan: MediaPlan, brand_domain: str) -> str:
        """create_media_buy: reserve the planned packages. Caller must have gated this."""
        if self.mock:
            return f"mock_buy_{plan.brief_name.lower().replace(' ', '_')}"

        from adcp import ADCPClient, BrandReference, CreateMediaBuyRequest

        packages = [{"package_id": r.product.id, "quantity": _impressions(r)} for r in plan.recommendations]
        try:
            async with ADCPClient(self._config()) as client:
                result = await client.create_media_buy(
                    CreateMediaBuyRequest(brand=BrandReference(domain=brand_domain), packages=packages)
                )
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"create_media_buy failed: {exc}") from exc
        if not getattr(result, "success", False):
            raise RuntimeError(f"create_media_buy returned no success: {result}")
        return str(result.data.media_buy_id)

    async def delivery(self, media_buy_id: str) -> dict:
        """get_media_buy_delivery: real-time performance for a live buy."""
        if self.mock:
            return {"media_buy_id": media_buy_id, "spend": 0.0, "impressions": 0, "status": "mock"}

        from adcp import ADCPClient

        async with ADCPClient(self._config()) as client:
            # TODO: confirm the SDK method name/signature for delivery in your version.
            result = await client.get_media_buy_delivery(media_buy_id)
        return _as_dict(getattr(result, "data", result))


def _impressions(rec) -> int:
    """Convert an allocated budget at a CPM into a purchasable impression quantity."""
    cpm = rec.product.cpm or 0
    return int(rec.allocated_budget / cpm * 1000) if cpm else 0


def _as_dict(obj) -> dict:
    """Best-effort coerce an SDK object into a plain dict."""
    if isinstance(obj, dict):
        return obj
    for attr in ("model_dump", "dict", "__dict__"):
        val = getattr(obj, attr, None)
        if callable(val):
            return val()
        if isinstance(val, dict):
            return val
    return {"value": str(obj)}
