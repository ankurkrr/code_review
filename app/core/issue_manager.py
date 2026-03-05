"""
Issue Manager — Auto-creates, deduplicates, and updates GitHub Issues
for vulnerabilities and architectural violations.
"""

import logging
from github import GithubException
from app.core.github_client import GitHubClient

logger = logging.getLogger(__name__)

# Label definitions for auto-created issues
SEVERITY_LABELS = {
    "CRITICAL": "severity:critical",
    "HIGH": "severity:high",
    "MEDIUM": "severity:medium",
    "LOW": "severity:low",
}

CATEGORY_LABELS = {
    "Security": "type:security",
    "Architecture/Style": "type:architecture",
    "Bug": "type:bug",
    "Performance": "type:performance",
    "Architecture": "type:architecture",
    "Style": "type:style",
}

# Prefix for auto-created issue titles (used for deduplication)
ISSUE_PREFIX = "[Governance Bot]"


class IssueManager:
    """Manages the lifecycle of GitHub Issues from scan findings."""

    def __init__(self):
        self.client = GitHubClient()

    def process_findings(self, full_name: str, issues: list, pr_number: int = None, branch: str = "main"):
        """
        Process a list of scan findings and create/update GitHub Issues for
        CRITICAL and HIGH severity items.
        """
        # Only create issues for CRITICAL and HIGH severity findings
        actionable = [i for i in issues if i.get("severity") in ("CRITICAL", "HIGH")]

        if not actionable:
            logger.info("No CRITICAL/HIGH findings to create issues for.")
            return

        repo = self.client.get_repo(full_name)
        created = 0
        updated = 0

        for finding in actionable:
            title = self._build_title(finding)
            body = self._build_body(finding, pr_number, branch)
            labels = self._build_labels(finding)

            try:
                existing = self._find_existing_issue(repo, title)

                if existing:
                    # Update existing issue with new occurrence
                    self._update_issue(existing, finding, pr_number, branch)
                    updated += 1
                else:
                    # Create new issue
                    self._create_issue(repo, title, body, labels)
                    created += 1

            except GithubException as e:
                logger.error(f"Failed to process issue for finding: {e}")

        logger.info(f"Issue lifecycle complete: {created} created, {updated} updated.")

    def _find_existing_issue(self, repo, title: str):
        """
        Search for an existing open issue with the same title prefix.
        Uses the core fingerprint (file + error_code) for deduplication.
        """
        # Extract the fingerprint portion of the title for matching
        fingerprint = title.split(" — ")[0] if " — " in title else title

        try:
            open_issues = repo.get_issues(state="open", labels=[SEVERITY_LABELS.get("CRITICAL", "severity:critical")])
            for issue in open_issues:
                if issue.title.startswith(fingerprint):
                    return issue

            open_issues = repo.get_issues(state="open", labels=[SEVERITY_LABELS.get("HIGH", "severity:high")])
            for issue in open_issues:
                if issue.title.startswith(fingerprint):
                    return issue
        except GithubException:
            pass

        return None

    def _create_issue(self, repo, title: str, body: str, labels: list):
        """Create a new GitHub Issue."""
        try:
            # Ensure labels exist on the repo
            existing_labels = {l.name for l in repo.get_labels()}
            for label in labels:
                if label not in existing_labels:
                    try:
                        color = "d73a4a" if "critical" in label else "e4e669" if "high" in label else "0075ca"
                        repo.create_label(name=label, color=color)
                    except GithubException:
                        pass  # Label might already exist or we lack permissions

            issue = repo.create_issue(title=title, body=body, labels=labels)
            logger.info(f"Created GitHub Issue #{issue.number}: {title}")
            return issue
        except GithubException as e:
            logger.error(f"Failed to create issue '{title}': {e}")
            raise

    def _update_issue(self, issue, finding: dict, pr_number: int = None, branch: str = "main"):
        """Update an existing issue with a new occurrence comment."""
        comment = self._build_update_comment(finding, pr_number, branch)
        try:
            issue.create_comment(comment)
            logger.info(f"Updated GitHub Issue #{issue.number} with new occurrence.")
        except GithubException as e:
            logger.error(f"Failed to update issue #{issue.number}: {e}")

    # -------------------------------------------------------------------------
    # Formatting Helpers
    # -------------------------------------------------------------------------

    def _build_title(self, finding: dict) -> str:
        """Build issue title from finding."""
        severity = finding.get("severity", "LOW")
        category = finding.get("category", "Unknown")
        file_path = finding.get("file_path", "unknown").split("/")[-1]
        error_code = finding.get("error_code", "")

        code_str = f" `{error_code}`" if error_code else ""
        return f"{ISSUE_PREFIX} [{severity}] {category}{code_str} — {file_path}"

    def _build_body(self, finding: dict, pr_number: int = None, branch: str = "main") -> str:
        """Build issue body from finding."""
        lines = [
            f"## 🚨 {finding.get('severity', 'LOW')} — {finding.get('category', 'Unknown')}",
            "",
            f"**File:** `{finding.get('file_path', 'unknown')}`",
            f"**Line:** {finding.get('line_number', '—')}",
            f"**Error Code:** `{finding.get('error_code', 'N/A')}`",
            f"**Branch:** `{branch}`",
        ]

        if pr_number:
            lines.append(f"**Source PR:** #{pr_number}")

        lines.append("")
        lines.append("### Description")
        lines.append(finding.get("message", "No description available."))

        suggestion = finding.get("suggestion", "")
        if suggestion:
            lines.append("")
            lines.append("### Suggestion")
            lines.append(suggestion)

        suggested_code = finding.get("suggested_code", "")
        if suggested_code:
            lines.append("")
            lines.append("### Suggested Fix")
            lines.append("```python")
            lines.append(suggested_code)
            lines.append("```")

        lines.append("")
        lines.append("---")
        lines.append("*Auto-created by Code Governance Bot*")

        return "\n".join(lines)

    def _build_update_comment(self, finding: dict, pr_number: int = None, branch: str = "main") -> str:
        """Build a comment for updating an existing issue."""
        lines = [
            "### 🔄 New Occurrence Detected",
            "",
            f"**File:** `{finding.get('file_path', 'unknown')}`",
            f"**Line:** {finding.get('line_number', '—')}",
            f"**Branch:** `{branch}`",
        ]
        if pr_number:
            lines.append(f"**Source PR:** #{pr_number}")
        lines.append("")
        lines.append(finding.get("message", ""))
        return "\n".join(lines)

    def _build_labels(self, finding: dict) -> list:
        """Build label list from finding."""
        labels = ["governance-bot"]
        severity = finding.get("severity", "LOW")
        category = finding.get("category", "")

        if severity in SEVERITY_LABELS:
            labels.append(SEVERITY_LABELS[severity])
        if category in CATEGORY_LABELS:
            labels.append(CATEGORY_LABELS[category])

        return labels
