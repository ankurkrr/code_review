"""
GitHub Commenter — Posts review results as PR comments, in-line annotations,
and sets commit statuses (pass/fail) on GitHub.
"""

import logging
from github import GithubException
from app.core.github_client import GitHubClient

logger = logging.getLogger(__name__)

# Severity to emoji mapping for visual PR comments
SEVERITY_EMOJI = {
    "CRITICAL": "🔴",
    "HIGH": "🟠",
    "MEDIUM": "🟡",
    "LOW": "🔵",
}


class GitHubCommenter:
    """Posts code review findings to GitHub PRs as comments and annotations."""

    def __init__(self):
        self.client = GitHubClient()

    def post_review_summary(self, full_name: str, pr_number: int, scan_results: dict):
        """
        Posts a formatted summary comment on the PR with all findings.
        """
        try:
            pr = self.client.get_pull_request(full_name, pr_number)

            body = self._format_summary(scan_results)
            pr.create_issue_comment(body)
            logger.info(f"Posted review summary to PR #{pr_number} on {full_name}")

        except GithubException as e:
            logger.error(f"Failed to post review summary to PR #{pr_number}: {e}")
            raise

    def post_inline_comments(self, full_name: str, pr_number: int, commit_sha: str, issues: list):
        """
        Posts in-line review comments on specific files and lines in a PR.
        Only posts for issues where the file was part of the PR diff.
        """
        try:
            pr = self.client.get_pull_request(full_name, pr_number)
            commit = self.client.get_commit(full_name, commit_sha)

            # Get files changed in PR to filter relevant comments
            pr_files = {f.filename for f in pr.get_files()}

            posted = 0
            for issue in issues:
                file_path = issue.get("file_path", "")
                line = issue.get("line_number", 1)

                # Normalize file path — strip leading repo dir if present
                # PR files use relative paths from repo root
                normalized_path = self._normalize_path(file_path, full_name)

                if normalized_path not in pr_files:
                    continue

                body = self._format_inline_comment(issue)

                try:
                    pr.create_review_comment(
                        body=body,
                        commit=commit,
                        path=normalized_path,
                        line=line,
                    )
                    posted += 1
                except GithubException as e:
                    # Line might not be in the diff — this is expected for some issues
                    logger.debug(f"Skipped inline comment on {normalized_path}:{line} — {e.data.get('message', str(e))}")

            logger.info(f"Posted {posted} inline comments to PR #{pr_number}")

        except GithubException as e:
            logger.error(f"Failed to post inline comments to PR #{pr_number}: {e}")

    def set_commit_status(self, full_name: str, sha: str, state: str, description: str, context: str = "Code Governance Bot"):
        """
        Sets a commit status (pending, success, failure, error) on the given SHA.
        Used to block/pass PRs based on review results.

        Args:
            state: One of 'pending', 'success', 'failure', 'error'
        """
        try:
            commit = self.client.get_commit(full_name, sha)
            commit.create_status(
                state=state,
                description=description[:140],  # GitHub caps at 140 chars
                context=context,
            )
            logger.info(f"Set commit status '{state}' on {sha[:8]} in {full_name}")
        except GithubException as e:
            logger.error(f"Failed to set commit status on {sha}: {e}")

    # -------------------------------------------------------------------------
    # Formatting Helpers
    # -------------------------------------------------------------------------

    def _format_summary(self, scan_results: dict) -> str:
        """Formats scan results into a Markdown PR comment."""
        total_issues = scan_results.get("total_issues", 0)
        severity_score = scan_results.get("severity_score", 0)
        total_files = scan_results.get("total_files", 0)
        summary_text = scan_results.get("summary", "")
        key_points = scan_results.get("key_points", [])
        issues = scan_results.get("issues", [])

        # Header
        if severity_score > 0.5:
            status_icon = "🚨"
            status_text = "Action Required"
        elif severity_score > 0.1:
            status_icon = "⚠️"
            status_text = "Review Recommended"
        else:
            status_icon = "✅"
            status_text = "Looks Good"

        lines = [
            f"## {status_icon} Code Governance Review — {status_text}",
            "",
            f"| Metric | Value |",
            f"|--------|-------|",
            f"| Files Scanned | {total_files} |",
            f"| Issues Found | {total_issues} |",
            f"| Risk Index | `{severity_score:.2f}` |",
            "",
        ]

        # Summary
        if summary_text:
            lines.append(f"### 📋 Summary")
            lines.append(summary_text)
            lines.append("")

        # Key Points
        if key_points:
            lines.append("### 🔑 Key Points")
            for pt in key_points:
                lines.append(f"- {pt}")
            lines.append("")

        # Issues Table (top 20 to avoid huge comments)
        if issues:
            lines.append("### 🔍 Findings")
            lines.append("")
            lines.append("| Severity | Category | File | Line | Message |")
            lines.append("|----------|----------|------|------|---------|")

            for issue in issues[:20]:
                sev = issue.get("severity", "LOW")
                emoji = SEVERITY_EMOJI.get(sev, "⚪")
                cat = issue.get("category", "")
                fp = issue.get("file_path", "").split("/")[-1]  # basename
                ln = issue.get("line_number", "—")
                msg = issue.get("message", "")[:80]
                lines.append(f"| {emoji} {sev} | {cat} | `{fp}` | {ln} | {msg} |")

            if len(issues) > 20:
                lines.append(f"\n*...and {len(issues) - 20} more issues.*")
            lines.append("")
        else:
            lines.append("### ✅ No issues found! Great job.")
            lines.append("")

        lines.append("---")
        lines.append("*Automated by Code Governance Bot*")

        return "\n".join(lines)

    def _format_inline_comment(self, issue: dict) -> str:
        """Formats a single issue as an inline PR comment."""
        sev = issue.get("severity", "LOW")
        emoji = SEVERITY_EMOJI.get(sev, "⚪")
        cat = issue.get("category", "")
        err_code = issue.get("error_code", "")
        msg = issue.get("message", "")
        suggestion = issue.get("suggestion", "")
        suggested_code = issue.get("suggested_code", "")

        lines = [f"{emoji} **[{sev}]** {cat}"]
        if err_code:
            lines[0] += f" `{err_code}`"
        lines.append("")
        lines.append(msg)

        if suggestion:
            lines.append("")
            lines.append(f"💡 **Suggestion:** {suggestion}")

        if suggested_code:
            lines.append("")
            lines.append("```suggestion")
            lines.append(suggested_code)
            lines.append("```")

        return "\n".join(lines)

    def _normalize_path(self, file_path: str, full_name: str) -> str:
        """
        Strips the local clone directory path prefix to get a repo-relative path.
        E.g., '/tmp/reviewer_workspace/repo/app/main.py' → 'app/main.py'
        """
        # Replace backslashes with forward slashes
        normalized = file_path.replace("\\", "/")

        # Try to find the repo name in the path and strip everything before it
        repo_name = full_name.split("/")[-1] if "/" in full_name else full_name
        if f"/{repo_name}/" in normalized:
            _, _, relative = normalized.partition(f"/{repo_name}/")
            return relative

        # Fallback: return the basename parts after common workspace dirs
        for prefix in ["/tmp/reviewer_workspace/", "/tmp/"]:
            if normalized.startswith(prefix):
                remainder = normalized[len(prefix):]
                # Strip the first directory (repo clone folder)
                parts = remainder.split("/", 1)
                if len(parts) > 1:
                    return parts[1]

        return normalized
