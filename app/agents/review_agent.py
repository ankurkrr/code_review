"""
Review Agent — Central orchestrator for the Code Governance Platform.
Integrates: Static Analysis (flake8/bandit), SAST, SCA, Architecture Enforcement,
Code Reuse Detection, LLM Review, Severity Scoring, Issue Lifecycle, and Audit Logging.
"""

import os
from datetime import datetime
from app.core.scanner import collect_source_files
from app.core.static_runner import StaticAnalyzer
from app.core.llm_reviewer import LLMReviewer
from app.core.normalizer import normalize_flake8, normalize_bandit, normalize_llm
from app.core.severity import SeverityScorer
from app.core.issue_manager import IssueManager
from app.core.architecture_checker import ArchitectureChecker
from app.core.reuse_checker import ReuseChecker
from app.core.context_detector import ContextDetector
from app.core.sca_scanner import SCAScanner
from app.core.audit_logger import AuditLogger
import logging

logger = logging.getLogger(__name__)

# Multi-pass count for sensitive code (configurable via env)
LLM_MULTI_PASS_COUNT = int(os.getenv("LLM_MULTI_PASS_COUNT", "1"))


class ReviewAgent:
    """
    Central orchestrator that runs the full governance review pipeline.
    """

    def __init__(self):
        # Core static analysis
        self.static_analyzer = StaticAnalyzer()

        # Architecture & reuse enforcement
        self.architecture_checker = ArchitectureChecker()
        self.reuse_checker = ReuseChecker()
        self.context_detector = ContextDetector()

        # SCA Dependency scanning
        self.sca_scanner = SCAScanner()

        # Severity & issue lifecycle
        self.severity_scorer = SeverityScorer()
        self.issue_manager = IssueManager()

        # Audit trail
        self.audit_logger = AuditLogger()

        # LLM Reviewer (optional — gracefully handles missing API key)
        self.llm_reviewer = None
        try:
            self.llm_reviewer = LLMReviewer()
        except Exception as e:
            logger.warning(f"LLMReviewer not initialized: {e}")

    def run_review(self, repo_path: str, repo_name: str, branch: str = "main") -> dict:
        """
        Orchestrates the full code review process for a repository directory.
        """
        logger.info(f"Starting full review for {repo_name} at directory: {repo_path}")
        files_to_scan = collect_source_files(repo_path)
        return self.review_file_list(files_to_scan, repo_name, branch, repo_path=repo_path)

    def review_file_list(
        self,
        files_to_scan: list,
        repo_name: str,
        branch: str = "main",
        full_name: str = None,
        pr_number: int = None,
        repo_path: str = None,
    ) -> dict:
        """
        Runs the complete governance pipeline on a list of files.
        """
        logger.info(f"Scanning {len(files_to_scan)} files for {repo_name}")

        all_issues = []

        for file_path in files_to_scan:
            if not os.path.exists(file_path):
                continue

            # Read file content once for all checks
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
            except Exception as e:
                logger.error(f"Cannot read {file_path}: {e}")
                continue

            # Detect component type for contextual rule application
            component_type = self.context_detector.detect(file_path, content)
            rules = self.context_detector.get_applicable_rules(component_type)

            # --- 1. Static Analysis (Flake8) ---
            try:
                flake8_raw = self.static_analyzer.run_flake8(file_path)
                flake8_issues = normalize_flake8(flake8_raw)
                all_issues.extend(flake8_issues)
            except Exception as e:
                logger.error(f"Flake8 error on {file_path}: {e}")

            # --- 2. Security Analysis (Bandit) ---
            if rules.get("run_security_scan", True):
                try:
                    bandit_raw = self.static_analyzer.run_bandit(file_path)
                    bandit_issues = normalize_bandit(bandit_raw)
                    all_issues.extend(bandit_issues)
                except Exception as e:
                    logger.error(f"Bandit error on {file_path}: {e}")

            # --- 3. Enhanced SAST (Secrets, Deprecated, Injection) ---
            if rules.get("run_security_scan", True):
                try:
                    sast_issues = self.static_analyzer.run_full_sast(file_path, content)
                    all_issues.extend(sast_issues)
                except Exception as e:
                    logger.error(f"SAST error on {file_path}: {e}")

            # --- 4. Architecture Enforcement ---
            if rules.get("enforce_architecture", True):
                try:
                    arch_issues = self.architecture_checker.check_file(file_path, content)
                    all_issues.extend(arch_issues)
                except Exception as e:
                    logger.error(f"Architecture check error on {file_path}: {e}")

            # --- 5. Code Reuse Enforcement ---
            if rules.get("enforce_reuse", True):
                try:
                    reuse_issues = self.reuse_checker.check_file(file_path, content)
                    all_issues.extend(reuse_issues)
                except Exception as e:
                    logger.error(f"Reuse check error on {file_path}: {e}")

            # --- 6. LLM Review ---
            if rules.get("run_llm_review", True) and self.llm_reviewer:
                file_issues = [i for i in all_issues if i['file_path'] == file_path]
                needs_deep_review = len(file_issues) > 0

                if needs_deep_review:
                    try:
                        llm_raw = self.llm_reviewer.review_code(
                            content, file_path, multi_pass=LLM_MULTI_PASS_COUNT
                        )
                        llm_issues = normalize_llm(llm_raw, file_path)
                        all_issues.extend(llm_issues)
                    except Exception as e:
                        logger.error(f"LLM review error on {file_path}: {e}")

        # --- 7. SCA Dependency Scan ---
        if repo_path:
            req_path = os.path.join(repo_path, "requirements.txt")
            if os.path.exists(req_path):
                try:
                    sca_issues = self.sca_scanner.scan_requirements(req_path)
                    all_issues.extend(sca_issues)
                except Exception as e:
                    logger.error(f"SCA scan error: {e}")

        # --- Compute Metrics ---
        total_files = len(files_to_scan)
        total_issues = len(all_issues)
        severity_score = self.severity_scorer.calculate_score(all_issues, total_files)
        severity_breakdown = self.severity_scorer.get_severity_breakdown(all_issues)
        should_block = self.severity_scorer.should_block_pr(all_issues, severity_score)

        logger.info(
            f"Review complete. {total_issues} issues across {total_files} files. "
            f"Risk: {severity_score:.2f} | Block: {should_block} | "
            f"Breakdown: {severity_breakdown}"
        )

        # --- Audit Log ---
        self.audit_logger.log_scan_event(
            repo_name=repo_name,
            branch=branch,
            total_files=total_files,
            total_issues=total_issues,
            severity_score=severity_score,
            should_block=should_block,
            pr_number=pr_number,
            findings_summary=severity_breakdown,
        )

        # --- Issue Lifecycle (GitHub Issues for CRITICAL/HIGH) ---
        if full_name and all_issues:
            try:
                self.issue_manager.process_findings(
                    full_name, all_issues,
                    pr_number=pr_number, branch=branch,
                )
            except Exception as e:
                logger.error(f"Issue lifecycle processing failed: {e}")

        # --- LLM Summary ---
        timestamp = datetime.now()
        summary_data = {"summary": "No LLM summary available.", "key_points": []}
        if self.llm_reviewer and all_issues:
            logger.info("Generating LLM summary of all issues...")
            summary_data = self.llm_reviewer.generate_summary(all_issues)

        return {
            "timestamp": timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "repo_name": repo_name,
            "branch": branch,
            "total_files": total_files,
            "total_issues": total_issues,
            "severity_score": severity_score,
            "severity_breakdown": severity_breakdown,
            "should_block": should_block,
            "summary": summary_data.get("summary", ""),
            "key_points": summary_data.get("key_points", []),
            "issues": all_issues,
        }
