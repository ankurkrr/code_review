import os
from dotenv import load_dotenv

load_dotenv()

# --- Core Settings ---
WORKSPACE_DIR = os.getenv("WORKSPACE_DIR", "/tmp/reviewer_workspace")

# --- APIs & Secrets ---
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET")

# --- Team & Repositories ---
# e.g. "ankurkrr:ankurkrr/code_reviewer,testuser:org/test-repo"
_team_repos_str = os.getenv("TEAM_REPOS", "")
TEAM_REPOS = [repo.strip() for repo in _team_repos_str.split(",")]if _team_repos_str else []

# --- Email Notifications (SMTP) ---
EMAIL_SENDER = os.getenv("EMAIL_SENDER")
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD")
_email_recipients_str = os.getenv("EMAIL_RECIPIENTS", "")
EMAIL_RECIPIENTS = [email.strip() for email in _email_recipients_str.split(",")] if _email_recipients_str else []
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))

# --- Scheduler Configuration ---
COMMIT_CHECK_HOUR = int(os.getenv("COMMIT_CHECK_HOUR", 21))
COMMIT_CHECK_MINUTE = int(os.getenv("COMMIT_CHECK_MINUTE", 0))

# --- GitHub PR Review Settings ---
ENABLE_PR_COMMENTS = os.getenv("ENABLE_PR_COMMENTS", "true").lower() == "true"
ENABLE_INLINE_COMMENTS = os.getenv("ENABLE_INLINE_COMMENTS", "true").lower() == "true"
ENABLE_PR_BLOCKING = os.getenv("ENABLE_PR_BLOCKING", "false").lower() == "true"

# --- Severity & Blocking Thresholds ---
BLOCK_ON_CRITICAL = os.getenv("BLOCK_ON_CRITICAL", "true").lower() == "true"
BLOCK_THRESHOLD_SCORE = float(os.getenv("BLOCK_THRESHOLD_SCORE", "1.0"))

# --- Logging ---
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

