"""
PR Review Bot Config — Bridges to the main Code Reviewer configuration.
All settings come from the root-level app/config.py (single source of truth).
"""

import os
import sys

# --- Path setup: import from parent Code Reviewer ---
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from app.config import (
    GITHUB_TOKEN,
    GITHUB_WEBHOOK_SECRET,
    GEMINI_API_KEY,
    LOG_LEVEL,
    ENABLE_PR_COMMENTS,
    ENABLE_INLINE_COMMENTS,
    ENABLE_PR_BLOCKING,
    BLOCK_ON_CRITICAL,
    BLOCK_THRESHOLD_SCORE,
    WORKSPACE_DIR,
)


class Config:
    """Settings object for backward compatibility."""
    GITHUB_TOKEN = GITHUB_TOKEN
    GITHUB_WEBHOOK_SECRET = GITHUB_WEBHOOK_SECRET or ""
    GEMINI_API_KEY = GEMINI_API_KEY or ""
    LOG_LEVEL = LOG_LEVEL

settings = Config()
