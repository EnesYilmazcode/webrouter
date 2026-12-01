"""Which URLs a batch extract response left unanswered."""

from __future__ import annotations

from typing import Any

from web_router.types import ExtractedDocument, ExtractRequest, ExtractResponse

A, B = "https://a.test/p", "https://b.test/q"
TEXT = "A page with enough text in it to count as the page that was asked for, not a shell."


def test_a_page_echoed_under_a_rewritten_url_is_not_also_reported_left_out() -> None:
    """A batch that rewrote one URL and left another out failed only the one it left out."""
    from tests.conftest import FakeExtractProvider

    def _extract(self: Any, request: ExtractRequest, urls: list[str]) -> ExtractResponse:
        return ExtractResponse(provider="fake", documents=[ExtractedDocument(url=f"{A}/", content=TEXT)])

    provider = type("Rewrites", (FakeExtractProvider,), {"batches_urls": True, "_extract": _extract})()

    response = provider.extract(ExtractRequest(urls=[A, B]))

    assert [document.url for document in response.documents] == [f"{A}/"]
    assert [failure.url for failure in response.failures] == [B]
