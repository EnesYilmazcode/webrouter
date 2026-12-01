"""Completion respects deadlines, and cancellation retains ownership through worker cleanup."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from typing import Any

import pytest

from web_router.providers import youtube_deadline, youtube_process


class PausedDownload:
    """A real worker thread held between cancellation and its final directory access."""

    def __init__(self, error: BaseException | None) -> None:
        self.error = error
        self.started, self.closed, self.finishing = Event(), Event(), Event()
        self.release, self.finished = Event(), Event()
        self.directory_alive: bool | None = None

    def run(
        self, command: list[str], timeout: float, directory: Path | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        """Finish the directory access only after the test releases cleanup."""
        try:
            self.started.set()
            assert self.closed.wait(timeout)
            self.finishing.set()
            assert self.release.wait(timeout)
            assert directory is not None
            self.directory_alive = directory.exists()
            if self.error is not None:
                raise self.error
            return subprocess.CompletedProcess(command, 0, b"", b"")
        finally:
            self.finished.set()

    def close(self) -> None:
        """Tell the worker that its owned process tree was closed."""
        self.closed.set()


@pytest.mark.parametrize(
    "error",
    [None, FileNotFoundError("worker output check failed"), asyncio.CancelledError("worker cancelled")],
    ids=["success", "output-error", "worker-cancelled"],
)
async def test_double_cancel_waits_for_worker_before_removing_its_directory(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, error: BaseException | None
) -> None:
    download = PausedDownload(error)
    monkeypatch.setattr(youtube_process, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(youtube_process, "WindowsDownload", lambda: download, raising=False)

    async def call() -> None:
        with TemporaryDirectory() as directory:
            await youtube_process.arun_captions(["downloader"], 5, Path(directory))

    task = asyncio.create_task(call())
    try:
        assert await asyncio.to_thread(download.started.wait, 2)
        task.cancel("caller cancelled")
        assert await asyncio.to_thread(download.finishing.wait, 2)
        task.cancel()
        await asyncio.sleep(0.05)
        assert not task.done()
    finally:
        download.release.set()
        with pytest.raises(asyncio.CancelledError, match="caller cancelled"):
            await task
        assert await asyncio.to_thread(download.finished.wait, 3)
    assert download.directory_alive is True
    records = [record for record in caplog.records if record.name == "web_router"]
    if error is None or isinstance(error, asyncio.CancelledError):
        assert records == []
    else:
        assert len(records) == 1
        assert records[0].getMessage() == "caption download worker failed during cancellation cleanup"
        assert records[0].exc_info is not None
        assert records[0].exc_info[1] is error


@pytest.mark.parametrize("async_call", [False, True], ids=["sync", "async"])
async def test_completed_process_still_obeys_timeout(monkeypatch: pytest.MonkeyPatch, async_call: bool) -> None:
    completed = Event()
    command = [sys.executable, "-c", "print('late-caption-result')"]
    if os.name == "nt":
        import win32event

        original_wait = win32event.WaitForSingleObject

        def wait(handle: Any, milliseconds: int) -> int:
            result = original_wait(handle, milliseconds)
            if result == win32event.WAIT_OBJECT_0:
                completed.set()
            return int(result)

        monkeypatch.setattr(win32event, "WaitForSingleObject", wait)
    else:
        original_poll = subprocess.Popen.poll

        def poll(process: subprocess.Popen[bytes]) -> int | None:
            result = original_poll(process)
            if process.args is command and result is not None:
                completed.set()
            return result

        monkeypatch.setattr(subprocess.Popen, "poll", poll)
    clock = SimpleNamespace(monotonic=lambda: float("inf") if completed.is_set() else time.monotonic())
    monkeypatch.setattr(youtube_deadline, "time", clock)
    with pytest.raises(subprocess.TimeoutExpired):
        if async_call:
            await youtube_process.arun_captions(command, 2)
        else:
            await asyncio.to_thread(youtube_process.run_captions, command, 2)
    assert completed.is_set()
