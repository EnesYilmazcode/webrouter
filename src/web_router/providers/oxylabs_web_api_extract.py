"""Oxylabs extract over its Web API's scrape endpoint, on a Web API key alone.

Served through :class:`~web_router.providers.oxylabs.OxylabsExtractProvider`,
which picks this API when no Web Scraper API username and password are set.
"""

from __future__ import annotations

from typing import Any, ClassVar

from web_router.constants import (
    OXYLABS_EXTRACT_DEFAULT_FORMAT,
    OXYLABS_EXTRACT_FORMATS,
    PROVIDER_OXYLABS,
)
from web_router.constants_live_data_vendors import (
    ENV_OXYLABS_WEB_API_KEY,
    OXYLABS_API_KEY_PREFIX,
    OXYLABS_SCRAPE_PREFIX,
    OXYLABS_WEB_API_BASE_URL,
    OXYLABS_WEB_API_OUTPUT_PARAM,
)
from web_router.constants_mode_parts_extract import OXYLABS_WEB_API_EXTRACT_TIERS
from web_router.providers._http import HttpExtractProvider
from web_router.providers._utils import build_payload
from web_router.types import (
    EXTRACT_FORMAT_ONLY,
    ExtractedDocument,
    ExtractFormat,
    ExtractRequest,
    ExtractResponse,
)


class OxylabsWebApiExtractProvider(HttpExtractProvider):
    """Fetches page contents through the Oxylabs Web API's scrape endpoint, on a Web API key."""

    name: ClassVar[str] = PROVIDER_OXYLABS
    tiers = OXYLABS_WEB_API_EXTRACT_TIERS
    supported_parameters: ClassVar[frozenset[str]] = EXTRACT_FORMAT_ONLY
    supported_formats: ClassVar[frozenset[ExtractFormat]] = frozenset(OXYLABS_EXTRACT_FORMATS)
    default_format: ClassVar[ExtractFormat] = OXYLABS_EXTRACT_DEFAULT_FORMAT

    base_url: ClassVar[str] = OXYLABS_WEB_API_BASE_URL
    extract_path: ClassVar[str] = OXYLABS_SCRAPE_PREFIX
    env_api_key: ClassVar[str] = ENV_OXYLABS_WEB_API_KEY
    api_key_prefix: ClassVar[str] = OXYLABS_API_KEY_PREFIX

    def _build_payload(self, request: ExtractRequest, urls: list[str]) -> dict[str, Any]:
        return build_payload(
            request, None, self, url=urls[0], **{OXYLABS_WEB_API_OUTPUT_PARAM: [self.format_of(request)]}
        )

    def _to_response(self, request: ExtractRequest, urls: list[str], payload: dict[str, Any]) -> ExtractResponse:
        body_format = self.format_of(request)
        documents = []
        for result in payload.get("results") or []:
            metadata = result.get("metadata") or {}
            status = ((metadata.get("statuses") or {}).get("http_request") or {}).get("code")
            documents.append(
                ExtractedDocument(
                    url=metadata.get("url") or urls[0],
                    content=result.get(body_format) or "",
                    format=body_format,
                    status_code=status,
                )
            )
        return ExtractResponse(provider=self.name, documents=documents, raw=[payload])
