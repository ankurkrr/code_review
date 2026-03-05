from fastapi import FastAPI, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel
import os
import shutil
import subprocess
from datetime import datetime

from app.agents.review_agent import ReviewAgent
from app.config import (
    WORKSPACE_DIR, GITHUB_TOKEN,
    ENABLE_PR_COMMENTS, ENABLE_INLINE_COMMENTS, ENABLE_PR_BLOCKING,
    BLOCK_ON_CRITICAL, BLOCK_THRESHOLD_SCORE,
)
from app.core.github_commenter import GitHubCommenter

import logging
import json

logger = logging.getLogger(__name__)

app = FastAPI(title="Code Governance & Security Platform")


class PRWebhookPayload(BaseModel):
    repository: dict = {}
    pull_request: dict = {}
    zen: str = None  # GitHub ping event sends a 'zen' field


def pull_repo(repo_url: str, branch: str, dest_dir: str):
    """
    Helper function to clone or pull a repository using the configured GITHUB_TOKEN.
    Preserves git history so differential analysis works.
    """
    # Inject token into URL if provided and it's a github URL
    auth_url = repo_url
    if GITHUB_TOKEN and "github.com" in repo_url:
        protocol, _, domain_path = repo_url.partition("github.com/")
        auth_url = f"https://{GITHUB_TOKEN}@github.com/{domain_path}"

    try:
        if os.path.exists(os.path.join(dest_dir, ".git")):
            # Repository exists, pull latest changes
            print(f"Pulling latest changes for {dest_dir}...")
            subprocess.run(["git", "checkout", branch], cwd=dest_dir, check=True, capture_output=True)
            subprocess.run(["git", "pull", "origin", branch], cwd=dest_dir, check=True, capture_output=True)
        else:
            # Repository doesn't exist, clone it
            print(f"Cloning repository to {dest_dir}...")
            if os.path.exists(dest_dir):
                shutil.rmtree(dest_dir, ignore_errors=True)
            subprocess.run(
                ["git", "clone", "-b", branch, auth_url, dest_dir],
                check=True,
                capture_output=True
            )
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"Failed to clone/pull repository: {e.stderr.decode() if getattr(e, 'stderr', None) else e}")


def background_scan_task(
    repo_name: str,
    clone_url: str,
    branch: str,
    modified_files: list = None,
    full_name: str = None,
    pr_number: int = None,
    commit_sha: str = None,
):
    """
    Background task that runs the review pipeline and posts results.
    If pr_number is provided, results are posted as GitHub PR comments.
    Otherwise, results are written to the local text file (push events).
    """
    try:
        dest_dir = os.path.join(WORKSPACE_DIR, repo_name)
        pull_repo(clone_url, branch, dest_dir)
        
        agent = ReviewAgent()
        
        results = None
        if not modified_files:
            print("No modified files found in commit payload. Skipping differential scan.")
            return

        # Filter files to make sure they exist and are supported extensions
        supported = (".py", ".js", ".ts", ".tsx", ".jsx")
        absolute_files = [
            os.path.join(dest_dir, f) for f in modified_files 
            if f and f.endswith(supported) and os.path.exists(os.path.join(dest_dir, f))
        ]
        
        if absolute_files:
            print(f"Running differential scan on {len(absolute_files)} modified files...")
            results = agent.review_file_list(absolute_files, repo_name, branch)
        else:
            print("No supported code files modified in this push. Skipping scan.")
            return
        
        # Log results
        print(f"Background check results for {repo_name}: {results}")

        if results:
            # --- GitHub PR Comments (NEW) ---
            if pr_number and full_name and ENABLE_PR_COMMENTS:
                _post_github_results(full_name, pr_number, commit_sha, results)

            # --- Text File Output (LEGACY — kept as secondary log) ---
            _write_results_to_file(results, repo_name, branch, modified_files)

    except Exception as e:
        logger.error(f"Background scan failed: {str(e)}")

        # If we have PR context, post failure status
        if pr_number and full_name and commit_sha:
            try:
                commenter = GitHubCommenter()
                commenter.set_commit_status(
                    full_name, commit_sha, "error",
                    f"Scan failed: {str(e)[:100]}"
                )
            except Exception:
                pass


def _post_github_results(full_name: str, pr_number: int, commit_sha: str, results: dict):
    """Posts scan results to GitHub PR as comments and commit status."""
    try:
        commenter = GitHubCommenter()
        issues = results.get("issues", [])
        severity_score = results.get("severity_score", 0)

        # 1. Post summary comment on PR
        commenter.post_review_summary(full_name, pr_number, results)

        # 2. Post inline comments on specific lines
        if ENABLE_INLINE_COMMENTS and issues and commit_sha:
            commenter.post_inline_comments(full_name, pr_number, commit_sha, issues)

        # 3. Set commit status (pass/fail)
        if commit_sha:
            has_critical = any(i.get("severity") == "CRITICAL" for i in issues)
            should_block = False

            if ENABLE_PR_BLOCKING:
                if BLOCK_ON_CRITICAL and has_critical:
                    should_block = True
                if severity_score >= BLOCK_THRESHOLD_SCORE:
                    should_block = True

            if should_block:
                commenter.set_commit_status(
                    full_name, commit_sha, "failure",
                    f"Blocked: {len(issues)} issues, risk score {severity_score:.2f}"
                )
            else:
                commenter.set_commit_status(
                    full_name, commit_sha, "success",
                    f"Passed: {len(issues)} issues, risk score {severity_score:.2f}"
                )

        logger.info(f"GitHub PR results posted to {full_name} PR #{pr_number}")

    except Exception as e:
        logger.error(f"Failed to post GitHub results: {e}")


def _write_results_to_file(results: dict, repo_name: str, branch: str, modified_files: list = None):
    """Writes scan results to a local text file (legacy output)."""
    output_file = "weekly_code_reviews.txt" if modified_files is None else "code_reviews.txt"

    with open(output_file, "a", encoding="utf-8") as f:
        f.write(f"\n{'='*50}\n")
        f.write(f"Date: {results.get('timestamp')}\n")
        f.write(f"Repository: {repo_name} (Branch: {branch})\n")
        f.write(f"Total Issues: {results.get('total_issues')} | ")
        f.write(f"Risk Index: {results.get('severity_score', 0):.2f}\n")
        f.write(f"{'-'*50}\n")
        
        summary = results.get('summary')
        if summary:
            f.write(f"\n[SUMMARY]\n{summary}\n")
        
        key_points = results.get('key_points', [])
        if key_points:
            f.write("\n[KEY POINTS]\n")
            for pt in key_points:
                f.write(f"  * {pt}\n")
        
        f.write(f"\n{'-'*50}\n")

        issues = results.get("issues", [])
        if issues:
            for issue in issues:
                err_code = f" {issue.get('error_code')}" if issue.get("error_code") else ""
                f.write(f"[{issue.get('severity')}{err_code}] {issue.get('category')}\n")
                f.write(f"   File: {issue.get('file_path')}:{issue.get('line_number')}\n")
                f.write(f"   Detail: {issue.get('message')}\n")
                if issue.get("suggestion"):
                    f.write(f"   Suggestion: {issue.get('suggestion')}\n")
                if issue.get("suggested_code"):
                    f.write(f"   Suggested Code:\n      {issue.get('suggested_code').replace(chr(10), chr(10)+'      ')}\n")
                f.write("\n")
        else:
            f.write("No issues found! Great job.\n\n")


@app.post("/webhook/pr")
async def pr_webhook(request: Request, payload: dict, background_tasks: BackgroundTasks):
    """
    GitHub PR Webhook endpoint.
    Handles push, pull_request, and ping events.
    For PR events: posts review results as PR comments.
    For push events: writes results to local file.
    """
    # GitHub sends a header to identify the event type
    event = request.headers.get("X-GitHub-Event", "unknown")
    
    # Ignore background noise events (like 'status', 'workflow_run', 'deployment')
    if event not in ["push", "pull_request", "ping", "unknown"]:
        return {"message": f"Ignored event: {event}"}

    # Handle GitHub 'ping' event
    if "zen" in payload:
        return {"message": "Ping received successfully!", "zen": payload.get("zen")}

    repository = payload.get("repository", {})
    repo_name = repository.get("name")
    full_name = repository.get("full_name")  # e.g. "org/repo_name"
    clone_url = repository.get("clone_url")
    
    # --- Extract PR-specific data ---
    pull_request = payload.get("pull_request", {})
    pr_number = None
    commit_sha = None
    branch = pull_request.get("head", {}).get("ref")

    if pull_request and pull_request.get("number"):
        pr_number = pull_request.get("number")
        commit_sha = pull_request.get("head", {}).get("sha")
    
    modified_files = []
    
    # If not a pull request, try to get branch from push event
    if not branch and "ref" in payload:
        # push event 'ref' looks like 'refs/heads/branch_name'
        ref_parts = payload.get("ref").split("/")
        branch = ref_parts[-1] if len(ref_parts) > 0 else payload.get("ref")
        
        # Extract files that were added or modified in this push
        for commit in payload.get("commits", []):
            modified_files.extend(commit.get("added", []))
            modified_files.extend(commit.get("modified", []))

        # Use head_commit SHA for push events
        head_commit = payload.get("head_commit", {})
        if head_commit:
            commit_sha = head_commit.get("id")
    
    # For PR events, get modified files from the PR itself
    if pr_number and not modified_files:
        try:
            from app.core.github_client import GitHubClient
            client = GitHubClient()
            modified_files = client.get_pr_diff_files(full_name, pr_number)
        except Exception as e:
            logger.warning(f"Could not fetch PR files via API, falling back to webhook data: {e}")

    if not all([repo_name, full_name, clone_url, branch]):
        logger.warning(f"WEBHOOK 400 REJECT: Missing data. Payload keys: {payload.keys()}")
        logger.warning(f"Mapped variables -> Repo: {repo_name}, Full: {full_name}, Clone: {clone_url}, Branch: {branch}")
        raise HTTPException(status_code=400, detail="Missing repository or branch information in payload.")

    # Set pending status on commit if we have SHA
    if commit_sha and full_name and ENABLE_PR_COMMENTS:
        try:
            commenter = GitHubCommenter()
            commenter.set_commit_status(
                full_name, commit_sha, "pending",
                "Code governance scan in progress..."
            )
        except Exception as e:
            logger.warning(f"Could not set pending status: {e}")

    background_tasks.add_task(
        background_scan_task,
        repo_name, clone_url, branch,
        list(set(modified_files)),
        full_name, pr_number, commit_sha,
    )
    
    return {
        "message": f"Scan triggered for {repo_name} on branch {branch}.",
        "pr_number": pr_number,
        "files_to_scan": len(modified_files),
    }


@app.get("/api/metrics/{repo_name}")
def get_metrics(repo_name: str):
    """
    Dashboard API endpoint.
    Retrieves latest metrics. 
    NOTE: Database persistence has been removed, this is currently unlinked.
    """
    raise HTTPException(status_code=404, detail="Database persistence removed. Metrics unavailable.")
