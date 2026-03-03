import logging
import os
import subprocess
from apscheduler.schedulers.blocking import BlockingScheduler
from app.agents.review_agent import ReviewAgent
from app.core.notifier import EmailNotifier
from app.main import pull_repo
from app.config import WORKSPACE_DIR, TEAM_REPOS, COMMIT_CHECK_HOUR, COMMIT_CHECK_MINUTE

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def get_modified_files(repo_dir: str, commit_range: str = 'HEAD@{24 hours ago}..HEAD'):
    try:
        result = subprocess.run(
            ["git", "diff", "--name-only", "--diff-filter=ACMRT", commit_range],
            cwd=repo_dir, capture_output=True, text=True, check=True
        )
        files = result.stdout.strip().split('\n')
        supported = (".py", ".js", ".ts")
        # Ensure files exist in the repo directory context
        return [os.path.join(repo_dir, f) for f in files if f and f.endswith(supported) and os.path.exists(os.path.join(repo_dir, f))]
    except subprocess.CalledProcessError as e:
        logger.warning(f"Failed to get modified files for diff {commit_range}: {e.stderr}")
        return []

# In a real app, this list would be fetched from the database
MONITORED_REPOSITORIES = [
    {"name": "test-repo", "url": "https://github.com/example/test-repo.git", "branch": "main"}
]

def run_team_scan(is_daily_incremental: bool = True):
    logger.info(f"Starting scheduled code review scan. Incremental: {is_daily_incremental}")
    
    agent = ReviewAgent()
    notifier = EmailNotifier()
    
    for repo_info in MONITORED_REPOSITORIES:
        repo_name = repo_info["name"]
        repo_url = repo_info["url"]
        branch = repo_info["branch"]
        
        dest_dir = os.path.join(WORKSPACE_DIR, repo_name)
        
        try:
            logger.info(f"Processing repository {repo_name}...")
            # 1. Pull the latest code (or full clone)
            pull_repo(repo_url, branch, dest_dir)
            
            # 2. Determine scan files based on job type
            results = None
            if is_daily_incremental:
                # Try 24 hours diff, fallback to last commit
                modified_files = get_modified_files(dest_dir, 'HEAD@{24 hours ago}..HEAD')
                if not modified_files:
                    logger.info("No files in last 24h. Falling back to last commit diff.")
                    modified_files = get_modified_files(dest_dir, 'HEAD~1..HEAD')

                if not modified_files:
                    logger.info(f"No changes detected recently for {repo_name}. Skipping scan.")
                    continue
                    
                results = agent.review_file_list(modified_files, repo_name=repo_name, branch=branch)
            else:
                # Full weekly scan logic
                results = agent.run_review(dest_dir, repo_name, branch)
                
            # 3. Handle reporting
            if results:
                logger.info(f"Completed scan for {repo_name}. Issues: {results.get('total_issues')}, Risk: {results.get('severity_score', 0):.2f}")
                notifier.send_report(repo_name, results)
                
                # Write to the weekly text file
                if not is_daily_incremental:
                    with open("weekly_code_reviews.txt", "a", encoding="utf-8") as f:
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
                
        except Exception as e:
            logger.error(f"Failed scan process for {repo_name}: {e}")
            
    logger.info("Scheduled code review scan finished.")

def run_daily_scan():
    run_team_scan(is_daily_incremental=True)

def run_weekly_scan():
    run_team_scan(is_daily_incremental=False)

if __name__ == "__main__":
    scheduler = BlockingScheduler()
    
    # Run the Weekly Full Job exactly at 2AM on Monday
    scheduler.add_job(run_weekly_scan, 'cron', day_of_week='mon', hour=2, minute=0)
    
    logger.info("Scheduler started. Weekly full repository scan runs Mondays at 02:00 AM.")
    
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        pass
