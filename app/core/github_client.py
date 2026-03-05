"""
GitHub API Client — Wrapper around PyGithub for authenticated GitHub operations.
Provides methods to interact with repositories, pull requests, and commits.
"""

import logging
from github import Github, GithubException
from app.config import GITHUB_TOKEN

logger = logging.getLogger(__name__)


class GitHubClient:
    """Singleton-style GitHub API client."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        if not GITHUB_TOKEN:
            raise ValueError("GITHUB_TOKEN is required for GitHub API operations.")
        self._github = Github(GITHUB_TOKEN)
        self._initialized = True
        logger.info("GitHubClient initialized successfully.")

    def get_repo(self, full_name: str):
        """
        Get a repository object by full name (e.g., 'org/repo').
        """
        try:
            return self._github.get_repo(full_name)
        except GithubException as e:
            logger.error(f"Failed to get repo '{full_name}': {e}")
            raise

    def get_pull_request(self, full_name: str, pr_number: int):
        """
        Get a specific pull request from a repository.
        """
        repo = self.get_repo(full_name)
        try:
            return repo.get_pull(pr_number)
        except GithubException as e:
            logger.error(f"Failed to get PR #{pr_number} from '{full_name}': {e}")
            raise

    def get_pr_files(self, full_name: str, pr_number: int):
        """
        Get list of files changed in a PR.
        Returns list of file objects with filename, status, patch, etc.
        """
        pr = self.get_pull_request(full_name, pr_number)
        return list(pr.get_files())

    def get_pr_diff_files(self, full_name: str, pr_number: int) -> list:
        """
        Get a simplified list of changed file paths from a PR.
        """
        files = self.get_pr_files(full_name, pr_number)
        return [f.filename for f in files]

    def get_pr_files_with_patches(self, full_name: str, pr_number: int) -> list:
        """
        Get changed files from a PR with full metadata including patches.
        Returns list of dicts: {filename, patch, status, additions, deletions, raw_url}
        """
        files = self.get_pr_files(full_name, pr_number)
        result = []
        for f in files:
            result.append({
                "filename": f.filename,
                "patch": getattr(f, "patch", None) or "",
                "status": f.status,
                "additions": f.additions,
                "deletions": f.deletions,
                "changes": f.changes,
                "raw_url": getattr(f, "raw_url", None),
            })
        return result

    def get_commit(self, full_name: str, sha: str):
        """
        Get a specific commit by SHA.
        """
        repo = self.get_repo(full_name)
        try:
            return repo.get_commit(sha)
        except GithubException as e:
            logger.error(f"Failed to get commit '{sha}' from '{full_name}': {e}")
            raise
