from fastapi import FastAPI, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel
import os
import shutil
import subprocess
from datetime import datetime

from app.agents.review_agent import ReviewAgent
from app.config import WORKSPACE_DIR, GITHUB_TOKEN

app = FastAPI(title="Code Error Monitoring System")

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

def background_scan_task(repo_name: str, clone_url: str, branch: str, modified_files: list = None):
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
        
        # Log results for now since we removed the DB
        print(f"Background check results for {repo_name}: {results}")

        if results:
            
            output_file = "weekly_code_reviews.txt" if modified_files is None else "code_reviews.txt"
            
            # Append nicely to a local text file
            with open(output_file, "a", encoding="utf-8") as f:
                f.write(f"\n{'='*50}\n")
                f.write(f"Date: {results.get('timestamp')}\n")
                f.write(f"Repository: {repo_name} (Branch: {branch})\n")
                f.write(f"Total Issues: {results.get('total_issues')} | ")
                f.write(f"Risk Index: {results.get('severity_score', 0):.2f}\n")
                f.write(f"{'-'*50}\n")
                
                # Write Summary and Key Points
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

    except Exception as e:
        print(f"Background scan failed: {str(e)}")


import json

@app.post("/webhook/pr")
async def pr_webhook(request: Request, payload: dict, background_tasks: BackgroundTasks):
    """
    GitHub/GitLab PR Webhook endpoint.
    Triggers a code scan on the PR branch if the repository matches one listed in TEAM_REPOS.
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
    full_name = repository.get("full_name") # e.g. "org/repo_name"
    clone_url = repository.get("clone_url")
    
    # Try to get branch from pull request first
    pull_request = payload.get("pull_request", {})
    branch = pull_request.get("head", {}).get("ref")
    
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
    
    if not all([repo_name, full_name, clone_url, branch]):
        print(f"WEBHOOK 400 REJECT: Missing data. Payload keys: {payload.keys()}")
        print(f"Mapped variables -> Repo: {repo_name}, Full: {full_name}, Clone: {clone_url}, Branch: {branch}")
        raise HTTPException(status_code=400, detail="Missing repository or branch information in payload.")
        
    background_tasks.add_task(background_scan_task, repo_name, clone_url, branch, list(set(modified_files)))
    
    return {"message": f"Scan triggered for {repo_name} on branch {branch}. Files to scan: {len(modified_files)}"}


@app.get("/api/metrics/{repo_name}")
def get_metrics(repo_name: str):
    """
    Dashboard API endpoint.
    Retrieves latest metrics. 
    NOTE: Database persistence has been removed, this is currently unlinked.
    """
    raise HTTPException(status_code=404, detail="Database persistence removed. Metrics unavailable.")
