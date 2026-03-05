"""
Standards Engine — Loads and manages versioned coding/security standards.
Provides them to the LLM reviewer and other checkers.
"""

import os
import logging
from typing import Dict, List, Optional

import yaml

logger = logging.getLogger(__name__)

STANDARDS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "standards")


class StandardsEngine:
    """Loads, caches, and serves versioned governance standards."""

    def __init__(self, standards_dir: str = None):
        self.standards_dir = os.path.abspath(standards_dir or STANDARDS_DIR)
        self._cache: Dict[str, dict] = {}
        self._manifest: dict = {}
        self.load_standards()

    def load_standards(self):
        """Load all standards from the manifest."""
        manifest_path = os.path.join(self.standards_dir, "standards_manifest.yaml")

        try:
            with open(manifest_path, 'r', encoding='utf-8') as f:
                self._manifest = yaml.safe_load(f) or {}
        except FileNotFoundError:
            logger.warning(f"Standards manifest not found: {manifest_path}")
            return
        except Exception as e:
            logger.error(f"Failed to load standards manifest: {e}")
            return

        # Load each standard file referenced in the manifest
        standards = self._manifest.get("standards", {})
        for name, info in standards.items():
            if info.get("status") != "active":
                continue

            file_name = info.get("file", "")
            file_path = os.path.join(self.standards_dir, file_name)

            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    self._cache[name] = yaml.safe_load(f) or {}
                logger.info(f"Loaded standard: {name} v{info.get('version', '?')} from {file_name}")
            except FileNotFoundError:
                logger.warning(f"Standard file not found: {file_path}")
            except Exception as e:
                logger.error(f"Failed to load standard '{name}': {e}")

    def refresh(self):
        """Refresh all standards from disk (for weekly refresh cycle)."""
        self._cache.clear()
        self.load_standards()
        logger.info("Standards refreshed.")

    def get_standard(self, name: str) -> dict:
        """Get a specific standard by name."""
        return self._cache.get(name, {})

    def get_coding_standards(self) -> dict:
        """Get the active coding standards."""
        return self._cache.get("coding", {})

    def get_security_standards(self) -> dict:
        """Get the active security standards."""
        return self._cache.get("security", {})

    def get_architecture_rules(self) -> dict:
        """Get the active architecture rules."""
        return self._cache.get("architecture", {})

    def get_all_active_standards(self) -> Dict[str, dict]:
        """Get all active standards."""
        return dict(self._cache)

    def get_standards_version(self) -> dict:
        """Returns version info for all loaded standards."""
        versions = {}
        standards = self._manifest.get("standards", {})
        for name, info in standards.items():
            versions[name] = {
                "version": info.get("version", "unknown"),
                "status": info.get("status", "unknown"),
            }
        return versions

    def get_standards_summary_for_llm(self) -> str:
        """
        Returns a compact text summary of all active standards,
        suitable for injection into LLM prompts.
        """
        lines = ["### Active Governance Standards ###", ""]

        # Coding standards
        coding = self.get_coding_standards()
        if coding:
            lines.append("**Coding Standards:**")
            naming = coding.get("naming", {})
            for item, rule in naming.items():
                lines.append(f"- {item}: {rule.get('description', '')}")
            complexity = coding.get("complexity", {})
            if complexity:
                lines.append(f"- Max function length: {complexity.get('max_function_length', 'N/A')} lines")
                lines.append(f"- Max file length: {complexity.get('max_file_length', 'N/A')} lines")
                lines.append(f"- Max cyclomatic complexity: {complexity.get('max_cyclomatic_complexity', 'N/A')}")
            lines.append("")

        # Security standards
        security = self.get_security_standards()
        if security:
            lines.append("**Security Standards:**")
            for category in ["secrets", "input_validation", "dependencies"]:
                rules = security.get(category, [])
                for rule in rules:
                    lines.append(f"- [{rule.get('severity', 'N/A')}] {rule.get('rule', '')}: {rule.get('description', '')}")
            lines.append("")

        return "\n".join(lines)
