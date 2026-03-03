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
TEAM_REPOS = [repo.strip() for repo in _team_repos_str.split(",")] if _team_repos_str else []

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
