"""
GitHub Client for PR Review Bot.
Thin wrapper — delegates to the main Code Reviewer's GitHubClient
for all API operations. Kept for backward compatibility with existing tests.
"""

import os
import sys

# --- Path setup ---
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from app.core.github_client import GitHubClient as _CoreGitHubClient


class GithubClient:
    """
    Backward-compatible wrapper around the core GitHubClient.
    Provides the same interface the old PR Review Bot code expected.
    """

    def __init__(self):
        self._client = _CoreGitHubClient()

    def get_pr(self, repo_name: str, pr_number: int):
        return self._client.get_pull_request(repo_name, pr_number)

    def get_python_files(self, repo_name: str, pr_number: int):
        """Get Python files changed in a PR with patch info."""
        all_files = self._client.get_pr_files_with_patches(repo_name, pr_number)
        return [
            f for f in all_files
            if f["filename"].endswith(".py")
            and f.get("status") in ("added", "modified", "renamed", "copied")
        ]

    async def post_review(self, repo_name: str, pr_number: int, commit_id: str, comments: list):
        """
        Post a consolidated review to the PR.
        Delegates to the core GitHubCommenter for proper formatting.
        """
        import httpx
        from app.config import GITHUB_TOKEN

        url = f"https://api.github.com/repos/{repo_name}/pulls/{pr_number}/reviews"
        headers = {
            "Authorization": f"Bearer {GITHUB_TOKEN}",
            "Accept": "application/vnd.github.v3+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        payload = {
            "commit_id": commit_id,
            "event": "COMMENT",
            "comments": comments,
        }

        if not comments:
            return {"status": "skipped", "reason": "No comments to post"}

        async with httpx.AsyncClient() as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            return response.json()
