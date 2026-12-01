"""Native Windows evidence for downloader ownership, including an already-exited parent."""

from __future__ import annotations

import asyncio
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.youtube_process_helpers import await_started
from web_router.providers.youtube_process import arun_captions, run_captions

win32api = pytest.importorskip("win32api", reason="native Windows process tests")
win32con = pytest.importorskip("win32con")
win32event = pytest.importorskip("win32event")
pywintypes = pytest.importorskip("pywintypes")


def command(directory: Path, *, wait: bool, close_output: bool = False, code: int = 0) -> list[str]:
    """A local downloader stand-in that creates a long-lived helper before exiting or waiting."""
    helper = ("import os,time;os.close(1);os.close(2);" if close_output else "import time;") + "time.sleep(4)"
    program = (
        "import pathlib,subprocess,sys,time;"
        f"child=subprocess.Popen([sys.executable,'-c',{helper!r}]);"
        f"pathlib.Path({str(directory / 'child')!r}).write_text(str(child.pid));"
        f"time.sleep({4 if wait else 0});print('downloaded');sys.exit({code})"
    )
    return [sys.executable, "-c", program]


def assert_helper_stopped(directory: Path) -> None:
    """An actual helper handle must be signalled, rather than trusting a cleanup call count."""
    pid = int((directory / "child").read_text())
    try:
        handle = win32api.OpenProcess(win32con.SYNCHRONIZE, False, pid)
    except pywintypes.error as exc:
        assert exc.winerror == 87  # an exited process no longer has a PID to open
    else:
        try:
            assert win32event.WaitForSingleObject(handle, 1000) == win32event.WAIT_OBJECT_0
        finally:
            handle.Close()


@pytest.mark.parametrize("mode", ["timeout", "success", "failure"])
@pytest.mark.parametrize("close_output", [False, True], ids=["inherited-output", "closed-output"])
def test_sync_download_stops_helpers_after_timeout_or_parent_exit(
    tmp_path: Path, mode: str, close_output: bool
) -> None:
    args = command(tmp_path, wait=mode == "timeout", close_output=close_output, code=7 if mode == "failure" else 0)
    started = time.monotonic()
    if mode == "timeout":
        with pytest.raises(subprocess.TimeoutExpired):
            run_captions(args, 0.5)
    else:
        result = run_captions(args, 2)
        assert result.returncode == (7 if mode == "failure" else 0)
        assert result.stdout.strip() == b"downloaded"
    assert time.monotonic() - started < 3
    assert_helper_stopped(tmp_path)


@pytest.mark.parametrize("cancel", [False, True], ids=["timeout", "cancellation"])
async def test_async_download_stops_the_actual_helper(tmp_path: Path, cancel: bool) -> None:
    args = command(tmp_path, wait=True)
    started = time.monotonic()
    task = asyncio.create_task(arun_captions(args, 3 if cancel else 0.5))
    if cancel:
        await await_started(tmp_path / "child")
        task.cancel()
    with pytest.raises(asyncio.CancelledError if cancel else subprocess.TimeoutExpired):
        await task
    assert time.monotonic() - started < 3
    assert_helper_stopped(tmp_path)


def test_job_assignment_failure_does_not_execute_the_suspended_downloader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import win32job

    def refuse(*args: object) -> None:
        raise RuntimeError("assignment refused")

    monkeypatch.setattr(win32job, "AssignProcessToJobObject", refuse)
    with pytest.raises(RuntimeError, match="assignment refused"):
        run_captions(command(tmp_path, wait=True), 0.5)
    assert not (tmp_path / "child").exists()


def test_download_does_not_inherit_an_unrelated_application_handle() -> None:
    import os

    event = win32event.CreateEvent(None, True, False, None)
    os.set_handle_inheritable(int(event), True)
    program = (
        "import win32event,pywintypes\n"
        "try:\n"
        f"    win32event.SetEvent({int(event)})\n"
        "except pywintypes.error:\n"
        "    pass\n"
    )
    try:
        assert run_captions([sys.executable, "-c", program], 2).returncode == 0
        assert win32event.WaitForSingleObject(event, 0) == win32event.WAIT_TIMEOUT
    finally:
        event.Close()


def test_independent_download_job_cannot_keep_another_helpers_alive(tmp_path: Path) -> None:
    from web_router.providers.youtube_windows import WindowsDownload

    other = WindowsDownload()
    try:
        assert run_captions(command(tmp_path, wait=False), 2).returncode == 0
        assert_helper_stopped(tmp_path)
    finally:
        other.close()
