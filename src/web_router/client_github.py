"""GitHub URL reading on both routers, using their Data API calls."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from web_router.exceptions import ProviderError
from web_router.github_read import GitHubReadResponse, github_read_response, github_target, optional_context

if TYPE_CHECKING:
    from web_router.client_vendors import AsyncVendors, SyncVendors


class SyncGitHubMethods:
    """The sync router's GitHub reading helper."""

    def github_read(self, url: str) -> GitHubReadResponse:
        """Read a GitHub repo with its README, or an issue or PR with its first 100 conversation comments."""
        target = github_target(url)
        resource = cast("SyncVendors", self).call_data_api(*target.resource_call)
        context = None
        try:
            context = cast("SyncVendors", self).call_data_api(*target.context_call)
        except ProviderError as exc:
            optional_context(target, exc)
        return github_read_response(target, resource, context)


class AsyncGitHubMethods:
    """The async router's GitHub reading helper."""

    async def github_read(self, url: str) -> GitHubReadResponse:
        """Read a GitHub repo with its README, or an issue or PR with its first 100 conversation comments."""
        target = github_target(url)
        resource = await cast("AsyncVendors", self).call_data_api(*target.resource_call)
        context = None
        try:
            context = await cast("AsyncVendors", self).call_data_api(*target.context_call)
        except ProviderError as exc:
            optional_context(target, exc)
        return github_read_response(target, resource, context)
