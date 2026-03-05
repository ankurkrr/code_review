"""
LLM Reviewer — AI-powered code review with multi-pass execution
and standards-aware prompting via the LLM Provider abstraction.
"""

import json
import re
import logging
from typing import List, Dict

from app.core.llm_provider import get_provider, BaseLLMProvider
from app.core.standards_engine import StandardsEngine

logger = logging.getLogger(__name__)


class LLMReviewer:

    def __init__(self, provider: BaseLLMProvider = None):
        self.provider = provider or get_provider()
        self.standards_engine = None

        try:
            self.standards_engine = StandardsEngine()
        except Exception as e:
            logger.warning(f"Standards engine not available: {e}")

        logger.info(f"LLMReviewer initialized with provider: {self.provider.get_model_name()}")

    def review_code(self, code: str, file_path: str, multi_pass: int = 1) -> List[Dict]:
        """
        Reviews code using the LLM, optionally with multi-pass execution.
        When multi_pass > 1, runs multiple times and aggregates unique findings.
        """
        if multi_pass > 1:
            return self._multi_pass_review(code, file_path, multi_pass)

        return self._single_review(code, file_path)

    def _single_review(self, code: str, file_path: str) -> List[Dict]:
        """Run a single review pass with a stabilized, high-accuracy prompt."""
        standards_context = ""
        if self.standards_engine:
            standards_context = self.standards_engine.get_standards_summary_for_llm()

        # Number the code lines for precise referencing
        numbered_lines = []
        for i, line in enumerate(code.split("\n"), 1):
            numbered_lines.append(f"{i}: {line}")
        numbered_code = "\n".join(numbered_lines)

        prompt = f"""### ROLE ###
You are a deterministic, conservative code governance auditor. You analyze code for real, verifiable defects only. You never guess, speculate, or hallucinate issues. If you are unsure whether something is an issue, DO NOT report it.

### TASK ###
Analyze the following Python file for concrete code issues. For each real issue, provide a precise line reference, severity, and actionable fix.

### SEVERITY CALIBRATION (follow strictly) ###
- CRITICAL: Will crash in production, data loss, security vulnerability that is directly exploitable (e.g., SQL injection, hardcoded production secret, unhandled null dereference on critical path).
- HIGH: Likely bug under common conditions, significant security weakness, broken error handling that would mask failures.
- MEDIUM: Code smell that increases maintenance burden, minor performance issue, missing validation on user input that isn't directly exploitable.
- LOW: Style inconsistency, naming convention violation, missing docstring, minor readability improvement.

### CONSTRAINTS (follow strictly) ###
1. ONLY report issues where you can point to a specific line number in the code provided.
2. DO NOT report issues about missing files, missing imports for modules not shown, or hypothetical runtime conditions.
3. DO NOT flag standard library imports, third-party imports, or type annotations as issues.
4. DO NOT flag comments, docstrings, or logging statements as issues unless they contain secrets.
5. DO NOT invent line numbers. Every "line" value must correspond to an actual line in the numbered code below.
6. DO NOT repeat the same issue for the same line.
7. If the code has NO real issues, return an empty array: []
8. Maximum 15 issues per file. Prioritize highest severity first.
9. "suggested_code" must be a valid, drop-in replacement for the problematic line(s). If no code fix applies, use an empty string.

{f'''### GOVERNANCE STANDARDS (apply these rules) ###
{standards_context}
''' if standards_context else ''}### OUTPUT FORMAT ###
Return ONLY a valid JSON array. No markdown, no explanation, no preamble. Just the raw JSON array.

Schema:
[
  {{
    "line": <int, must match a line number in the code below>,
    "severity": "<CRITICAL|HIGH|MEDIUM|LOW>",
    "category": "<Bug|Security|Performance|Architecture|Style>",
    "error_code": "<short code, e.g. SEC-001, BUG-NULL, PERF-LOOP, ARCH-IMPORT, STY-NAME>",
    "message": "<1-2 sentence description of the concrete issue>",
    "suggestion": "<1-2 sentence actionable fix>",
    "suggested_code": "<exact replacement code, or empty string>"
  }}
]

### EXAMPLE OUTPUT ###
[
  {{
    "line": 12,
    "severity": "HIGH",
    "category": "Security",
    "error_code": "SEC-001",
    "message": "Hardcoded database password in plaintext. This will be exposed in version control.",
    "suggestion": "Load the password from an environment variable using os.getenv().",
    "suggested_code": "db_password = os.getenv('DB_PASSWORD')"
  }},
  {{
    "line": 35,
    "severity": "MEDIUM",
    "category": "Bug",
    "error_code": "BUG-NONE",
    "message": "result.get('data') may return None, but .items() is called on it without a None check.",
    "suggestion": "Add a fallback: result.get('data', {{}}).items()",
    "suggested_code": "for k, v in result.get('data', {{}}).items():"
  }}
]

### FILE TO REVIEW ###
File: {file_path}

```
{numbered_code}
```"""

        try:
            response_text = self.provider.generate(prompt)
            return self._safe_parse(response_text)
        except Exception as e:
            raise RuntimeError(f"LLM Review failed: {str(e)}")

    def _multi_pass_review(self, code: str, file_path: str, passes: int) -> List[Dict]:
        """
        Run multiple review passes and aggregate unique findings.
        Deduplicates by (line, category, error_code).
        """
        all_findings = []
        seen_keys = set()

        for i in range(passes):
            try:
                findings = self._single_review(code, file_path)
                for finding in findings:
                    key = (
                        finding.get("line", 0),
                        finding.get("category", ""),
                        finding.get("error_code", ""),
                    )
                    if key not in seen_keys:
                        seen_keys.add(key)
                        all_findings.append(finding)
                logger.info(f"Multi-pass {i+1}/{passes}: found {len(findings)} issues ({len(all_findings)} unique total)")
            except Exception as e:
                logger.error(f"Multi-pass {i+1}/{passes} failed: {e}")

        return all_findings

    def generate_summary(self, issues: List[Dict]) -> Dict:
        """Generate a high-level summary of all issues using the LLM."""
        if not issues:
            return {"summary": "No issues were found during the review.", "key_points": []}
            
        # Create a simplified version of issues
        simplified_issues = []
        for i in issues:
            simplified_issues.append(
                f"[{i.get('severity')}] {i.get('category')} in {i.get('file_path')} "
                f"(line {i.get('line_number')}): {i.get('message')}"
            )
            
        issues_text = "\n".join(simplified_issues)
        
        prompt = f"""
        You are a senior software architect reviewing the results of an automated code review.
        Below is a list of issues found in the codebase.
        
        Please provide a concise high-level summary of the overall code quality and risks, and extract 3-5 key points or major themes from these issues.
        
        Return STRICT JSON:
        {{
            "summary": "String, 2-3 sentences max.",
            "key_points": ["String", "String", "String"]
        }}
        
        Issues Found:
        {issues_text}
        """
        
        try:
            response_text = self.provider.generate(prompt)
            result = self._safe_parse(response_text)
            if isinstance(result, dict) and 'summary' in result and 'key_points' in result:
                return result
            return {"summary": "Failed to parse LLM summary strictly.", "key_points": []}
        except Exception as e:
            logger.error(f"LLM Summary Generation failed: {e}")
            return {"summary": "Summary generation failed.", "key_points": []}

    def _safe_parse(self, text: str):
        """Parse LLM response text as JSON, stripping markdown formatting."""
        clean_text = text.strip()
        if clean_text.startswith("```"):
            clean_text = re.sub(r"^```[a-zA-Z]*\n", "", clean_text)
            clean_text = re.sub(r"```$", "", clean_text).strip()
            
        try:
            return json.loads(clean_text)
        except Exception as e:
            logger.warning(f"LLM JSON Parse Error: {e}")
            logger.debug(f"Raw LLM Response: {text[:500]}")
            return []