"""
Severity Scoring Engine — Calculates risk scores and determines PR blocking decisions.
"""

import logging
from typing import List, Dict
from app.config import BLOCK_ON_CRITICAL, BLOCK_THRESHOLD_SCORE

logger = logging.getLogger(__name__)

# Weight multipliers for severity calculation
SEVERITY_WEIGHTS = {
    "CRITICAL": 4,
    "HIGH": 2,
    "MEDIUM": 1,
    "LOW": 0.25,
}


class SeverityScorer:
    """Calculates severity scores and blocking decisions for scan results."""

    def calculate_score(self, issues: List[Dict], total_files: int) -> float:
        """
        Calculates a normalized severity score.
        Formula: weighted_sum / total_files
        """
        if total_files == 0:
            return 0.0

        weighted_sum = 0.0
        for issue in issues:
            severity = issue.get("severity", "LOW")
            weighted_sum += SEVERITY_WEIGHTS.get(severity, 0.25)

        return round(weighted_sum / total_files, 2)

    def should_block_pr(self, issues: List[Dict], severity_score: float) -> bool:
        """
        Determines whether a PR should be blocked based on issues and score.
        """
        # Check if any CRITICAL issues exist
        if BLOCK_ON_CRITICAL:
            has_critical = any(i.get("severity") == "CRITICAL" for i in issues)
            if has_critical:
                logger.warning("PR block triggered: CRITICAL severity issue found.")
                return True

        # Check if overall score exceeds threshold
        if severity_score >= BLOCK_THRESHOLD_SCORE:
            logger.warning(f"PR block triggered: severity score {severity_score} >= threshold {BLOCK_THRESHOLD_SCORE}")
            return True

        return False

    def get_severity_breakdown(self, issues: List[Dict]) -> Dict[str, int]:
        """
        Returns a count of issues by severity level.
        """
        breakdown = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
        for issue in issues:
            sev = issue.get("severity", "LOW")
            if sev in breakdown:
                breakdown[sev] += 1
        return breakdown
