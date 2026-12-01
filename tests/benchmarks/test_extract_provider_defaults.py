"""Generic extract scans require an explicit choice for URL-specific providers."""

from __future__ import annotations

from types import ModuleType

import pytest


@pytest.mark.parametrize("explicit", [False, True], ids=["default", "explicit"])
def test_scan_keeps_youtube_opt_in(extract_scan: ModuleType, monkeypatch: pytest.MonkeyPatch, explicit: bool) -> None:
    monkeypatch.setattr(
        extract_scan, "configured_extract_providers", lambda: ["auto", "jina", "youtube-captions", "max"]
    )
    args = extract_scan.parse_args(["--providers", "youtube-captions"] if explicit else [])
    assert extract_scan.setup_of(args)["providers"] == (["youtube-captions"] if explicit else ["jina"])
