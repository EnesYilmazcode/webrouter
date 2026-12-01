"""Bound captured output and check caption downloads while they are running."""

from __future__ import annotations

import os
from pathlib import Path
from typing import BinaryIO

from web_router.constants_youtube_captions import (
    CAPTIONS_MAX_BYTES,
    CAPTIONS_MAX_OUTPUT_BYTES,
    MSG_CAPTIONS_OUTPUT_SIZE,
)


def check_output(stdout: BinaryIO, stderr: BinaryIO, directory: Path | None) -> None:
    """Check file sizes without reading their contents into memory."""
    captured = os.fstat(stdout.fileno()).st_size + os.fstat(stderr.fileno()).st_size
    downloaded = 0
    if directory is not None:
        for path in directory.iterdir():
            try:
                downloaded += path.stat().st_size
            except FileNotFoundError:
                continue  # yt-dlp can rename a completed subtitle between listing and stat.
    if captured > CAPTIONS_MAX_OUTPUT_BYTES or downloaded > CAPTIONS_MAX_BYTES:
        raise ValueError(MSG_CAPTIONS_OUTPUT_SIZE)


def read_output(stream: BinaryIO) -> bytes:
    """Read at most the capture budget, after the entire helper tree has stopped."""
    stream.seek(0)
    return stream.read(CAPTIONS_MAX_OUTPUT_BYTES)
