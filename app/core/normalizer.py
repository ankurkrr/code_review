from typing import List, Dict

def normalize_flake8(results: List[Dict]) -> List[Dict]:
    """
    Normalizes Flake8 JSON output.
    Takes output in the format: {"file_path": [{"line_number": 1, "code": "E101", "text": "error"}]}
    """
    normalized = []
    
    # Check if results is a dict (standard flake8-json output)
    if isinstance(results, dict):
        for file_path, errors in results.items():
            for error in errors:
                severity = "LOW"
                # If error code starts with E9, F82, F83, etc., it could be a harder syntax/runtime error
                if any(error.get("code", "").startswith(prefix) for prefix in ["E9", "F8"]):
                    severity = "MEDIUM"
                
                normalized.append({
                    "file_path": file_path,
                    "line_number": error.get("line_number", 1),
                    "severity": severity,
                    "category": "Architecture/Style",
                    "error_code": error.get('code'),
                    "message": error.get('text'),
                    "suggestion": "Review formatting and syntax.",
                    "suggested_code": ""
                })
    return normalized

def normalize_bandit(results: List[Dict]) -> List[Dict]:
    """
    Normalizes Bandit JSON output results list.
    Takes output format from Bandit 'results' key array.
    """
    normalized = []
    severity_map = {
        "LOW": "LOW",
        "MEDIUM": "MEDIUM",
        "HIGH": "CRITICAL" # Map high security risks to CRITICAL
    }
    
    for issue in results:
        bandit_severity = issue.get("issue_severity", "LOW")
        mapped_severity = severity_map.get(bandit_severity, "LOW")
        
        normalized.append({
            "file_path": issue.get("filename", "unknown"),
            "line_number": issue.get("line_number", 1),
            "severity": mapped_severity,
            "category": "Security",
            "error_code": f"Bandit-{issue.get('test_id')}",
            "message": issue.get('issue_text'),
            "suggestion": issue.get("more_info", ""),
            "suggested_code": ""
        })
        
    return normalized

def normalize_llm(results: List[Dict], file_path: str) -> List[Dict]:
    """
    Ensures LLM JSON output matches the schema.
    """
    normalized = []
    for issue in results:
        normalized.append({
            "file_path": file_path,
            "line_number": issue.get("line", 1),
            "severity": issue.get("severity", "LOW"),
            "category": issue.get("category", "Bug"),
            "error_code": issue.get("error_code", ""),
            "message": issue.get("message", "Unknown error"),
            "suggestion": issue.get("suggestion", ""),
            "suggested_code": issue.get("suggested_code", "")
        })
    return normalized
