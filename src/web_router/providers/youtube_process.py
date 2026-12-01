"""Run the caption downloader with ownership of its helper processes."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import signal
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryFile
from typing import BinaryIO

from web_router.constants_production import LOGGER_NAME
from web_router.constants_youtube_captions import CAPTIONS_OUTPUT_POLL, MSG_CAPTIONS_CLEANUP
from web_router.providers.youtube_deadline import time_left
from web_router.providers.youtube_output import check_output, read_output

if os.name == "nt":
    from web_router.providers.youtube_windows import WindowsDownload


def run_captions(
    command: list[str], timeout: float, directory: Path | None = None
) -> subprocess.CompletedProcess[bytes]:
    """Collect one download, stopping its helpers before returning or raising."""
    if os.name == "nt":
        return WindowsDownload().run(command, timeout, directory)
    with (
        TemporaryFile() as stdout,
        TemporaryFile() as stderr,
        _spawn(command, stdout, stderr) as process,
    ):
        deadline = time.monotonic() + timeout
        try:
            while process.poll() is None:
                check_output(stdout, stderr, directory)
                left = time_left(deadline, command, timeout)
                time.sleep(min(CAPTIONS_OUTPUT_POLL, left))
            time_left(deadline, command, timeout)
        finally:
            _stop(process)
            process.wait()
        check_output(stdout, stderr, directory)
        return subprocess.CompletedProcess(command, process.returncode, read_output(stdout), read_output(stderr))


async def arun_captions(
    command: list[str], timeout: float, directory: Path | None = None
) -> subprocess.CompletedProcess[bytes]:
    """Collect one async download, including cleanup when its caller cancels."""
    if os.name == "nt":
        download = WindowsDownload()
        task = asyncio.create_task(asyncio.to_thread(download.run, command, timeout, directory))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            download.close()
            try:
                await _finish_worker(task)
            except asyncio.CancelledError:
                pass
            except Exception:
                logging.getLogger(LOGGER_NAME).warning(MSG_CAPTIONS_CLEANUP, exc_info=True)
            raise
    with TemporaryFile() as stdout, TemporaryFile() as stderr, _spawn(command, stdout, stderr) as process:
        deadline = time.monotonic() + timeout
        try:
            while process.poll() is None:
                check_output(stdout, stderr, directory)
                left = time_left(deadline, command, timeout)
                await asyncio.sleep(min(CAPTIONS_OUTPUT_POLL, left))
            time_left(deadline, command, timeout)
        finally:
            _stop(process)
            await asyncio.to_thread(process.wait)
        check_output(stdout, stderr, directory)
        return subprocess.CompletedProcess(command, process.returncode, read_output(stdout), read_output(stderr))


async def _finish_worker(task: asyncio.Task[subprocess.CompletedProcess[bytes]]) -> None:
    """Keep ownership until the worker finishes, despite repeated caller cancellation."""
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            continue
    task.result()


def _spawn(command: list[str], stdout: BinaryIO, stderr: BinaryIO) -> subprocess.Popen[bytes]:
    # No await between creation and ownership: cancellation first arrives inside the cleanup scope.
    return subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, start_new_session=True)


def _stop(process: subprocess.Popen[bytes]) -> None:
    # Helpers belong to the downloader's process group even when the parent has already exited.
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)
    if process.poll() is None:
        process.kill()
