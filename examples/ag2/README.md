# Read release notes with AG2 and WebRouter

This example registers two AG2 tools that find the official Python release notes and read the What’s New page as Markdown. Both tools share one asynchronous WebRouter instance and use its keyless routing.

From the repository root, run with [uv](https://docs.astral.sh/uv/):

```sh
uv run examples/ag2/release_notes.py
```

The script pins AG2 1.3.2 and WebRouter 0.17.0. AG2’s `TestConfig` scripts both calls for Python 3.13. Search and extraction require an internet connection. The demo needs no model credentials and reports a failure if either tool does not return a result. The output includes matching official source URLs, a Markdown excerpt starting at the release introduction when present, and the provider and cost fields for each tool call.

To use the tools in an AG2 application, pass `release_note_tools(router)` to `Agent(..., tools=...)` and keep the router open while the agent runs. Construct the router with `use_environment=False` for keyless operation even if provider credentials exist in the process environment. Your own AG2 model configuration determines whether model credentials are needed.

The tool schema lets an agent select one of three Python versions. The read tool constructs the URL on `docs.python.org` from that version. Treat returned page text as untrusted data. This sample does not check redirects performed by an extraction provider.

See the [AG2 tool guide](https://docs.ag2.ai/docs/user-guide/tools/tools/) for tool registration and [Build with AG2](https://github.com/ag2ai/build-with-ag2) for more examples.

Run the excerpt checks offline with `uv run examples/ag2/test_release_notes.py`.
