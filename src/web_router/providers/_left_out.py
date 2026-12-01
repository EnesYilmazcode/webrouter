"""Requested URLs missing from a batch extract response."""

from __future__ import annotations

from collections.abc import Sequence

from web_router.constants import MSG_EXTRACT_NO_DOCUMENT
from web_router.providers._url_match import owners
from web_router.types import ExtractFailure, ExtractResponse


def left_out(response: ExtractResponse, asked: Sequence[str]) -> list[ExtractFailure]:
    """A failure for each of ``asked`` that ``response`` mentions neither as a document nor as a failure.

    A backend can answer 200 with a payload its mapping did not expect --
    Oxylabs returns no result tagged with the format asked for, a batching
    backend leaves a URL out of its list -- and the URL would otherwise vanish
    from a call that partly succeeded. A URL is read as
    :func:`~._url_match.owners` reads it, so one echoed rewritten was answered.
    """
    answered = [document.url for document in response.documents] + [failure.url for failure in response.failures]
    if len(answered) >= len(asked):
        return []
    mentioned = set(owners(answered, asked))
    return [ExtractFailure(url=url, error=MSG_EXTRACT_NO_DOCUMENT) for url in asked if url not in mentioned]
