"""Discover the local caption executable without importing optional Windows dependencies."""

from __future__ import annotations

import shutil

from web_router.constants_youtube_captions import CAPTIONS_EXECUTABLE


def captions_installed() -> bool:
    """Whether a local yt-dlp executable is on PATH."""
    return shutil.which(CAPTIONS_EXECUTABLE) is not None
