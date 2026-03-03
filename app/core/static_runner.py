import subprocess
import sys
from typing import List, Dict
import json

class StaticAnalyzer:
    def __init__(self):
        pass

    def run_flake8(self, file_path: str) -> dict:
        """
        Runs flake8 on a given file and returns the JSON output.
        """
        cmd = [sys.executable, "-m", "flake8", "--format=json", file_path]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if not result.stdout.strip():
                return {}
            try:
                return json.loads(result.stdout)
            except json.JSONDecodeError:
                print(f"Flake8 JSON Parse Error on {file_path}. STDOUT: {result.stdout[:200]} STDERR: {result.stderr[:200]}")
                return {}
        except Exception as e:
            raise RuntimeError(f"Flake8 failed to execute: {e}")

    def run_bandit(self, file_path: str) -> list:
        """
        Runs bandit on a given file and returns the JSON output.
        """
        cmd = [sys.executable, "-m", "bandit", "-f", "json", "-q", file_path]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if not result.stdout.strip():
                return []
            try:
                parsed = json.loads(result.stdout)
                return parsed.get("results", [])
            except json.JSONDecodeError:
                print(f"Bandit JSON Parse Error on {file_path}. STDOUT: {result.stdout[:200]} STDERR: {result.stderr[:200]}")
                return []
        except Exception as e:
            raise RuntimeError(f"Bandit failed to execute: {e}")