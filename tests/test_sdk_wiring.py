"""Verify the client's request shapes are valid against the installed adcp SDK.

Skipped automatically if `adcp` is not installed (mock-only users do not need it).
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest

pytest.importorskip("adcp")


def test_request_shapes_match_real_sdk():
    """The exact requests client.py builds must construct against the real SDK."""
    from adcp import (AccountReference, BrandReference, CreateMediaBuyRequest,
                      GetMediaBuyDeliveryRequest, GetProductsRequest)
    from adcp.types.generated_poc.core.start_timing import StartTiming
    from adcp.types.generated_poc.media_buy.package_request import PackageRequest

    GetProductsRequest(brief="ctv sports audiences", buying_mode="brief")
    GetMediaBuyDeliveryRequest(media_buy_ids=["mb_1"])
    pkg = PackageRequest(product_id="p1", budget=5000.0, pricing_option_id="po_1")
    CreateMediaBuyRequest(
        idempotency_key=str(uuid.uuid4()),
        account=AccountReference(account_id="acct_1"),
        brand=BrandReference(domain="example.com"),
        packages=[pkg],
        start_time=StartTiming(datetime(2026, 7, 1, tzinfo=timezone.utc)),
        end_time=datetime(2026, 7, 31, tzinfo=timezone.utc),
    )


def test_client_refuses_live_without_endpoint():
    """No agent URI configured must refuse to run live (cannot accidentally hit a default)."""
    from adcp_trader.client import AdcpTraderClient

    os.environ.pop("ADCP_AGENT_URI", None)
    with pytest.raises(ValueError):
        AdcpTraderClient(mock=False)
