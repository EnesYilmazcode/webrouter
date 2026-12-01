"""Read a GitHub URL with its README or conversation, using the shipped Data API endpoints."""

from __future__ import annotations

import base64
import binascii
import re
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field

from web_router.constants_github import (
    GITHUB_COMMENT_PAGE_SIZE,
    GITHUB_COMMENTS_ENDPOINT,
    GITHUB_HOST,
    GITHUB_ISSUE_ENDPOINT,
    GITHUB_PATH,
    GITHUB_PROVIDER,
    GITHUB_PULL_ENDPOINT,
    GITHUB_README_ENDPOINT,
    GITHUB_REPO_ENDPOINT,
    MSG_GITHUB_COMMENTS,
    MSG_GITHUB_README,
    MSG_GITHUB_README_BASE64,
    MSG_GITHUB_RESOURCE,
    MSG_GITHUB_URL,
)
from web_router.exceptions import ProviderError
from web_router.exceptions_typed import InvalidParameterError
from web_router.vendors.types import VendorResponse

GitHubKind = Literal["repository", "issue", "pull_request"]

_PATH = re.compile(GITHUB_PATH)


class GitHubReadResponse(BaseModel):
    """The resource and its default-branch README or first page of conversation comments."""

    model_config = ConfigDict(extra="forbid")

    url: str
    kind: GitHubKind
    resource: dict[str, Any]
    readme: str | None = None
    comments: list[dict[str, Any]] = Field(default_factory=list)
    comments_truncated: bool = False


@dataclass(frozen=True)
class GitHubTarget:
    """Validated GitHub resource and parameters for its two catalog calls."""

    url: str
    kind: GitHubKind
    owner: str
    repo: str
    number: int | None

    @property
    def resource_call(self) -> tuple[str, dict[str, Any]]:
        if self.kind == "repository":
            return GITHUB_REPO_ENDPOINT, {"owner": self.owner, "repo": self.repo}
        if self.kind == "issue":
            return GITHUB_ISSUE_ENDPOINT, {"owner": self.owner, "repo": self.repo, "issue_number": self.number}
        return GITHUB_PULL_ENDPOINT, {"owner": self.owner, "repo": self.repo, "pull_number": self.number}

    @property
    def context_call(self) -> tuple[str, dict[str, Any]]:
        params: dict[str, Any] = {"owner": self.owner, "repo": self.repo}
        if self.kind == "repository":
            return GITHUB_README_ENDPOINT, params
        return GITHUB_COMMENTS_ENDPOINT, {**params, "issue_number": self.number, "per_page": GITHUB_COMMENT_PAGE_SIZE}


def github_target(url: str) -> GitHubTarget:
    """Validate the URL and build endpoint arguments without passing user-controlled paths to GitHub."""
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise InvalidParameterError("url", MSG_GITHUB_URL) from exc
    match = _PATH.fullmatch(parsed.path)
    if parsed.scheme != "https" or parsed.netloc.lower() != GITHUB_HOST or match is None:
        raise InvalidParameterError("url", MSG_GITHUB_URL)
    owner, repo, section, number = match.groups()
    if section is None:
        return GitHubTarget(url, "repository", owner, repo, None)
    return GitHubTarget(url, "issue" if section == "issues" else "pull_request", owner, repo, int(number))


def optional_context(target: GitHubTarget, error: ProviderError) -> None:
    """An empty repository can legitimately have no default-branch README."""
    if target.kind != "repository" or error.status_code != httpx.codes.NOT_FOUND:
        raise error


def github_read_response(
    target: GitHubTarget, resource: VendorResponse, context: VendorResponse | None
) -> GitHubReadResponse:
    """Keep GitHub's resource and comment fields, and decode the README text."""
    if not isinstance(resource.data, dict):
        raise ProviderError(GITHUB_PROVIDER, MSG_GITHUB_RESOURCE)
    result = GitHubReadResponse(url=target.url, kind=target.kind, resource=resource.data)
    if context is None:
        return result
    if target.kind == "repository":
        result.readme = _readme(context)
        return result
    comments = context.data
    if not isinstance(comments, list) or not all(isinstance(comment, dict) for comment in comments):
        raise ProviderError(GITHUB_PROVIDER, MSG_GITHUB_COMMENTS)
    result.comments = comments
    pagination = httpx.Response(200, headers=context.headers).links
    result.comments_truncated = "next" in pagination
    return result


def _readme(response: VendorResponse) -> str:
    data = response.data
    if not isinstance(data, dict) or data.get("encoding") != "base64" or not isinstance(data.get("content"), str):
        raise ProviderError(GITHUB_PROVIDER, MSG_GITHUB_README)
    try:
        return base64.b64decode("".join(data["content"].split()), validate=True).decode("utf-8", errors="replace")
    except (binascii.Error, ValueError) as exc:
        raise ProviderError(GITHUB_PROVIDER, MSG_GITHUB_README_BASE64, original=exc) from exc
