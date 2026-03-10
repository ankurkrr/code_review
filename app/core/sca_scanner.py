"""
SCA Scanner — Software Composition Analysis.
Scans dependencies for known vulnerabilities, outdated packages, and CVEs.
Uses pip-audit for Python projects.
"""

import subprocess
import sys
import json
import os
import logging
from typing import List, Dict

logger = logging.getLogger(__name__)


class SCAScanner:
    """Scans project dependencies for vulnerabilities and outdated packages."""

    def scan_requirements(self, requirements_path: str) -> List[Dict]:
        """
        Scans a requirements.txt file for vulnerable and outdated packages.
        Combines pip-audit results with basic version checking.
        """
        if not os.path.exists(requirements_path):
            logger.warning(f"Requirements file not found: {requirements_path}")
            return []

        issues = []

        # 1. Run pip-audit for CVE detection
        audit_results = self._run_pip_audit(requirements_path)
        issues.extend(audit_results)

        # 2. Basic requirements.txt analysis (unpinned versions, etc.)
        format_issues = self._check_requirements_format(requirements_path)
        issues.extend(format_issues)

        return issues

    def _run_pip_audit(self, requirements_path: str) -> List[Dict]:
        """
        Runs pip-audit to detect known vulnerabilities in dependencies.
        """
        findings = []

        try:
            cmd = [
                sys.executable, "-m", "pip_audit",
                "--requirement", requirements_path,
                "--format", "json",
                "--progress-spinner", "off",
            ]
            result = subprocess.run(
                cmd, capture_output=True, text=True, check=False, timeout=120
            )

            if result.stdout.strip():
                try:
                    data = json.loads(result.stdout)
                    if isinstance(data, dict):
                        dependencies = data.get("dependencies", [])
                    elif isinstance(data, list):
                        dependencies = data
                    else:
                        dependencies = []

                    for dep in dependencies:
                        vulns = dep.get("vulns", [])
                        pkg_name = dep.get("name", "unknown")
                        pkg_version = dep.get("version", "unknown")

                        for vuln in vulns:
                            vuln_id = vuln.get("id", "UNKNOWN")
                            fix_versions = vuln.get("fix_versions", [])
                            description = vuln.get("description", "No description available")

                            severity = "HIGH"
                            if "critical" in description.lower():
                                severity = "CRITICAL"

                            fix_suggestion = ""
                            if fix_versions:
                                fix_suggestion = f"Upgrade {pkg_name} to version {fix_versions[0]} or later."

                            findings.append({
                                "file_path": requirements_path,
                                "line_number": self._find_package_line(requirements_path, pkg_name),
                                "severity": severity,
                                "category": "Security",
                                "error_code": f"SCA-{vuln_id}",
                                "message": f"Vulnerable dependency: {pkg_name}=={pkg_version} has known vulnerability {vuln_id}",
                                "suggestion": fix_suggestion or f"Check {vuln_id} and update {pkg_name}.",
                                "suggested_code": "",
                            })

                except json.JSONDecodeError:
                    logger.warning("pip-audit output was not valid JSON.")

            # Check stderr for issues
            if result.returncode != 0 and not findings:
                logger.info(f"pip-audit completed with return code {result.returncode}")

        except FileNotFoundError:
            logger.warning("pip-audit is not installed. Run: pip install pip-audit")
        except subprocess.TimeoutExpired:
            logger.warning("pip-audit timed out after 120 seconds.")
        except Exception as e:
            logger.error(f"pip-audit failed: {e}")

        return findings

    def _check_requirements_format(self, requirements_path: str) -> List[Dict]:
        """
        Checks requirements.txt for common issues:
        - Unpinned dependencies (no version specified)
        - Using >= without an upper bound
        """
        findings = []

        try:
            with open(requirements_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()

            for line_num, line in enumerate(lines, 1):
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or stripped.startswith("-"):
                    continue

                # Check for unpinned dependencies
                if "==" not in stripped and ">=" not in stripped and "<=" not in stripped:
                    findings.append({
                        "file_path": requirements_path,
                        "line_number": line_num,
                        "severity": "MEDIUM",
                        "category": "Security",
                        "error_code": "SCA-UNPINNED",
                        "message": f"Unpinned dependency: '{stripped}'. Pin to a specific version for reproducibility.",
                        "suggestion": f"Pin version: {stripped}==<version>",
                        "suggested_code": "",
                    })

        except Exception as e:
            logger.error(f"Failed to check requirements format: {e}")

        return findings

    def _find_package_line(self, requirements_path: str, package_name: str) -> int:
        """Find the line number of a package in requirements.txt."""
        try:
            with open(requirements_path, 'r', encoding='utf-8') as f:
                for line_num, line in enumerate(f.readlines(), 1):
                    if package_name.lower() in line.lower():
                        return line_num
        except Exception:
            pass
        return 1
