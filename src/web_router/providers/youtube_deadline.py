"""The downloader deadline shared by POSIX and Windows wait loops."""

from __future__ import annotations

import subprocess
import time


def time_left(deadline: float, command: list[str], timeout: float) -> float:
    """Return the remaining wait, or the same timeout on every platform."""
    left = deadline - time.monotonic()
    if left <= 0:
        raise subprocess.TimeoutExpired(command, timeout)
    return left
