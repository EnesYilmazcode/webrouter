"""Run the caption gate against commits instead of matching its source strings."""

from __future__ import annotations

import os
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml"
pytestmark = pytest.mark.skipif(not shutil.which("git") or not shutil.which("bash"), reason="Needs git and bash")


def _git(directory: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
        cwd=directory,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


@pytest.fixture
def history(tmp_path: Path) -> tuple[Path, str]:
    _git(tmp_path, "init", "-q")
    workflow = tmp_path / ".github/workflows/ci.yml"
    workflow.parent.mkdir(parents=True)
    workflow.write_text(WORKFLOW.read_text())
    constants = tmp_path / "src/web_router/constants.py"
    constants.parent.mkdir(parents=True)
    constants.write_text("MS_PER_SECOND = 1000\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "Base")
    return tmp_path, _git(tmp_path, "rev-parse", "HEAD")


def _gate(directory: Path, base: str, event: str = "pull_request") -> bool:
    step = WORKFLOW.read_text().split("      - id: changed\n", 1)[1].split("\n  windows-captions:", 1)[0]
    script = textwrap.dedent(step.split("        run: |\n", 1)[1])
    output = directory / "output"
    subprocess.run(
        ["bash", "-e", "-c", script],
        cwd=directory,
        env={**os.environ, "BASE": base, "EVENT": event, "GITHUB_OUTPUT": str(output)},
        check=True,
        capture_output=True,
        text=True,
    )
    return output.read_text().strip() == "run=true"


@pytest.mark.parametrize(
    ("path", "old", "new", "expected"),
    [
        ("src/web_router/constants.py", "1000", "999", True),
        ("src/web_router/types.py", "", 'YOUTUBE_CAPTIONS = "youtube-captions"\n', True),
        (".github/workflows/ci.yml", 'UV_FROZEN: "1"', 'UV_FROZEN: "0"', True),
        (".github/workflows/ci.yml", "timeout-minutes: 10", "timeout-minutes: 11", True),
        (".github/workflows/ci.yml", "      - name: Ruff lint", "      - name: Lint Python", False),
        ("requirements.txt", "", "httpx==1.0\n", False),
        ("requirements.txt", "", "pywin32==312\n", True),
        ("src/web_router/providers/youtube_windows.py", "", "# Caption cleanup changed\n", True),
        ("src/web_router/registry.py", "", "# Base import changed\n", True),
    ],
    ids=[
        "shared-constant",
        "shared-types",
        "shared-env",
        "caption-job",
        "unrelated-job",
        "dependency",
        "pywin32",
        "caption",
        "registry",
    ],
)
def test_only_caption_inputs_and_inherited_settings_start_windows(
    history: tuple[Path, str], path: str, old: str, new: str, expected: bool
) -> None:
    directory, base = history
    target = directory / path
    target.parent.mkdir(parents=True, exist_ok=True)
    original = target.read_text() if target.exists() else ""
    assert old in original
    target.write_text(original.replace(old, new, 1))
    _git(directory, "add", ".")
    _git(directory, "commit", "-qm", "Change")
    assert _gate(directory, base) is expected


@pytest.mark.parametrize(("base", "event"), [("missing", "pull_request"), ("HEAD", "workflow_dispatch")])
def test_manual_runs_and_unavailable_bases_keep_windows_coverage(
    history: tuple[Path, str], base: str, event: str
) -> None:
    directory, _ = history
    assert _gate(directory, base, event)
