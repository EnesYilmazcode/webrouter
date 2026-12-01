"""The async GitHub helper only tolerates a repository's missing README."""

from __future__ import annotations

import httpx
import pytest

from web_router import AsyncWebRouter, ProviderError
from web_router.vendors.types import VendorResponse


@pytest.mark.parametrize("resource, status", [("", 404), ("", 429), ("/issues/11", 404)])
async def test_async_context_error_is_optional_only_for_a_missing_readme(
    monkeypatch: pytest.MonkeyPatch, resource: str, status: int
) -> None:
    async def read(self: AsyncWebRouter, endpoint: str, params: dict[str, object]) -> VendorResponse:
        if endpoint in {"github.repos.get", "github.issues.get"}:
            return VendorResponse(
                vendor="github",
                endpoint=endpoint,
                method="GET",
                url="https://api.github.com/repos/example/project",
                status_code=200,
                data={"name": "project"},
            )
        cause = httpx.HTTPStatusError(
            "context unavailable", request=httpx.Request("GET", ""), response=httpx.Response(status)
        )
        raise ProviderError("github", "context unavailable", original=cause) from cause

    monkeypatch.setattr(AsyncWebRouter, "call_data_api", read)
    async with AsyncWebRouter() as router:
        if not resource and status == 404:
            result = await router.github_read("https://github.com/example/project")
            assert result.resource["name"] == "project" and result.readme is None
        else:
            with pytest.raises(ProviderError) as raised:
                await router.github_read("https://github.com/example/project" + resource)
            assert raised.value.status_code == status
