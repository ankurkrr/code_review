import google.generativeai as genai
import os
from typing import List, Dict

class LLMReviewer:

    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("Missing GEMINI_API_KEY")
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel("gemini-2.5-flash")

    def review_code(self, code: str, file_path: str) -> List[Dict]:
        prompt = f"""
You are a strict senior software architect.
Review the following code. Focus on tracking even small errors. If you find an issue, provide an error code and a suggested code fix.

Return STRICT JSON:
[
  {{
    "line": int,
    "severity": "LOW|MEDIUM|HIGH|CRITICAL",
    "category": "Bug|Security|Performance|Architecture|Style",
    "error_code": "string (e.g., 'ERR-001', 'VAR-UNUSED')",
    "message": "string",
    "suggestion": "string",
    "suggested_code": "string (the exact code to replace with, or empty string)"
  }}
]

Code:
{code}
"""

        try:
            response = self.model.generate_content(prompt)
            return self._safe_parse(response.text)
        except Exception as e:
            raise RuntimeError(f"LLM Review failed: {str(e)}")

    def _safe_parse(self, text: str):
        import json
        import re
        
        # Strip markdown formatting
        clean_text = text.strip()
        if clean_text.startswith("```"):
            clean_text = re.sub(r"^```[a-zA-Z]*\n", "", clean_text)
            clean_text = re.sub(r"```$", "", clean_text).strip()
            
        try:
            return json.loads(clean_text)
        except Exception as e:
            print(f"LLM JSON Parse Error: {e}")
            print(f"Raw LLM Response: {text}")
            return []

    def generate_summary(self, issues: List[Dict]) -> Dict:
        import json
        
        if not issues:
            return {"summary": "No issues were found during the review.", "key_points": []}
            
        # Create a simplified version of issues to fit context window comfortably
        simplified_issues = []
        for i in issues:
            simplified_issues.append(f"[{i.get('severity')}] {i.get('category')} in {i.get('file_path')} (line {i.get('line_number')}): {i.get('message')}")
            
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
            response = self.model.generate_content(prompt)
            result = self._safe_parse(response.text)
            if isinstance(result, dict) and 'summary' in result and 'key_points' in result:
                return result
            # Fallback if LLM returns unexpected structure
            return {"summary": "Failed to parse LLM summary strictly.", "key_points": []}
        except Exception as e:
            print(f"LLM Summary Generation failed: {e}")
            return {"summary": "Summary generation failed.", "key_points": []}