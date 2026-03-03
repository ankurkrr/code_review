import os
from datetime import datetime
from app.core.scanner import collect_source_files
from app.core.static_runner import StaticAnalyzer
from app.core.llm_reviewer import LLMReviewer
from app.core.normalizer import normalize_flake8, normalize_bandit, normalize_llm
import logging

logger = logging.getLogger(__name__)

class ReviewAgent:
    def __init__(self):
        self.static_analyzer = StaticAnalyzer()
        self.llm_reviewer = None
        
        # Try initializing LLM Reviewer, but allow fallback if API key isn't set
        try:
            self.llm_reviewer = LLMReviewer()
        except ValueError as e:
            logger.warning(f"LLMReviewer not initialized: {e}")

    def run_review(self, repo_path: str, repo_name: str, branch: str = "main") -> dict:
        """
        Orchestrates the full code review process for a repository directory.
        """
        logger.info(f"Starting review for {repo_name} at directory: {repo_path}")
        files_to_scan = collect_source_files(repo_path)
        return self.review_file_list(files_to_scan, repo_name, branch)

    def review_file_list(self, files_to_scan: list, repo_name: str, branch: str = "main") -> dict:
        """
        Runs the code review process on a specific list of files.
        Returns a dictionary with review metadata and issues.
        """
        logger.info(f"Scanning {len(files_to_scan)} specific files for {repo_name}")
        
        all_issues = []
        
        for file_path in files_to_scan:
            if not os.path.exists(file_path):
                continue
                
            # 1. Static Analysis (Flake8)
            try:
                flake8_raw = self.static_analyzer.run_flake8(file_path)
                flake8_issues = normalize_flake8(flake8_raw)
                all_issues.extend(flake8_issues)
            except Exception as e:
                logger.error(f"Flake8 error on {file_path}: {e}")

            # 2. Security Analysis (Bandit)
            try:
                bandit_raw = self.static_analyzer.run_bandit(file_path)
                bandit_issues = normalize_bandit(bandit_raw)
                all_issues.extend(bandit_issues)
            except Exception as e:
                logger.error(f"Bandit error on {file_path}: {e}")

            # 3. LLM Review (if available and file is flagged as risky, or randomly sample)
            # For this MVP, we will only run LLM on files that already have issues to save cost
            file_issues = [i for i in all_issues if i['file_path'] == file_path]
            needs_deep_review = len(file_issues) > 0
            
            if needs_deep_review and self.llm_reviewer:
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        code_content = f.read()
                    
                    llm_raw = self.llm_reviewer.review_code(code_content, file_path)
                    llm_issues = normalize_llm(llm_raw, file_path)
                    all_issues.extend(llm_issues)
                except Exception as e:
                    logger.error(f"LLM review error on {file_path}: {e}")

        # Compute Metrics
        total_files = len(files_to_scan)
        total_issues = len(all_issues)
        
        critical_high_count = sum(1 for i in all_issues if i["severity"] in ("CRITICAL", "HIGH"))
        medium_count = sum(1 for i in all_issues if i["severity"] == "MEDIUM")
        
        # Risk Index Formula: ((2 * RED) + WARNING) / TotalFiles
        # RED maps to Critical/High, WARNING maps to Medium
        severity_score = 0.0
        if total_files > 0:
            severity_score = ((2 * critical_high_count) + medium_count) / total_files
            
        logger.info(f"Review complete. Found {total_issues} issues across {total_files} files. Risk Index: {severity_score:.2f}")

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
            "summary": summary_data.get("summary", ""),
            "key_points": summary_data.get("key_points", []),
            "issues": all_issues
        }
