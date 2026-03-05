"""
Architecture Checker — Enforces architectural rules defined in standards/architecture_rules.yaml.
Validates import boundaries, directory structure, and forbidden patterns.
"""

import os
import re
import ast
import logging
from typing import List, Dict

import yaml

logger = logging.getLogger(__name__)

RULES_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "standards", "architecture_rules.yaml")


class ArchitectureChecker:
    """Validates code against defined architectural rules."""

    def __init__(self, rules_path: str = None):
        self.rules_path = rules_path or RULES_PATH
        self.rules = self._load_rules()

    def _load_rules(self) -> dict:
        """Load architecture rules from YAML file."""
        try:
            resolved = os.path.abspath(self.rules_path)
            with open(resolved, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f) or {}
        except FileNotFoundError:
            logger.warning(f"Architecture rules file not found: {self.rules_path}")
            return {}
        except Exception as e:
            logger.error(f"Failed to load architecture rules: {e}")
            return {}

    def check_file(self, file_path: str, file_content: str = None) -> List[Dict]:
        """
        Run all architecture checks on a single file.
        Returns normalized issue dicts.
        """
        issues = []

        if file_content is None:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    file_content = f.read()
            except Exception as e:
                logger.error(f"Cannot read {file_path}: {e}")
                return issues

        # 1. Check import boundaries
        issues.extend(self._check_imports(file_path, file_content))

        # 2. Check forbidden patterns
        issues.extend(self._check_forbidden_patterns(file_path, file_content))

        return issues

    def _check_imports(self, file_path: str, content: str) -> List[Dict]:
        """Validate import statements against import boundary rules."""
        issues = []
        import_rules = self.rules.get("import_rules", {})

        if not import_rules:
            return issues

        # Determine which module category this file belongs to
        normalized_path = file_path.replace("\\", "/")
        module_category = self._detect_module_category(normalized_path)

        if not module_category or module_category not in import_rules:
            return issues

        rules = import_rules[module_category]
        cannot_import = rules.get("cannot_import", [])

        if not cannot_import:
            return issues

        # Parse imports from the file
        try:
            tree = ast.parse(content)
        except SyntaxError:
            return issues

        for node in ast.walk(tree):
            module_name = None

            if isinstance(node, ast.Import):
                for alias in node.names:
                    module_name = alias.name
            elif isinstance(node, ast.ImportFrom):
                module_name = node.module or ""

            if module_name:
                for forbidden in cannot_import:
                    if module_name.startswith(forbidden):
                        issues.append({
                            "file_path": file_path,
                            "line_number": node.lineno,
                            "severity": "HIGH",
                            "category": "Architecture",
                            "error_code": "ARCH-IMPORT",
                            "message": f"Import boundary violation: '{module_category}' modules cannot import from '{forbidden}'. Found: '{module_name}'",
                            "suggestion": f"Move shared logic to app/core/ or refactor to avoid this dependency.",
                            "suggested_code": "",
                        })

        return issues

    def _check_forbidden_patterns(self, file_path: str, content: str) -> List[Dict]:
        """Check for forbidden code patterns defined in rules."""
        issues = []
        patterns = self.rules.get("forbidden_patterns", [])

        for pattern_def in patterns:
            pattern = pattern_def.get("pattern", "")
            message = pattern_def.get("message", f"Forbidden pattern detected: {pattern}")
            severity = pattern_def.get("severity", "MEDIUM")

            for line_num, line in enumerate(content.split("\n"), 1):
                # Skip comments
                stripped = line.strip()
                if stripped.startswith("#"):
                    continue

                if pattern in line:
                    issues.append({
                        "file_path": file_path,
                        "line_number": line_num,
                        "severity": severity,
                        "category": "Architecture",
                        "error_code": "ARCH-FORBIDDEN",
                        "message": message,
                        "suggestion": "Remove or replace this pattern with an approved alternative.",
                        "suggested_code": "",
                    })

        return issues

    def _detect_module_category(self, file_path: str) -> str:
        """Detect which module category a file belongs to based on path."""
        if "/agents/" in file_path:
            return "agents"
        elif "/core/" in file_path:
            return "core"
        elif "/scheduler/" in file_path:
            return "scheduler"
        elif "/schemas/" in file_path:
            return "schemas"
        return None
