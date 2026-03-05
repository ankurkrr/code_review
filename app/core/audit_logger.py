"""
Audit Logger — Structured, compliance-ready logging of all governance actions.
Logs scan events, findings, and human resolutions to a JSON Lines file.
"""

import json
import os
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

AUDIT_LOG_PATH = os.getenv("AUDIT_LOG_PATH", "audit_log.jsonl")


class AuditLogger:
    """Structured audit logger for compliance tracking."""

    def __init__(self, log_path: str = None):
        self.log_path = log_path or AUDIT_LOG_PATH

    def log_scan_event(
        self,
        repo_name: str,
        branch: str,
        total_files: int,
        total_issues: int,
        severity_score: float,
        should_block: bool,
        pr_number: Optional[int] = None,
        commit_sha: Optional[str] = None,
        findings_summary: Optional[Dict] = None,
    ):
        """Log a scan event with all metadata."""
        entry = {
            "event_type": "scan",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "repo_name": repo_name,
            "branch": branch,
            "pr_number": pr_number,
            "commit_sha": commit_sha,
            "total_files": total_files,
            "total_issues": total_issues,
            "severity_score": severity_score,
            "should_block": should_block,
            "findings_summary": findings_summary or {},
        }
        self._write_entry(entry)

    def log_finding(
        self,
        repo_name: str,
        finding: Dict,
        pr_number: Optional[int] = None,
        action_taken: str = "reported",
    ):
        """Log an individual finding with the action taken."""
        entry = {
            "event_type": "finding",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "repo_name": repo_name,
            "pr_number": pr_number,
            "severity": finding.get("severity", "LOW"),
            "category": finding.get("category", ""),
            "error_code": finding.get("error_code", ""),
            "file_path": finding.get("file_path", ""),
            "line_number": finding.get("line_number", 0),
            "message": finding.get("message", ""),
            "action_taken": action_taken,
        }
        self._write_entry(entry)

    def log_pr_decision(
        self,
        repo_name: str,
        pr_number: int,
        decision: str,
        reason: str,
        commit_sha: Optional[str] = None,
    ):
        """Log a PR blocking/approval decision."""
        entry = {
            "event_type": "pr_decision",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "repo_name": repo_name,
            "pr_number": pr_number,
            "commit_sha": commit_sha,
            "decision": decision,  # "blocked", "approved", "pending"
            "reason": reason,
        }
        self._write_entry(entry)

    def log_human_resolution(
        self,
        repo_name: str,
        pr_number: int,
        issue_id: str,
        resolution: str,
        resolved_by: Optional[str] = None,
    ):
        """Log a human resolution of an automated finding."""
        entry = {
            "event_type": "human_resolution",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "repo_name": repo_name,
            "pr_number": pr_number,
            "issue_id": issue_id,
            "resolution": resolution,  # "fixed", "acknowledged", "false_positive"
            "resolved_by": resolved_by,
        }
        self._write_entry(entry)

    def _write_entry(self, entry: dict):
        """Append a JSON entry to the audit log file."""
        try:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, default=str) + "\n")
        except Exception as e:
            logger.error(f"Failed to write audit log entry: {e}")
