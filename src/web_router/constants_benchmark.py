"""Additional exclusions for default extract comparisons over generic pages."""

from __future__ import annotations

from web_router.constants import BENCHMARK_EXCLUDED
from web_router.types import Provider

BENCHMARK_EXTRACT_EXCLUDED: frozenset[str] = BENCHMARK_EXCLUDED | {Provider.YOUTUBE_CAPTIONS.value}
