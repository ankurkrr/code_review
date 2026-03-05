"""
Enhanced Static Analyzer — Extends base flake8/bandit with custom SAST rules:
- Secret detection (hardcoded API keys, passwords, tokens)
- Deprecated function detection
- Injection risk detection (SQL, command, XSS)
"""

import subprocess
import sys
import re
import json
import logging
from typing import List, Dict

logger = logging.getLogger(__name__)

# --- Secret Detection Patterns ---
SECRET_PATTERNS = [
    (r"""(?i)(api[_-]?key|apikey)\s*=\s*['"][A-Za-z0-9_\-]{16,}['"]""", "Hardcoded API key detected"),
    (r"""(?i)(secret|password|passwd|pwd)\s*=\s*['"][^'"]{8,}['"]""", "Hardcoded secret/password detected"),
    (r"""(?i)(token)\s*=\s*['"][A-Za-z0-9_\-\.]{16,}['"]""", "Hardcoded token detected"),
    (r"""(?i)(aws_access_key_id|aws_secret_access_key)\s*=\s*['"][A-Za-z0-9/+=]{16,}['"]""", "Hardcoded AWS credential detected"),
    (r"""ghp_[A-Za-z0-9]{36}""", "GitHub personal access token detected"),
    (r"""sk-[A-Za-z0-9]{32,}""", "OpenAI API key detected"),
    (r"""AIza[A-Za-z0-9_\-]{35}""", "Google API key detected"),
]

# --- Deprecated Function Patterns ---
DEPRECATED_PATTERNS = [
    ("os.popen(", "os.popen() is deprecated. Use subprocess.run() instead.", "HIGH"),
    ("os.system(", "os.system() is deprecated and unsafe. Use subprocess.run() with shell=False.", "HIGH"),
    ("cgi.escape(", "cgi.escape() is deprecated since Python 3.2. Use html.escape() instead.", "MEDIUM"),
    ("imp.find_module(", "imp module is deprecated since Python 3.4. Use importlib instead.", "MEDIUM"),
    ("unittest.makeSuite(", "unittest.makeSuite() is deprecated. Use standard test discovery.", "LOW"),
    ("asyncio.coroutine", "@asyncio.coroutine is deprecated. Use async def instead.", "MEDIUM"),
]

# --- Injection Risk Patterns ---
INJECTION_PATTERNS = [
    (r"""execute\s*\(\s*[f"'].*{""", "Possible SQL injection: f-string in SQL execute()", "CRITICAL"),
    (r"""execute\s*\(\s*['"].*%s""", "Possible SQL injection: string formatting in execute()", "HIGH"),
    (r"""execute\s*\(\s*.*\+\s*""", "Possible SQL injection: string concatenation in execute()", "HIGH"),
    (r"""subprocess\.(?:run|call|Popen)\s*\(.*shell\s*=\s*True""", "Command injection risk: shell=True with subprocess", "HIGH"),
    (r"""os\.system\s*\(""", "Command injection risk: os.system() usage", "HIGH"),
    (r"""eval\s*\(""", "Code injection risk: eval() usage", "CRITICAL"),
    (r"""exec\s*\(""", "Code injection risk: exec() usage", "CRITICAL"),
    (r"""innerHTML\s*=""", "Possible XSS: innerHTML assignment", "HIGH"),
    (r"""document\.write\s*\(""", "Possible XSS: document.write() usage", "HIGH"),
    (r"""dangerouslySetInnerHTML""", "Possible XSS: dangerouslySetInnerHTML usage", "MEDIUM"),
]


class StaticAnalyzer:
    def __init__(self):
        pass

    def run_flake8(self, file_path: str) -> dict:
        """Runs flake8 on a given file and returns the JSON output."""
        cmd = [sys.executable, "-m", "flake8", "--format=json", file_path]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if not result.stdout.strip():
                return {}
            try:
                return json.loads(result.stdout)
            except json.JSONDecodeError:
                logger.warning(f"Flake8 JSON Parse Error on {file_path}.")
                return {}
        except Exception as e:
            raise RuntimeError(f"Flake8 failed to execute: {e}")

    def run_bandit(self, file_path: str) -> list:
        """Runs bandit on a given file and returns the JSON output."""
        cmd = [sys.executable, "-m", "bandit", "-f", "json", "-q", file_path]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if not result.stdout.strip():
                return []
            try:
                parsed = json.loads(result.stdout)
                return parsed.get("results", [])
            except json.JSONDecodeError:
                logger.warning(f"Bandit JSON Parse Error on {file_path}.")
                return []
        except Exception as e:
            raise RuntimeError(f"Bandit failed to execute: {e}")

    def run_secret_scan(self, file_path: str, content: str = None) -> List[Dict]:
        """
        Deterministic regex-based scan for hardcoded secrets.
        Does NOT use AI.
        """
        if content is None:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
            except Exception:
                return []

        findings = []
        for line_num, line in enumerate(content.split("\n"), 1):
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith("//"):
                continue

            for pattern, message in SECRET_PATTERNS:
                if re.search(pattern, line):
                    findings.append({
                        "file_path": file_path,
                        "line_number": line_num,
                        "severity": "CRITICAL",
                        "category": "Security",
                        "error_code": "SAST-SECRET",
                        "message": message,
                        "suggestion": "Remove hardcoded credentials. Use environment variables or a secrets manager.",
                        "suggested_code": "",
                    })
        return findings

    def run_deprecated_check(self, file_path: str, content: str = None) -> List[Dict]:
        """
        Scans for deprecated function usage.
        Does NOT use AI.
        """
        if content is None:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
            except Exception:
                return []

        findings = []
        for line_num, line in enumerate(content.split("\n"), 1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue

            for pattern, message, severity in DEPRECATED_PATTERNS:
                if pattern in line:
                    findings.append({
                        "file_path": file_path,
                        "line_number": line_num,
                        "severity": severity,
                        "category": "Security",
                        "error_code": "SAST-DEPRECATED",
                        "message": message,
                        "suggestion": "Replace with the modern equivalent.",
                        "suggested_code": "",
                    })
        return findings

    def run_injection_check(self, file_path: str, content: str = None) -> List[Dict]:
        """
        Scans for common injection vulnerabilities (SQL, command, XSS).
        Does NOT use AI.
        """
        if content is None:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
            except Exception:
                return []

        findings = []
        for line_num, line in enumerate(content.split("\n"), 1):
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith("//"):
                continue

            for pattern, message, severity in INJECTION_PATTERNS:
                if re.search(pattern, line):
                    findings.append({
                        "file_path": file_path,
                        "line_number": line_num,
                        "severity": severity,
                        "category": "Security",
                        "error_code": "SAST-INJECTION",
                        "message": message,
                        "suggestion": "Use parameterized queries, avoid shell=True, and sanitize user input.",
                        "suggested_code": "",
                    })
        return findings

    def run_full_sast(self, file_path: str, content: str = None) -> List[Dict]:
        """
        Runs all SAST checks (secrets, deprecated, injection) on a file.
        Returns combined findings.
        """
        issues = []
        issues.extend(self.run_secret_scan(file_path, content))
        issues.extend(self.run_deprecated_check(file_path, content))
        issues.extend(self.run_injection_check(file_path, content))
        return issues