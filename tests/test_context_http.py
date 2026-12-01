"""Context regressions through real loopback HTTP and public routers; no live key needed."""

from __future__ import annotations

import json
import threading
import time
import traceback
from collections.abc import Iterator
from contextlib import suppress
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import httpx
import pytest

from web_router import AsyncWebRouter, WebRouter, cli
from web_router.constants_cli import EXIT_FAILED
from web_router.exceptions import DeadlineExceededError, ProviderError
from web_router.providers._deadline import Deadline

KEY = "synthetic-context-quote'\\key"
DESCRIPTION = "Search description"


def _hit(code: Any = "SUCCESS", passages: list[str] | None = None) -> dict[str, Any]:
    return {
        "url": "https://example.com/source",
        "title": "Source",
        "description": DESCRIPTION,
        "highlights": {"code": code, "highlights": passages or []},
    }


@pytest.fixture(scope="module")
def context_http() -> Iterator[str]:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            query = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["query"]
            assert self.path == "/v1/web/search"
            assert self.headers["Authorization"] == f"Bearer {KEY}"
            status = int(query.removeprefix("status-")) if query.startswith("status-") else 200
            if query == "slow":
                time.sleep(1)
            body = {"results": [_hit(passages=["Relevant passage"])]}
            if query == "unknown-code":
                body["results"].append(_hit("RATE_LIMITED_UPSTREAM"))
            elif query == "failed-passages":
                body["results"] = [_hit("TIMEOUT", ["stale passage"])]
            elif query == "malformed-code":
                body["results"] = [_hit({"private": KEY})]
            if status >= 400:
                body = {"error": f"Rejected {KEY!r}"}
            encoded = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("Retry-After", "2")
            self.end_headers()
            with suppress(BrokenPipeError, ConnectionResetError):
                self.wfile.write(encoded)

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _config(url: str, timeout: float = 2) -> dict[str, Any]:
    return {"context": {"api_key": KEY, "base_url": url, "timeout": timeout, "trust_env": False}}


def _assert_safe(error: BaseException) -> None:
    text = "".join(traceback.format_exception(error))
    assert KEY not in text and repr(KEY)[1:-1] not in text
    assert error.__cause__ is None and error.__context__ is None


def test_unknown_highlights_code_keeps_both_results(context_http: str) -> None:
    with WebRouter(provider="context", provider_config=_config(context_http)) as router:
        response = router.search("unknown-code")
    assert len(response.results) == 2
    assert response.results[0].content == "Relevant passage"
    assert response.results[1].content == DESCRIPTION
    assert response.results[1].extra["highlights"]["code"] == "RATE_LIMITED_UPSTREAM"


def test_non_string_highlights_code_remains_a_safe_failure(context_http: str) -> None:
    with (
        WebRouter(provider="context", provider_config=_config(context_http)) as router,
        pytest.raises(ProviderError) as caught,
    ):
        router.search("malformed-code")
    _assert_safe(caught.value)
    assert caught.value.original is None


@pytest.mark.parametrize("status", [400, 401, 402])
def test_http_error_keeps_status_without_vendor_credentials(context_http: str, status: int) -> None:
    with (
        WebRouter(provider="context", provider_config=_config(context_http)) as router,
        pytest.raises(ProviderError) as caught,
    ):
        router.search(f"status-{status}")
    _assert_safe(caught.value)
    assert caught.value.status_code == status
    assert f"HTTP {status}" in str(caught.value)
    assert caught.value.retry_after == 2
    assert caught.value.original is None


def test_cli_error_identifies_auth_failure_without_vendor_payload(
    context_http: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "WebRouter", partial(WebRouter, provider_config=_config(context_http)))
    status = cli.run(["search", "status-401", "-p", "context"])
    output = capsys.readouterr()
    assert status == EXIT_FAILED and output.out == ""
    assert "HTTP 401" in json.loads(output.err)["error"]["message"]
    assert KEY not in output.err and repr(KEY)[1:-1] not in output.err


def test_failed_highlights_ignore_nonempty_passages(context_http: str) -> None:
    with WebRouter(provider="context", provider_config=_config(context_http)) as router:
        response = router.search("failed-passages")
    assert response.results[0].content == DESCRIPTION
    assert response.results[0].extra["highlights"]["highlights"] == ["stale passage"]


def test_sync_http_408_near_deadline_retains_provider_status(
    context_http: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    received_408 = False
    original_left = Deadline.left

    def expire_after_response(response: httpx.Response) -> None:
        nonlocal received_408
        response.read()
        received_408 = response.status_code == 408

    def left(deadline: Deadline) -> float:
        return 0 if received_408 else original_left(deadline)

    config = _config(context_http)
    config["context"]["event_hooks"] = {"response": [expire_after_response]}
    monkeypatch.setattr(Deadline, "left", left)
    with WebRouter(provider="context", provider_config=config) as router, pytest.raises(ProviderError) as caught:
        router.search("status-408", timeout=2)
    assert received_408
    _assert_safe(caught.value)
    assert caught.value.status_code == 408 and caught.value.retry_after == 2


async def test_async_http_status_uses_safe_error_path(context_http: str) -> None:
    async with AsyncWebRouter(provider="context", provider_config=_config(context_http)) as router:
        with pytest.raises(ProviderError) as caught:
            await router.search("status-402")
    _assert_safe(caught.value)
    assert caught.value.status_code == 402


def test_sync_read_timeout_is_the_call_deadline(context_http: str) -> None:
    with WebRouter(provider="context", provider_config=_config(context_http, timeout=0.27)) as router:
        router.search("warmup")
        with pytest.raises(DeadlineExceededError) as caught:
            router.search("slow", timeout=0.3)
    assert caught.value.provider == "context" and caught.value.seconds == 0.3
    text = "".join(traceback.format_exception(caught.value))
    assert KEY not in text and repr(KEY)[1:-1] not in text


async def test_async_read_timeout_is_the_call_deadline(context_http: str) -> None:
    async with AsyncWebRouter(provider="context", provider_config=_config(context_http, timeout=0.27)) as router:
        await router.search("warmup")
        with pytest.raises(DeadlineExceededError) as caught:
            await router.search("slow", timeout=0.3)
    assert caught.value.provider == "context" and caught.value.seconds == 0.3
    text = "".join(traceback.format_exception(caught.value))
    assert KEY not in text and repr(KEY)[1:-1] not in text
