"""Caption timeouts and cancellation must stop the downloader's helper tree."""

from __future__ import annotations

import asyncio
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from tests.youtube_process_helpers import await_started, wait_started
from web_router import AsyncWebRouter, DeadlineExceededError, WebRouter

VIDEO = "https://youtu.be/jNQXAC9IVRw"
pytestmark = pytest.mark.skipif(os.name != "posix", reason="fixture uses a Unix executable")


@pytest.fixture
def slow_downloader(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    marker = tmp_path / "survived"
    helper = (
        "import time,pathlib\n"
        f"pathlib.Path({str(tmp_path / 'started')!r}).touch()\n"
        f"while not pathlib.Path({str(tmp_path / 'probe')!r}).exists():time.sleep(.01)\n"
        f"pathlib.Path({str(marker)!r}).touch();time.sleep(4)"
    )
    script = (
        f"#!{sys.executable}\nimport subprocess,sys,time,pathlib\n"
        f"subprocess.Popen([sys.executable, '-c', {helper!r}])\n"
        "time.sleep(5)\n"
    )
    executable = tmp_path / "yt-dlp"
    executable.write_text(script)
    executable.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    return marker


def test_sync_timeout_stops_helpers_without_waiting_for_their_pipes(slow_downloader: Path) -> None:
    with WebRouter() as router, ThreadPoolExecutor(max_workers=1) as pool:
        router.get_extract_provider("youtube-captions")
        started = time.monotonic()
        task = pool.submit(router.extract, VIDEO, provider="youtube-captions", timeout=1)
        wait_started(slow_downloader.parent / "started")
        with pytest.raises(DeadlineExceededError):
            task.result(timeout=3)
    assert time.monotonic() - started < 3
    (slow_downloader.parent / "probe").touch()
    time.sleep(0.2)
    assert not slow_downloader.exists()


@pytest.mark.parametrize("cancel", [False, True], ids=["deadline", "cancellation"])
async def test_async_call_stops_helpers(slow_downloader: Path, cancel: bool) -> None:
    async with AsyncWebRouter() as router:
        router.get_extract_provider("youtube-captions")
        task = asyncio.create_task(router.extract(VIDEO, provider="youtube-captions", timeout=5 if cancel else 1))
        started = time.monotonic()
        await await_started(slow_downloader.parent / "started")
        if cancel:
            task.cancel()
        with pytest.raises(asyncio.CancelledError if cancel else DeadlineExceededError):
            await task
    assert time.monotonic() - started < 3
    (slow_downloader.parent / "probe").touch()
    await asyncio.sleep(0.2)
    assert not slow_downloader.exists()


async def test_cancel_requested_during_startup_stops_helpers(
    slow_downloader: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import contextlib
    import signal
    import subprocess
    from typing import Any

    original = subprocess.Popen
    launched: list[subprocess.Popen[bytes]] = []

    def launch(*args: Any, **kwargs: Any) -> subprocess.Popen[bytes]:
        process = original(*args, **kwargs)
        launched.append(process)
        wait_started(slow_downloader.parent / "started")
        task = asyncio.current_task()
        assert task is not None
        task.cancel()
        return process

    monkeypatch.setattr(subprocess, "Popen", launch)
    try:
        async with AsyncWebRouter() as router:
            task = asyncio.create_task(router.extract(VIDEO, provider="youtube-captions", timeout=5))
            with pytest.raises(asyncio.CancelledError):
                await task
        (slow_downloader.parent / "probe").touch()
        await asyncio.sleep(0.2)
        assert not slow_downloader.exists()
    finally:
        for process in launched:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
