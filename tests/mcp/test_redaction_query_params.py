"""Whole-name matching for credential query parameters in MCP tool output."""

from __future__ import annotations

import pytest

from web_router.constants import MCP_REDACTED
from web_router.mcp.shaping import redact


@pytest.mark.parametrize(
    "param",
    ["refresh_token", "id_token", "client_secret", "secret", "password", "passwd", "private_key", "access_key"],
)
def test_a_named_credential_in_a_query_is_redacted(param: str) -> None:
    assert redact(f"went to https://example.com/cb?{param}=s&x=1") == (f"went to {MCP_REDACTED}", 1)


@pytest.mark.parametrize("param", ["pageToken", "csrf_token", "monkey"])
def test_a_query_parameter_that_only_ends_like_a_credential_is_kept(param: str) -> None:
    text = f"next page: https://example.com/list?{param}=abc"

    assert redact(text) == (text, 0)
