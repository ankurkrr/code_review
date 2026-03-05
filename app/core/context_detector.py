"""
Context Detector — Detects the component type of a file
(Agent, Microservice, Integration, AppModule) to apply
appropriate rule sets.
"""

import os
import re
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Component type constants
AGENT = "Agent"
MICROSERVICE = "Microservice"
INTEGRATION = "Integration"
APP_MODULE = "AppModule"


class ContextDetector:
    """Detects the component type of a code file for contextual rule application."""

    # Directory-based heuristics
    DIRECTORY_MAPPING = {
        "/agents/": AGENT,
        "/routers/": MICROSERVICE,
        "/api/": MICROSERVICE,
        "/integrations/": INTEGRATION,
        "/connectors/": INTEGRATION,
        "/core/": APP_MODULE,
        "/scheduler/": APP_MODULE,
        "/schemas/": APP_MODULE,
    }

    # Content-based heuristics (class patterns)
    CONTENT_PATTERNS = {
        AGENT: [
            r"class\s+\w*Agent\w*",
            r"class\s+\w*Bot\w*",
            r"def\s+run_review",
            r"def\s+review_",
        ],
        MICROSERVICE: [
            r"@app\.(get|post|put|delete|patch)",
            r"@router\.(get|post|put|delete|patch)",
            r"FastAPI\(",
            r"APIRouter\(",
        ],
        INTEGRATION: [
            r"class\s+\w*Client\w*",
            r"class\s+\w*Connector\w*",
            r"requests\.(get|post|put)",
            r"httpx\.",
        ],
    }

    def detect(self, file_path: str, file_content: str = None) -> str:
        """
        Detect the component type of a file.
        Uses directory structure first, then falls back to content analysis.
        Returns one of: Agent, Microservice, Integration, AppModule
        """
        normalized = file_path.replace("\\", "/")

        # 1. Directory-based detection (fastest)
        for pattern, component_type in self.DIRECTORY_MAPPING.items():
            if pattern in normalized:
                return component_type

        # 2. Content-based detection (fallback)
        if file_content is None:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    file_content = f.read()
            except Exception:
                return APP_MODULE

        for component_type, patterns in self.CONTENT_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, file_content):
                    return component_type

        # 3. Default
        return APP_MODULE

    def get_applicable_rules(self, component_type: str) -> dict:
        """
        Returns metadata about which rule sets apply to a given component type.
        This is used by the ReviewAgent to adjust scanning behavior.
        """
        rule_config = {
            AGENT: {
                "enforce_architecture": True,
                "enforce_reuse": True,
                "run_security_scan": True,
                "run_llm_review": True,
                "strict_import_boundaries": True,
            },
            MICROSERVICE: {
                "enforce_architecture": True,
                "enforce_reuse": True,
                "run_security_scan": True,
                "run_llm_review": True,
                "strict_import_boundaries": True,
            },
            INTEGRATION: {
                "enforce_architecture": True,
                "enforce_reuse": False,  # Integrations may need raw HTTP
                "run_security_scan": True,
                "run_llm_review": True,
                "strict_import_boundaries": False,
            },
            APP_MODULE: {
                "enforce_architecture": True,
                "enforce_reuse": True,
                "run_security_scan": True,
                "run_llm_review": True,
                "strict_import_boundaries": True,
            },
        }
        return rule_config.get(component_type, rule_config[APP_MODULE])
