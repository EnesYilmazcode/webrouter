"""examples/live_data.py: which vendor it picks, and that only Nimble runs a source, no network."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from types import ModuleType
from typing import Any

import pytest

from tests.examples.helpers import load_example
from tests.live_data_env_helpers import clear_live_data_credentials
from web_router import WebRouter
from web_router.types_live_data import LiveDataSourcePage


@pytest.fixture
def example() -> Iterator[ModuleType]:
    try:
        yield load_example("live_data")
    finally:
        sys.modules.pop("live_data", None)


@pytest.mark.parametrize(
    ("configured", "picked"),
    [(["apify", "nimble"], "nimble"), (["apify", "oxylabs"], "apify"), ([], None)],
)
def test_nimble_is_picked_first_then_any_other_vendor(
    example: ModuleType, configured: list[str], picked: str | None
) -> None:
    assert example.vendor(configured) == picked


def test_no_live_data_key_says_what_to_set(example: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    clear_live_data_credentials(monkeypatch)
    with pytest.raises(SystemExit, match="NIMBLE_API_KEY"):
        example.main()


def test_another_vendor_lists_and_describes_on_itself_but_runs_nothing(
    example: ModuleType,
    fake_live_data_provider: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Off Nimble the first source can be any third-party scraper billed per result, so the example stops short of it.
    monkeypatch.setattr(WebRouter, "live_data", lambda *args, **kwargs: pytest.fail("ran a source off Nimble"))
    example.main("fake")
    out = capsys.readouterr().out
    assert "fake holds 2 sources" in out
    assert "books_pdp: what books_pdp extracts" in out
    assert "runs a source on nimble only" in out


def test_another_vendor_describes_its_first_source_even_unpublished(
    example: ModuleType,
    fake_live_data_provider: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Only Nimble marks which sources are published: merchant lists its stores with `published` left False.
    listed = fake_live_data_provider._list

    def unpublished(self: Any, **kwargs: Any) -> LiveDataSourcePage:
        page = listed(self, **kwargs)
        return page.model_copy(update={"sources": [s.model_copy(update={"published": False}) for s in page.sources]})

    monkeypatch.setattr(fake_live_data_provider, "_list", unpublished)
    monkeypatch.setattr(WebRouter, "live_data", lambda *args, **kwargs: pytest.fail("ran a source off Nimble"))
    example.main("fake")
    assert "books_pdp: what books_pdp extracts" in capsys.readouterr().out


def test_the_run_vendor_skips_an_unpublished_source(
    example: ModuleType, fake_live_data_provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    # On the vendor it runs on, an unpublished source cannot be run, so the pick passes over it.
    listed = fake_live_data_provider._list

    def first_unpublished(self: Any, **kwargs: Any) -> LiveDataSourcePage:
        page = listed(self, **kwargs)
        first, *rest = page.sources
        return page.model_copy(update={"sources": [first.model_copy(update={"published": False}), *rest]})

    monkeypatch.setattr(fake_live_data_provider, "_list", first_unpublished)
    monkeypatch.setattr(example, "RUNS_ON", "fake")
    with WebRouter() as router:
        assert example.catalogue(router, "fake") == "jobs_listing"
