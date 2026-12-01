"""A YouTube-specific live input; generic page extraction tests use other sites."""

from __future__ import annotations

import pytest

from web_router import WebRouter
from web_router.providers.youtube_available import captions_installed

pytestmark = [pytest.mark.integration, pytest.mark.skipif(not captions_installed(), reason="no yt-dlp binary")]


def test_public_caption_track_and_an_unsupported_site() -> None:
    with WebRouter() as router:
        response = router.extract(
            ["https://www.youtube.com/watch?v=jNQXAC9IVRw", "https://example.com"],
            provider="youtube-captions",
            timeout=35,
        )
    document = response.documents[0]
    assert document.content and document.title
    assert document.format == "text"
    assert response.raw[0]["events"]
    assert len(response.failures) == 1
    assert response.failures[0].url == "https://example.com"
    assert response.failures[0].kind == "bad_request"
