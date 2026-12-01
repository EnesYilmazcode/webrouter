"""Read caption text and optional video-title metadata without inventing either."""

from __future__ import annotations

import json
import logging
from typing import Any

from web_router.constants_production import LOGGER_NAME
from web_router.constants_youtube_captions import (
    CAPTIONS_EVENTS,
    CAPTIONS_SEGMENTS,
    CAPTIONS_TEXT,
    MSG_CAPTIONS_INVALID,
    MSG_CAPTIONS_TITLE,
)


def caption_text(payload: Any) -> str:
    """Join every non-empty JSON3 caption line, preserving repeated events."""
    if not isinstance(payload, dict) or not isinstance(payload.get(CAPTIONS_EVENTS), list):
        raise ValueError(MSG_CAPTIONS_INVALID)
    lines: list[str] = []
    for event in payload[CAPTIONS_EVENTS]:
        if not isinstance(event, dict) or not isinstance(segments := event.get(CAPTIONS_SEGMENTS), list):
            continue
        text = "".join(segment.get(CAPTIONS_TEXT, "") for segment in segments if isinstance(segment, dict))
        lines.extend(line for line in map(str.strip, text.splitlines()) if line)
    return "\n".join(lines)


def caption_title(stdout: bytes) -> str:
    """Decode the printed title; log unreadable metadata and return an empty string."""
    try:
        title = json.loads(stdout)
    except ValueError:
        title = None
    if isinstance(title, str):
        return title
    logging.getLogger(LOGGER_NAME).warning(MSG_CAPTIONS_TITLE)
    return ""
