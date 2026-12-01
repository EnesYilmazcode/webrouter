# Verify release notes in Goose

This [Goose recipe](https://goose-docs.ai/docs/guides/recipes/recipe-reference/) uses WebRouter
to find an official release-notes page, read it and cite a fact from the source. The recipe starts
its own local WebRouter MCP server with search and extract enabled.

## Run the recipe

The example was tested with [Goose CLI v1.60.2](https://github.com/aaif-goose/goose/releases/tag/v1.60.2)
and WebRouter 0.17.0 on macOS arm64. Install [uv](https://docs.astral.sh/uv/) and
[configure a model in Goose](https://goose-docs.ai/docs/getting-started/providers/).
Goose uses that model for the run. The model may incur charges under your configured provider.

From the WebRouter checkout root, install the pinned MCP server and run Goose from the example directory
so it can find the launcher.

```sh
cd examples/goose
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python 'webrouter[mcp]==0.17.0'
. .venv/bin/activate
goose recipe validate ./webrouter-release-notes.yaml
goose run --recipe ./webrouter-release-notes.yaml --params 'topic=Python 3.13'
```

Change `topic` to the project and release you want to check. The recipe asks Goose to return a source
URL and a fact verified against the extracted page, or say when it couldn't verify a match.
The launcher starts WebRouter in a temporary
home and working directory with a minimal environment, so provider keys in your shell, home or project
dotenv files stay outside the WebRouter process. Search and extract use WebRouter's keyless routing.
