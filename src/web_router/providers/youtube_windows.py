"""Own a Windows downloader tree from before its first instruction until cleanup."""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryFile
from threading import Lock
from typing import Any, BinaryIO
from uuid import uuid4

import win32api
import win32event
import win32job
import win32process

from web_router.constants import MS_PER_SECOND
from web_router.constants_youtube_captions import (
    CAPTIONS_OUTPUT_POLL,
    CAPTIONS_WINDOWS_TICK_MS,
    MSG_CAPTIONS_CANCELLED,
    MSG_CAPTIONS_JOB_NAME,
)
from web_router.providers.youtube_deadline import time_left
from web_router.providers.youtube_output import check_output, read_output
from web_router.providers.youtube_windows_launch import launch_suspended


class WindowsDownload:
    """A kill-on-close job, shared with an async caller that may cancel its worker."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._job: Any = win32job.CreateJobObject(None, MSG_CAPTIONS_JOB_NAME.format(id=uuid4().hex))
        try:
            limits = win32job.QueryInformationJobObject(self._job, win32job.JobObjectExtendedLimitInformation)
            limits["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            win32job.SetInformationJobObject(self._job, win32job.JobObjectExtendedLimitInformation, limits)
        except BaseException:
            self.close()
            raise

    def run(
        self, command: list[str], timeout: float, directory: Path | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        """Run with file-backed output so descendants cannot hold communicate's pipes open."""
        try:
            with TemporaryFile() as stdout, TemporaryFile() as stderr, open(os.devnull, "rb") as stdin:
                process = self._start(command, stdin, stdout, stderr)
                code = self._wait(process, command, timeout, stdout, stderr, directory)
                check_output(stdout, stderr, directory)
                return subprocess.CompletedProcess(command, code, read_output(stdout), read_output(stderr))
        finally:
            self.close()

    def _wait(
        self,
        process: Any,
        command: list[str],
        timeout: float,
        stdout: BinaryIO,
        stderr: BinaryIO,
        directory: Path | None,
    ) -> int:
        try:
            deadline = time.monotonic() + timeout
            while True:
                check_output(stdout, stderr, directory)
                left = time_left(deadline, command, timeout)
                milliseconds = max(CAPTIONS_WINDOWS_TICK_MS, int(min(left, CAPTIONS_OUTPUT_POLL) * MS_PER_SECOND))
                if win32event.WaitForSingleObject(process, milliseconds) != win32event.WAIT_TIMEOUT:
                    time_left(deadline, command, timeout)
                    return int(win32process.GetExitCodeProcess(process))
        finally:
            self.close()
            win32event.WaitForSingleObject(process, win32event.INFINITE)
            win32api.CloseHandle(process)

    def close(self) -> None:
        """Stop all descendants, even if the downloader has already exited."""
        with self._lock:
            if self._job is not None:
                job, self._job = self._job, None
                job.Close()

    def _start(self, command: list[str], stdin: BinaryIO, stdout: BinaryIO, stderr: BinaryIO) -> Any:
        with self._lock:
            if self._job is None:
                raise RuntimeError(MSG_CAPTIONS_CANCELLED)
            process, thread = launch_suspended(command, (stdin, stdout, stderr))
            try:
                # Assignment precedes execution, so even a fast helper cannot escape the job.
                win32job.AssignProcessToJobObject(self._job, process)
                win32process.ResumeThread(thread)
            except BaseException:
                win32process.TerminateProcess(process, 1)
                win32event.WaitForSingleObject(process, win32event.INFINITE)
                win32api.CloseHandle(process)
                raise
            finally:
                win32api.CloseHandle(thread)
        return process
