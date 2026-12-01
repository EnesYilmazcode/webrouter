# /// script
# requires-python = ">=3.11"
# dependencies = ["ag2==1.3.2", "webrouter==0.17.0"]
# ///
"""Use AG2 tools to find and read official Python release notes."""

import asyncio
import json
from collections.abc import Iterable
from typing import Literal
from urllib.parse import urlsplit

from ag2 import Agent, tool
from ag2.events import (
    BaseEvent,
    DataInput,
    ModelResponse,
    ToolCallEvent,
    ToolCallsEvent,
    ToolErrorEvent,
    ToolResultEvent,
)
from ag2.testing import TestConfig
from ag2.tools.tool import Tool

from web_router import AsyncWebRouter

PythonVersion = Literal["3.12", "3.13", "3.14"]
DEMO_TOOLS = {"search_release_notes", "read_release_notes"}


def is_official_release_note(url: str, version: PythonVersion) -> bool:
    """Accept the main, versioned and archived Python docs paths."""
    try:
        source = urlsplit(url)
        if (
            source.scheme != "https"
            or source.hostname != "docs.python.org"
            or source.port not in (None, 443)
            or source.username is not None
        ):
            return False
    except ValueError:
        return False

    parts = source.path.split("/")
    directory = ["whatsnew", f"{version}.html"]
    if parts[-2:] != directory:
        return False
    prefix = parts[:-2]
    if prefix in (["", "3"], ["", version]):
        return True
    if len(prefix) == 3 and prefix[:2] == ["", "release"]:
        release = prefix[-1].split(".")
        return release[:2] == version.split(".") and len(release) == 3 and release[-1].isdigit()
    return False


def release_note_excerpt(content: str, version: PythonVersion) -> str:
    """Start at the release introduction when it is present."""
    start = content.find(f"Python {version} is ")
    return content[max(start, 0) :][:3000]


def release_note_tools(router: AsyncWebRouter) -> list[Tool]:
    @tool
    async def search_release_notes(version: PythonVersion) -> dict[str, object]:
        """Find official release notes for a Python version."""
        response = await router.search(f"What's new in Python {version} site:docs.python.org", max_results=5)
        results = [
            {"title": result.title, "url": result.url}
            for result in response.results
            if is_official_release_note(result.url, version)
        ]
        if not results:
            raise ValueError(f"Search returned no official release notes for Python {version}.")
        return {
            "provider": response.provider,
            "cost_source": response.cost_source,
            "cost_usd": response.cost_usd,
            "results": results,
        }

    @tool
    async def read_release_notes(version: PythonVersion) -> dict[str, object]:
        """Read the official What's New page for a Python version as Markdown."""
        url = f"https://docs.python.org/3/whatsnew/{version}.html"
        response = await router.extract(url, format="markdown")
        if not response.documents or not response.documents[0].content.strip():
            raise ValueError(f"No release-note text was returned for Python {version}.")
        document = response.documents[0]
        if not is_official_release_note(document.url, version):
            raise ValueError(f"Extraction returned a different page for Python {version}.")
        return {
            "provider": response.provider,
            "cost_source": response.cost_source,
            "cost_usd": response.cost_usd,
            "url": document.url,
            "title": document.title,
            "markdown_excerpt": release_note_excerpt(document.content, version),
        }

    return [search_release_notes, read_release_notes]


def call_tool(name: str, version: PythonVersion) -> ModelResponse:
    """Script an AG2 model turn without a model provider."""
    call = ToolCallEvent(name, arguments=json.dumps({"version": version}))
    return ModelResponse(tool_calls=ToolCallsEvent([call]))


def demo_results(events: Iterable[BaseEvent]) -> dict[str, object]:
    """Require one successful data payload from each demo tool."""
    results: dict[str, object] = {}
    for event in events:
        if not isinstance(event, ToolResultEvent) or event.name is None or event.name not in DEMO_TOOLS:
            continue
        name = event.name
        if isinstance(event, ToolErrorEvent):
            raise RuntimeError(f"AG2 reported an error for {name}.")
        data = [part.data for part in event.result.parts if isinstance(part, DataInput) and isinstance(part.data, dict)]
        if len(data) != 1 or name in results:
            raise RuntimeError(f"Expected one data payload from {name}.")
        results[name] = data[0]
    missing = DEMO_TOOLS - results.keys()
    if missing:
        raise RuntimeError(f"AG2 did not return results for {', '.join(sorted(missing))}.")
    return results


async def main() -> None:
    version: PythonVersion = "3.13"
    config = TestConfig(
        call_tool("search_release_notes", version),
        call_tool("read_release_notes", version),
        "Release notes retrieved.",
    )
    async with AsyncWebRouter(use_environment=False) as router:
        agent = Agent("Documentation assistant", config=config, tools=release_note_tools(router))
        reply = await agent.ask(f"Find and read the official Python {version} release notes.")

    for name, result in demo_results(await reply.history.get_events()).items():
        print(name, json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
