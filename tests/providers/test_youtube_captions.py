"""Verify YouTube caption extraction through both routers with a fake yt-dlp."""

from __future__ import annotations

import os
import subprocess
import sys
import warnings
from pathlib import Path

import pytest

from web_router import AsyncWebRouter, ProviderError, UnsupportedFormatError, UnsupportedParameterError, WebRouter
from web_router.exceptions import ConfigurationError
from web_router.registry import configured_extract_providers

VIDEO = "https://youtu.be/jNQXAC9IVRw?si=example"
BLOCKED = "https://youtube.com.example/watch?v=jNQXAC9IVRw"
MISSING = "https://www.youtube.com/shorts/abcdefghijk"

_FAKE = """
import json
import pathlib
import re
import sys

args = sys.argv[1:]
url = args[-1]
assert args[-2] == "--" and "--ignore-config" in args and "--skip-download" in args
assert "--no-plugin-dirs" in args and "--no-playlist" in args
assert url.startswith("https://www.youtube.com/watch?v=")
if url.endswith("abcdefghijk"):
    sys.exit(0)
assert url.endswith("jNQXAC9IVRw")
language = re.sub(r"[^a-zA-Z-]", "", args[args.index("--sub-langs") + 1])
output = args[args.index("-o") + 1].replace("%(ext)s", language + ".json3")
events = [
    {"segs": [{"utf8": "hello "}, {"utf8": "world"}], "tStartMs": 1000},
    {"segs": [{"utf8": "hello world"}, {"utf8": "\\nnext line"}], "tStartMs": 2000},
    {"wWinId": 1},
]
pathlib.Path(output).write_text(json.dumps({"events": events}), encoding="utf-8")
print(json.dumps("Example video"))
"""


@pytest.fixture
def downloader(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if os.name != "posix":
        pytest.skip("fixture uses a Unix executable script")
    command = tmp_path / "yt-dlp"
    command.write_text(f"#!{sys.executable}\n{_FAKE}", encoding="utf-8")
    command.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))


@pytest.mark.parametrize(
    "url",
    [VIDEO, "http://www.youtube.com/watch?v=jNQXAC9IVRw&t=1", "https://m.youtube.com/shorts/jNQXAC9IVRw"],
)
def test_captions_via_router(downloader: None, url: str) -> None:
    assert "youtube-captions" in configured_extract_providers()
    with WebRouter() as router:
        response = router.extract(url, provider="youtube-captions", provider_options={"language": "pt-BR"})
    doc = response.documents[0]
    assert (doc.url, doc.title, doc.format, doc.content) == (
        url,
        "Example video",
        "text",
        "hello world\nhello world\nnext line",
    )
    assert doc.extra == {"language": "pt-BR"}
    assert response.raw[0]["events"][0]["tStartMs"] == 1000


@pytest.mark.asyncio
async def test_async_batch_keeps_successes_and_reports_failures(downloader: None) -> None:
    async with AsyncWebRouter() as router:
        response = await router.extract([VIDEO, BLOCKED, MISSING], provider="youtube-captions")
    assert [doc.url for doc in response.documents] == [VIDEO]
    assert {failure.url: failure.kind for failure in response.failures} == {
        BLOCKED: "bad_request",
        MISSING: "not_found",
    }


def test_missing_and_unsupported_options(downloader: None) -> None:
    with WebRouter() as router:
        with pytest.raises(UnsupportedFormatError):
            router.extract(VIDEO, provider="youtube-captions", format="html")
        with pytest.raises(UnsupportedParameterError):
            router.extract(VIDEO, provider="youtube-captions", provider_options={"language": "all,-live_chat"})
        with pytest.raises(UnsupportedParameterError):
            router.extract(VIDEO, provider="youtube-captions", provider_options={"cookies": "cookies.txt"})
        with pytest.raises(ProviderError, match="no captions available"):
            router.extract(MISSING, provider="youtube-captions")


def test_missing_executable_reports_setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    assert "youtube-captions" not in configured_extract_providers()
    with WebRouter() as router, pytest.raises(ConfigurationError, match="Install yt-dlp"):
        router.extract(VIDEO, provider="youtube-captions")


async def test_async_downloader_timeout_keeps_its_normalized_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import AsyncMock

    failure = subprocess.TimeoutExpired(["yt-dlp"], 30)
    monkeypatch.setattr("web_router.providers.youtube_captions.shutil.which", lambda _: "yt-dlp")
    monkeypatch.setattr("web_router.providers.youtube_captions.arun_captions", AsyncMock(side_effect=failure))
    async with AsyncWebRouter() as router:
        with pytest.raises(ProviderError) as caught:
            await router.extract(VIDEO, provider="youtube-captions")
    assert caught.value.kind == "timeout"
    assert caught.value.__cause__ is failure


def test_default_benchmarks_exclude_youtube_but_explicit_benchmarks_work(
    downloader: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "youtube-captions" in configured_extract_providers()
    monkeypatch.setattr("web_router.client_benchmark.configured_extract_providers", lambda: ["youtube-captions"])
    with WebRouter(provider_config={"youtube-captions": {}}) as router:
        with pytest.raises(ValueError, match="at least one provider"):
            router.benchmark_extract("https://example.com")
        report = router.benchmark_extract(VIDEO, providers=["youtube-captions"])
    assert [run.provider for run in report.runs] == ["youtube-captions"]
    assert report.runs[0].ok
    assert report.runs[0].response.documents[0].content == "hello world\nhello world\nnext line"


@pytest.mark.parametrize("output", ["not-json", "null"])
def test_unreadable_title_is_reported_without_losing_captions(
    downloader: None, output: str, caplog: pytest.LogCaptureFixture
) -> None:
    command = Path(os.environ["PATH"]) / "yt-dlp"
    command.write_text(command.read_text().replace('print(json.dumps("Example video"))', f"print({output!r})"))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with WebRouter() as router:
            response = router.extract(VIDEO, provider="youtube-captions")
    assert "title metadata" in caplog.text
    assert response.documents[0].title == ""
    assert response.documents[0].content == "hello world\nhello world\nnext line"


def test_exit_without_stderr_reports_the_exit_code(downloader: None) -> None:
    command = Path(os.environ["PATH"]) / "yt-dlp"
    command.write_text(command.read_text().replace("args = sys.argv[1:]", "sys.exit(7)\nargs = sys.argv[1:]"))
    with WebRouter() as router, pytest.raises(ProviderError, match="exit code 7"):
        router.extract(VIDEO, provider="youtube-captions")
