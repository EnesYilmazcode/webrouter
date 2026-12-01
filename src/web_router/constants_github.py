"""GitHub URL reading's catalog endpoints, URL grammar and messages."""

from __future__ import annotations

GITHUB_PROVIDER = "github"
GITHUB_HOST = "github.com"
GITHUB_OWNER = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})"
GITHUB_REPO = r"(?!\.{1,2}(?:/|$))[A-Za-z0-9_.-]{1,100}"
GITHUB_PATH = (
    rf"/(?P<owner>{GITHUB_OWNER})/(?P<repo>{GITHUB_REPO})(?:/(?P<kind>issues|pull)/(?P<number>[1-9][0-9]{{0,9}}))?/?"
)
GITHUB_REPO_ENDPOINT = "github.repos.get"
GITHUB_README_ENDPOINT = "github.repos.readme"
GITHUB_ISSUE_ENDPOINT = "github.issues.get"
GITHUB_PULL_ENDPOINT = "github.pulls.get"
GITHUB_COMMENTS_ENDPOINT = "github.issues.comments"
GITHUB_COMMENT_PAGE_SIZE = 100

MSG_GITHUB_URL = "expected an HTTPS github.com repository, issue or pull request URL"
MSG_GITHUB_RESOURCE = "expected a GitHub resource object"
MSG_GITHUB_COMMENTS = "expected a GitHub comment list"
MSG_GITHUB_README = "expected GitHub's base64-encoded README"
MSG_GITHUB_README_BASE64 = "GitHub returned invalid README base64"
