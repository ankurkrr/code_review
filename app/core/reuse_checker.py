"""
Code Reuse Checker — Detects when developers reinvent existing internal libraries.
Uses pattern matching against the approved_libraries.yaml registry.
"""

import os
import re
import logging
from typing import List, Dict

import yaml

logger = logging.getLogger(__name__)

APPROVED_LIBS_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "standards", "approved_libraries.yaml")


class ReuseChecker:
    """Detects code that duplicates approved internal components."""

    def __init__(self, libs_path: str = None):
        self.libs_path = libs_path or APPROVED_LIBS_PATH
        self.registry = self._load_registry()

    def _load_registry(self) -> dict:
        """Load approved libraries registry from YAML."""
        try:
            resolved = os.path.abspath(self.libs_path)
            with open(resolved, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f) or {}
                return data.get("approved_components", {})
        except FileNotFoundError:
            logger.warning(f"Approved libraries file not found: {self.libs_path}")
            return {}
        except Exception as e:
            logger.error(f"Failed to load approved libraries: {e}")
            return {}

    def check_file(self, file_path: str, file_content: str = None) -> List[Dict]:
        """
        Check a file for patterns that duplicate approved internal components.
        Returns normalized issue dicts.
        """
        issues = []

        if not self.registry:
            return issues

        if file_content is None:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    file_content = f.read()
            except Exception as e:
                logger.error(f"Cannot read {file_path}: {e}")
                return issues

        normalized_path = file_path.replace("\\", "/")

        for component_name, component_info in self.registry.items():
            # Skip if this file is in the exclude list
            exclude_files = component_info.get("exclude_files", [])
            if any(exc in normalized_path for exc in exclude_files):
                continue

            patterns = component_info.get("patterns_to_detect", [])
            suggestion = component_info.get("suggestion", f"Use approved component: {component_info.get('module', '')}")
            module = component_info.get("module", "")

            for pattern in patterns:
                for line_num, line in enumerate(file_content.split("\n"), 1):
                    stripped = line.strip()
                    # Skip comments and import lines
                    if stripped.startswith("#") or stripped.startswith("from ") or stripped.startswith("import "):
                        continue

                    if re.search(re.escape(pattern), line):
                        issues.append({
                            "file_path": file_path,
                            "line_number": line_num,
                            "severity": "MEDIUM",
                            "category": "Architecture",
                            "error_code": "REUSE-REINVENT",
                            "message": f"Possible reinvention detected: '{pattern}' found. Approved component exists: '{module}'",
                            "suggestion": suggestion,
                            "suggested_code": "",
                        })

        return issues
