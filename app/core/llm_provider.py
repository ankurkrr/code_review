"""
LLM Provider — Abstract base for swappable LLM providers (Gemini, Claude).
Supports factory-based provider selection via config.
"""

import os
import logging
from abc import ABC, abstractmethod
from typing import List, Dict

logger = logging.getLogger(__name__)


class BaseLLMProvider(ABC):
    """Abstract base class for LLM providers."""

    @abstractmethod
    def generate(self, prompt: str) -> str:
        """Send a prompt and return the raw text response."""
        pass

    @abstractmethod
    def get_model_name(self) -> str:
        """Return the model name being used."""
        pass


class GeminiProvider(BaseLLMProvider):
    """Google Gemini LLM provider."""

    def __init__(self):
        import google.generativeai as genai
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("Missing GEMINI_API_KEY")
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel("gemini-2.5-flash")
        logger.info("GeminiProvider initialized with gemini-2.5-flash")

    def generate(self, prompt: str) -> str:
        response = self.model.generate_content(prompt)
        return response.text

    def get_model_name(self) -> str:
        return "gemini-2.5-flash"


class ClaudeProvider(BaseLLMProvider):
    """Anthropic Claude LLM provider (stub for future migration)."""

    def __init__(self):
        try:
            import anthropic
            api_key = os.getenv("ANTHROPIC_API_KEY")
            if not api_key:
                raise ValueError("Missing ANTHROPIC_API_KEY")
            self.client = anthropic.Anthropic(api_key=api_key)
            self.model_name = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514")
            logger.info(f"ClaudeProvider initialized with {self.model_name}")
        except ImportError:
            raise ValueError("anthropic package not installed. Run: pip install anthropic")

    def generate(self, prompt: str) -> str:
        message = self.client.messages.create(
            model=self.model_name,
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt}],
        )
        return message.content[0].text

    def get_model_name(self) -> str:
        return self.model_name


# --- Factory ---
PROVIDERS = {
    "gemini": GeminiProvider,
    "claude": ClaudeProvider,
}


def get_provider(name: str = None) -> BaseLLMProvider:
    """
    Factory function to get an LLM provider by name.
    Defaults to LLM_PROVIDER env var, then falls back to 'gemini'.
    """
    provider_name = name or os.getenv("LLM_PROVIDER", "gemini")
    provider_name = provider_name.lower()

    if provider_name not in PROVIDERS:
        logger.warning(f"Unknown provider '{provider_name}'. Falling back to 'gemini'.")
        provider_name = "gemini"

    return PROVIDERS[provider_name]()
