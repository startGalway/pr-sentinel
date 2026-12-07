"""Fetch public GitHub PR diffs."""

from __future__ import annotations

import re

import httpx

_PR_URL_RE = re.compile(r"^https?://github\.com/([^/]+)/([^/]+)/pull/(\d+)(?:[/?#].*)?$")


def normalize_pr_diff_url(pr_url: str) -> str:
    """Convert a GitHub PR web URL into its raw .diff URL."""
    match = _PR_URL_RE.match(pr_url.strip())
    if not match:
        raise ValueError(
            "Invalid GitHub PR URL. Expected format: https://github.com/<owner>/<repo>/pull/<number>"
        )
    owner, repo, number = match.groups()
    return f"https://github.com/{owner}/{repo}/pull/{number}.diff"


def fetch_github_pr_diff(pr_url: str, timeout: float = 15.0) -> str:
    """Download unified diff text for a public GitHub Pull Request."""
    diff_url = normalize_pr_diff_url(pr_url)
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        resp = client.get(diff_url, headers={"Accept": "text/plain"})
        resp.raise_for_status()
        return resp.text
