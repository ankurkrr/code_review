"""
PR Review Orchestrator — Unified pipeline that integrates the Code Reviewer's
ReviewAgent into the PR review flow. Runs all governance checks on changed files
and posts results as PR comments with commit status for merge blocking.
"""

import os
import sys
import shutil
import asyncio
import subprocess
import datetime
import logging

# --- Path setup: allow importing from the parent Code Reviewer package ---
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from app.agents.review_agent import ReviewAgent
from app.core.github_client import GitHubClient
from app.core.github_commenter import GitHubCommenter
from app.config import (
    WORKSPACE_DIR, GITHUB_TOKEN,
    ENABLE_PR_COMMENTS, ENABLE_INLINE_COMMENTS, ENABLE_PR_BLOCKING,
    BLOCK_ON_CRITICAL, BLOCK_THRESHOLD_SCORE,
)

logger = logging.getLogger(__name__)

# Supported file extensions for review
SUPPORTED_EXTENSIONS = (".py", ".js", ".ts", ".tsx", ".jsx")


def _clone_or_pull(repo_full_name: str, clone_url: str, branch: str, dest_dir: str):
    """
    Clone or pull the repository locally so ReviewAgent can read files.
    Injects GITHUB_TOKEN for authenticated access to private repos.
    """
    auth_url = clone_url
    if GITHUB_TOKEN and "github.com" in clone_url:
        _, _, domain_path = clone_url.partition("github.com/")
        auth_url = f"https://{GITHUB_TOKEN}@github.com/{domain_path}"

    try:
        if os.path.exists(os.path.join(dest_dir, ".git")):
            logger.info(f"Pulling latest changes for {dest_dir}...")
            subprocess.run(["git", "checkout", branch], cwd=dest_dir, check=True, capture_output=True)
            subprocess.run(["git", "pull", "origin", branch], cwd=dest_dir, check=True, capture_output=True)
        else:
            logger.info(f"Cloning {repo_full_name} to {dest_dir}...")
            if os.path.exists(dest_dir):
                shutil.rmtree(dest_dir, ignore_errors=True)
            subprocess.run(
                ["git", "clone", "-b", branch, auth_url, dest_dir],
                check=True, capture_output=True,
            )
    except subprocess.CalledProcessError as e:
        stderr = e.stderr.decode() if getattr(e, "stderr", None) else str(e)
        raise RuntimeError(f"Failed to clone/pull repository: {stderr}")


def _post_results_to_pr(
    full_name: str,
    pr_number: int,
    commit_sha: str,
    results: dict,
):
    """
    Posts scan results to the GitHub PR:
      1. Summary comment (grouped by category)
      2. Inline comments on specific lines
      3. Commit status (pass / fail / error)
    """
    commenter = GitHubCommenter()
    issues = results.get("issues", [])
    severity_score = results.get("severity_score", 0)
    should_block = results.get("should_block", False)

    # 1. Post summary comment on PR
    commenter.post_review_summary(full_name, pr_number, results)

    # 2. Post inline comments on specific changed lines
    if ENABLE_INLINE_COMMENTS and issues and commit_sha:
        commenter.post_inline_comments(full_name, pr_number, commit_sha, issues)

    # 3. Set commit status (pass / fail)
    if commit_sha:
        if should_block:
            commenter.set_commit_status(
                full_name, commit_sha, "failure",
                f"Blocked: {len(issues)} issues, risk score {severity_score:.2f}",
            )
        else:
            commenter.set_commit_status(
                full_name, commit_sha, "success",
                f"Passed: {len(issues)} issues, risk score {severity_score:.2f}",
            )

    logger.info(f"GitHub PR results posted to {full_name} PR #{pr_number}")


def _save_review_locally(full_name: str, pr_number: int, results: dict):
    """Saves review output to local text file for audit trail."""
    try:
        reviews_dir = os.path.join(_project_root, "PR Review Bot")
        filepath = os.path.join(reviews_dir, "saved_reviews.txt")
        now = datetime.datetime.now().strftime("%B %d, %Y at %I:%M %p")

        with open(filepath, "a", encoding="utf-8") as f:
            f.write(f"\n{'='*70}\n")
            f.write(f"  PR Review: {full_name} #{pr_number}\n")
            f.write(f"  Date:      {now}\n")
            f.write(f"  Risk Index: {results.get('severity_score', 0):.2f}\n")
            f.write(f"  Issues:    {results.get('total_issues', 0)}\n")
            f.write(f"  Blocked:   {results.get('should_block', False)}\n")
            f.write(f"{'='*70}\n\n")

            issues = results.get("issues", [])
            if not issues:
                f.write("✅ No issues found. The PR looks good to go!\n\n")
            else:
                # Group by category
                by_category = {}
                for issue in issues:
                    cat = issue.get("category", "General")
                    by_category.setdefault(cat, []).append(issue)

                for cat, cat_issues in by_category.items():
                    f.write(f"📁 [{cat}]\n")
                    f.write(f"{'-'*70}\n")
                    for issue in cat_issues:
                        sev = issue.get("severity", "LOW")
                        fp = issue.get("file_path", "unknown")
                        ln = issue.get("line_number", "?")
                        msg = issue.get("message", "")
                        f.write(f"  [{sev}] {fp}:{ln} — {msg}\n")
                    f.write("\n")

            summary = results.get("summary")
            if summary:
                f.write(f"[SUMMARY]\n{summary}\n\n")

    except Exception as e:
        logger.error(f"Failed to save review locally: {e}")


async def process_pr_review(repo_full_name: str, pr_number: int):
    """
    Main orchestration function triggered by the webhook.

    Pipeline:
      1. Fetch PR metadata (commit SHA, changed files)
      2. Set 'pending' commit status
      3. Clone/pull the repository
      4. Run ReviewAgent pipeline on changed files
      5. Post results (summary + inline comments + commit status)
    """
    logger.info(f"Starting integrated review for {repo_full_name}#{pr_number}")

    try:
        # 1. Fetch PR info via GitHub API
        gh_client = GitHubClient()
        pr = gh_client.get_pull_request(repo_full_name, pr_number)
        commit_sha = pr.head.sha
        branch = pr.head.ref
        clone_url = pr.head.repo.clone_url
        repo_name = repo_full_name.split("/")[-1]

        # Get changed files list
        changed_files = gh_client.get_pr_diff_files(repo_full_name, pr_number)
        if not changed_files:
            logger.info(f"No files changed in {repo_full_name}#{pr_number}")
            return

        # 2. Set pending status
        if ENABLE_PR_COMMENTS and commit_sha:
            try:
                commenter = GitHubCommenter()
                commenter.set_commit_status(
                    repo_full_name, commit_sha, "pending",
                    "Code governance review in progress...",
                )
            except Exception as e:
                logger.warning(f"Could not set pending status: {e}")

        # 3. Clone/pull the repo locally
        dest_dir = os.path.join(WORKSPACE_DIR, repo_name)
        _clone_or_pull(repo_full_name, clone_url, branch, dest_dir)

        # 4. Filter to supported file extensions that exist locally
        absolute_files = []
        for f in changed_files:
            if f.endswith(SUPPORTED_EXTENSIONS):
                abs_path = os.path.join(dest_dir, f)
                if os.path.exists(abs_path):
                    absolute_files.append(abs_path)

        if not absolute_files:
            logger.info(f"No supported code files in PR {repo_full_name}#{pr_number}")
            # Still set success status
            if ENABLE_PR_COMMENTS and commit_sha:
                commenter = GitHubCommenter()
                commenter.set_commit_status(
                    repo_full_name, commit_sha, "success",
                    "No code files to review.",
                )
            return

        logger.info(
            f"Running ReviewAgent on {len(absolute_files)} files "
            f"for {repo_full_name}#{pr_number}"
        )

        # 5. Run the full Code Reviewer pipeline
        agent = ReviewAgent()
        results = agent.review_file_list(
            files_to_scan=absolute_files,
            repo_name=repo_name,
            branch=branch,
            full_name=repo_full_name,
            pr_number=pr_number,
            repo_path=dest_dir,
        )

        if not results:
            logger.warning(f"ReviewAgent returned no results for {repo_full_name}#{pr_number}")
            return

        logger.info(
            f"Review complete: {results.get('total_issues', 0)} issues, "
            f"risk {results.get('severity_score', 0):.2f}, "
            f"block={results.get('should_block', False)}"
        )

        # 6. Post results to GitHub PR
        if ENABLE_PR_COMMENTS:
            _post_results_to_pr(repo_full_name, pr_number, commit_sha, results)

        # 7. Save locally for audit
        _save_review_locally(repo_full_name, pr_number, results)

        logger.info(f"Integrated review pipeline complete for {repo_full_name}#{pr_number}")

    except Exception as e:
        logger.error(f"Failed to complete review for {repo_full_name}#{pr_number}: {e}", exc_info=True)

        # Post error status if possible
        try:
            if commit_sha and repo_full_name:
                commenter = GitHubCommenter()
                commenter.set_commit_status(
                    repo_full_name, commit_sha, "error",
                    f"Review failed: {str(e)[:100]}",
                )
        except Exception:
            pass
