"""Real subprocess output budgets apply during execution on every supported OS."""

from __future__ import annotations

import asyncio
import os
import sys
import time
from pathlib import Path
from tempfile import TemporaryFile

import pytest

from web_router.constants_youtube_captions import CAPTIONS_MAX_OUTPUT_BYTES
from web_router.providers.youtube_output import check_output, read_output
from web_router.providers.youtube_process import arun_captions, run_captions


def noisy_command(directory: Path, sink: str) -> list[str]:
    helper = f"import time,pathlib;time.sleep(1.5);pathlib.Path({str(directory / 'survived')!r}).touch()"
    target = "sys.stdout.buffer" if sink == "stdout" else "sys.stderr.buffer"
    if sink == "track":
        target = f"open({str(directory / 'captions.en.json3.part')!r},'wb')"
    program = (
        "import pathlib,subprocess,sys,time\n"
        f"subprocess.Popen([sys.executable,'-c',{helper!r}])\n"
        f"stream={target}\n"
        "for _ in range(2048):\n"
        "    stream.write(b'x'*65536);stream.flush();time.sleep(.005)\n"
        f"pathlib.Path({str(directory / 'finished')!r}).touch()\n"
    )
    return [sys.executable, "-c", program]


@pytest.mark.parametrize("sink", ["stdout", "stderr", "track"])
@pytest.mark.parametrize("async_call", [False, True], ids=["sync", "async"])
async def test_oversized_running_download_is_stopped_with_its_helper(
    tmp_path: Path, sink: str, async_call: bool
) -> None:
    args = noisy_command(tmp_path, sink)
    started = time.monotonic()
    with pytest.raises(ValueError, match="temporary output limit"):
        if async_call:
            await arun_captions(args, 10, tmp_path)
        else:
            await asyncio.to_thread(run_captions, args, 10, tmp_path)
    assert time.monotonic() - started < 3
    assert not (tmp_path / "finished").exists()
    await asyncio.sleep(1.6)
    assert not (tmp_path / "survived").exists()


def test_capture_read_is_bounded_even_if_a_helper_wrote_after_the_size_check() -> None:
    with TemporaryFile() as stream:
        stream.write(b"x" * (CAPTIONS_MAX_OUTPUT_BYTES + 1))
        assert len(read_output(stream)) == CAPTIONS_MAX_OUTPUT_BYTES


def test_small_output_and_completed_caption_are_accepted(tmp_path: Path) -> None:
    (tmp_path / "captions.en.json3").write_text('{"events":[]}')
    with TemporaryFile() as stdout, TemporaryFile() as stderr:
        stdout.write(b'"Video title"\n')
        stderr.write(b"download progress\n")
        check_output(stdout, stderr, tmp_path)
        assert read_output(stdout) == b'"Video title"\n'
        assert read_output(stderr) == b"download progress\n"


@pytest.mark.parametrize("sink", ["stdout", "stderr", "track"])
@pytest.mark.parametrize("async_call", [False, True], ids=["sync", "async"])
async def test_completed_download_is_still_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sink: str, async_call: bool
) -> None:
    from web_router.constants_youtube_captions import CAPTIONS_MAX_BYTES

    module = "youtube_windows" if os.name == "nt" else "youtube_process"
    monkeypatch.setattr(f"web_router.providers.{module}.CAPTIONS_OUTPUT_POLL", 1)
    target = "sys.stdout.buffer" if sink == "stdout" else "sys.stderr.buffer"
    size = CAPTIONS_MAX_OUTPUT_BYTES + 1
    if sink == "track":
        target = f"open({str(tmp_path / 'captions.en.json3')!r},'wb')"
        size = CAPTIONS_MAX_BYTES + 1
    args = [sys.executable, "-c", f"import sys; stream={target};stream.write(b'x'*{size});stream.flush()"]
    with pytest.raises(ValueError, match="temporary output limit"):
        if async_call:
            await arun_captions(args, 5, tmp_path)
        else:
            await asyncio.to_thread(run_captions, args, 5, tmp_path)


def test_combined_streams_share_one_capture_budget() -> None:
    with TemporaryFile() as stdout, TemporaryFile() as stderr:
        for stream in (stdout, stderr):
            stream.write(b"x" * (CAPTIONS_MAX_OUTPUT_BYTES // 2 + 1))
            stream.flush()
        with pytest.raises(ValueError, match="temporary output limit"):
            check_output(stdout, stderr, None)


def test_combined_tracks_include_partial_download_files(tmp_path: Path) -> None:
    from web_router.constants_youtube_captions import CAPTIONS_MAX_BYTES

    for name in ("captions.en.json3", "captions.en.json3.part"):
        (tmp_path / name).write_bytes(b"x" * (CAPTIONS_MAX_BYTES // 2 + 1))
    with (
        TemporaryFile() as stdout,
        TemporaryFile() as stderr,
        pytest.raises(ValueError, match="temporary output limit"),
    ):
        check_output(stdout, stderr, tmp_path)


def test_caption_renamed_between_listing_and_stat_is_checked_next_poll(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    partial = tmp_path / "captions.en.json3.part"
    finished = tmp_path / "captions.en.json3"
    partial.write_text('{"events":[]}')
    original_stat = Path.stat

    def rename_before_stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path == partial:
            partial.rename(finished)
        return original_stat(path, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", rename_before_stat)
    with TemporaryFile() as stdout, TemporaryFile() as stderr:
        check_output(stdout, stderr, tmp_path)
        check_output(stdout, stderr, tmp_path)
    assert finished.read_text() == '{"events":[]}'
