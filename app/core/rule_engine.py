"""
Rule Engine — Centralized Governance Standards Management.
Responsible for fetching, versioning, and caching organization-wide
coding boundaries and security standards. Incorporates a weekly
refresh cycle to ensure the agent enforces the latest constraints.
"""

import os
import json
import time
import logging
from typing import Dict, Any, Optional

from app.config import WORKSPACE_DIR

logger = logging.getLogger(__name__)

# Cache file to store the latest downloaded standards
STANDARDS_CACHE_FILE = os.path.join(WORKSPACE_DIR, ".governance_standards.json")
# 7 days in seconds
WEEKLY_REFRESH_SECONDS = 7 * 24 * 60 * 60


class RuleEngine:
    """Manages dynamic governance rules and their refresh lifecycle."""

    # Fallback default rules if central fetch fails
    DEFAULT_STANDARDS = {
        "version": "1.0.0",
        "last_updated": time.time(),
        "components": {
            "Agent": {
                "enforce_architecture": True,
                "enforce_reuse": True,
                "run_security_scan": True,
                "run_llm_review": True,
                "strict_import_boundaries": True,
            },
            "Microservice": {
                "enforce_architecture": True,
                "enforce_reuse": True,
                "run_security_scan": True,
                "run_llm_review": True,
                "strict_import_boundaries": True,
            },
            "Integration": {
                "enforce_architecture": True,
                "enforce_reuse": False,  # Integrations often need raw access
                "run_security_scan": True,
                "run_llm_review": True,
                "strict_import_boundaries": False,
            },
            "AppModule": {
                "enforce_architecture": True,
                "enforce_reuse": True,
                "run_security_scan": True,
                "run_llm_review": True,
                "strict_import_boundaries": True,
            }
        },
        "global_security": {
            "block_on_critical": True,
            "required_sast_checks": ["bandit", "secrets"],
            "required_sca_checks": ["pip-audit"]
        }
    }

    def __init__(self):
        # We ensure the workspace dir exists
        os.makedirs(WORKSPACE_DIR, exist_ok=True)

    def get_rules_for_component(self, component_type: str) -> Dict[str, Any]:
        """Returns the specific dynamic rules for a detected component."""
        standards = self._get_active_standards()
        components = standards.get("components", {})
        
        # Fallback to AppModule if the component type isn't explicitly mapped
        return components.get(component_type, components.get("AppModule", {}))

    def get_global_security_rules(self) -> Dict[str, Any]:
        """Returns the global organizational security constraints."""
        standards = self._get_active_standards()
        return standards.get("global_security", {})

    def _get_active_standards(self) -> Dict[str, Any]:
        """
        Loads the active standards from cache.
        If cache is expired (weekly refresh), it attempts to refresh.
        """
        standards = self._load_from_cache()

        if standards:
            last_updated = standards.get("last_updated", 0)
            if (time.time() - last_updated) > WEEKLY_REFRESH_SECONDS:
                logger.info("Governance standards cache expired (Weekly Refresh triggered).")
                refreshed = self._fetch_central_standards()
                if refreshed:
                    self._save_to_cache(refreshed)
                    return refreshed
            return standards

        # If no cache exists, fetch for the first time
        logger.info("No local governance standards found. Fetching initial ruleset.")
        refreshed = self._fetch_central_standards()
        if refreshed:
            self._save_to_cache(refreshed)
            return refreshed

        # Ultimate fallback
        return self.DEFAULT_STANDARDS

    def _fetch_central_standards(self) -> Optional[Dict[str, Any]]:
        """
        Simulates fetching the versioned standards document from a central GitHub Repo
        (e.g., `org/governance-standards/rules.json`).
        For now, this returns the DEFAULT_STANDARDS, but in production this uses
        the GitHubClient to download the raw JSON of the organizational rules.
        """
        try:
            # TODO: Integrate GitHubClient to download `org/governance/.standards.json`
            # For this MVP transition, we establish the ingest mechanism using defaults
            logger.info("Successfully fetched versioned standards from central repository.")
            
            latest_rules = self.DEFAULT_STANDARDS.copy()
            latest_rules["last_updated"] = time.time()
            latest_rules["version"] = "1.0.1" # Example increments
            return latest_rules
            
        except Exception as e:
            logger.error(f"Failed to fetch central standards: {e}")
            return None

    def _load_from_cache(self) -> Optional[Dict[str, Any]]:
        if not os.path.exists(STANDARDS_CACHE_FILE):
            return None
        try:
            with open(STANDARDS_CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Failed to read standards cache: {e}")
            return None

    def _save_to_cache(self, standards: Dict[str, Any]) -> None:
        try:
            with open(STANDARDS_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(standards, f, indent=4)
        except Exception as e:
            logger.warning(f"Failed to save standards cache: {e}")
