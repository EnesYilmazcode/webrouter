"""Vendor HTTP failures expose a chained cause without retaining credentials."""

from __future__ import annotations

import httpx
import pytest

from tests.vendors.conftest import MakeCaller, Recorder
from web_router.exceptions import ProviderError
from web_router.vendors.catalog import VendorCatalog
from web_router.vendors.plan import plan_endpoint


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_http_cause_keeps_status_without_upstream_credentials(
    catalog: VendorCatalog, make_caller: MakeCaller, asynchronous: bool
) -> None:
    status = 404
    secret = "test-only-vendor-credential"
    recorder = Recorder(lambda request: httpx.Response(status, text=f"rejected {secret}", headers={"X-Echo": secret}))
    caller = make_caller(recorder, {"acme": {"api_key": secret, "app_key": secret, "region": "us"}})
    endpoint = catalog.endpoint("acme.metrics.query")
    plan = plan_endpoint(catalog.vendor("acme"), endpoint, {"query": "q", "from": 1})
    try:
        with pytest.raises(ProviderError) as raised:
            if asynchronous:
                await caller.asend(plan)
            else:
                caller.send(plan)
    finally:
        await caller.aclose()
    error = raised.value
    cause = error.__cause__
    assert cause is error.original and isinstance(cause, httpx.HTTPStatusError)
    assert error.status_code == cause.response.status_code == status
    assert secret not in str(error) and secret not in str(cause)
    assert str(cause.request.url) == "" and "authorization" not in cause.request.headers
    assert cause.response.content == b"" and "x-echo" not in cause.response.headers
