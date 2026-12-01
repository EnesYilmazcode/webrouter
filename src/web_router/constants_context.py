"""Context Search's fixed endpoint, count bound and safe failure message."""

from __future__ import annotations

CONTEXT_BASE_URL = "https://api.context.dev"
CONTEXT_SEARCH_PATH = "/v1/web/search"
CONTEXT_API_KEY_PREFIX = "Bearer "
CONTEXT_MAX_RESULTS = 100
CONTEXT_HIGHLIGHTS_SUCCESS = "SUCCESS"
CONTEXT_HIGHLIGHTS_NOT_REQUESTED = "NOT_REQUESTED"
MSG_CONTEXT_FAILED = "Context.dev search could not complete the request."
MSG_CONTEXT_HTTP_FAILED = MSG_CONTEXT_FAILED + " (HTTP {status})"
