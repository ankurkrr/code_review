"""
GitHub Issue Manager — Handles the lifecycle of GitHub Issues
for vulnerabilities and architectural violations found during governance scans.
"""

import logging
import hashlib
from github import GithubException
from app.core.github_client import GitHubClient

logger = logging.getLogger(__name__)


class GitHubIssueManager:
    """Creates and manages deduplicated GitHub issues for review findings."""

    def __init__(self):
        self.client = GitHubClient()

    def _generate_issue_hash(self, issue_data: dict) -> str:
        """
        Generates a unique hash for a finding to prevent duplicate issues.
        We fingerprint based on the file path and the specific error message/category,
        so if the same issue persists, we don't spam new tickets.
        """
        category = issue_data.get("category", "General")
        file_path = issue_data.get("file_path", "unknown")
        # We don't include line_number in hash because code moves around
        error_code = issue_data.get("error_code", "")
        
        fingerprint = f"{category}:{file_path}:{error_code}".encode("utf-8")
        return hashlib.md5(fingerprint).hexdigest()

    def process_review_results(self, full_name: str, results: dict):
        """
        Auto-creates or updates GitHub Issues for HIGH and CRITICAL findings.
        """
        issues = results.get("issues", [])
        if not issues:
            return

        severe_issues = [
            i for i in issues if i.get("severity") in ("HIGH", "CRITICAL")
        ]

        if not severe_issues:
            return

        try:
            repo = self.client.get_repo(full_name)
            
            # Fetch all currently open issues created by the bot
            # We look for a specific string identifier we put in the bodies
            open_issues = repo.get_issues(state="open")
            existing_hashes = {}
            for gh_issue in open_issues:
                # We embed the hash as a hidden HTML comment
                body = gh_issue.body or ""
                if "<!-- GOVERNANCE_HASH:" in body:
                    start = body.find("<!-- GOVERNANCE_HASH:") + len("<!-- GOVERNANCE_HASH:")
                    end = body.find("-->", start)
                    if start != -1 and end != -1:
                        issue_hash = body[start:end].strip()
                        existing_hashes[issue_hash] = gh_issue

            created_count = 0
            for finding in severe_issues:
                issue_hash = self._generate_issue_hash(finding)
                
                # Deduplication check
                if issue_hash in existing_hashes:
                    logger.debug(f"Issue {issue_hash} already exists. Skipping creation.")
                    continue

                self._create_github_issue(repo, finding, issue_hash)
                created_count += 1

            if created_count > 0:
                logger.info(f"Created {created_count} new governance issues in {full_name}.")

        except GithubException as e:
            logger.error(f"Failed to process GitHub issues for {full_name}: {e}")

    def _create_github_issue(self, repo, finding: dict, issue_hash: str):
        """Creates a single new issue for a specific finding."""
        severity = finding.get("severity", "HIGH")
        category = finding.get("category", "Security")
        file_path = finding.get("file_path", "unknown")
        line_number = finding.get("line_number", "?")
        message = finding.get("message", "No description provided.")
        suggestion = finding.get("suggestion", "")

        title = f"[{severity}] Governance Violation: {category} in {file_path.split('/')[-1]}"
        
        body_lines = [
            f"## 🚨 Code Governance Alert: {severity}",
            "",
            f"**Category:** {category}",
            f"**File:** `{file_path}` (Line {line_number})",
            "",
            "### Details",
            message,
            ""
        ]

        if suggestion:
            body_lines.extend([
                "### Recommendation",
                suggestion,
                ""
            ])

        # Hidden hash for deduplication tracking
        body_lines.append(f"<!-- GOVERNANCE_HASH: {issue_hash} -->")
        body_lines.append("")
        body_lines.append("*Automated by Code Governance Bot*")

        try:
            repo.create_issue(
                title=title,
                body="\n".join(body_lines),
                labels=["governance", severity.lower()]
            )
        except GithubException as e:
            logger.error(f"Failed to create issue '{title}': {e}")
