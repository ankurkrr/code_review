from app.core.normalizer import normalize_flake8, normalize_bandit

def test_normalize_flake8():
    mock_input = {
        "test.py": [
            {"line_number": 10, "code": "E901", "text": "SyntaxError"},
            {"line_number": 12, "code": "W291", "text": "trailing whitespace"}
        ]
    }
    
    result = normalize_flake8(mock_input)
    assert len(result) == 2
    
    # E901 should be MEDIUM severity
    assert result[0]["severity"] == "MEDIUM"
    assert result[0]["category"] == "Architecture/Style"
    
    # W291 should be LOW
    assert result[1]["severity"] == "LOW"

def test_normalize_bandit():
    mock_input = [
        {
            "filename": "auth.py",
            "line_number": 42,
            "issue_severity": "HIGH",
            "test_id": "B105",
            "issue_text": "Hardcoded password",
            "more_info": "https://docs..."
        },
        {
            "filename": "helper.py",
            "line_number": 2,
            "issue_severity": "LOW",
            "test_id": "B404",
            "issue_text": "Import subprocess",
            "more_info": ""
        }
    ]
    
    result = normalize_bandit(mock_input)
    assert len(result) == 2
    
    # High Bandit should map to CRITICAL
    assert result[0]["severity"] == "CRITICAL"
    assert result[0]["category"] == "Security"
    
    # Low Bandit should stay LOW
    assert result[1]["severity"] == "LOW"
