from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

from app.services.llm_client import ask_ai


class LLMProvider(ABC):
    """Strategy interface for swapping LLM implementations cleanly."""

    @abstractmethod
    async def generate_json(
        self, system_prompt: str, payload: Any, fallback: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Generate structured JSON from the configured LLM."""


class OpenAICompatibleLLMProvider(LLMProvider):
    async def generate_json(
        self, system_prompt: str, payload: Any, fallback: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        data = payload if isinstance(payload, dict) else {"prompt": str(payload)}
        return await ask_ai(system_prompt, data, fallback or {})


class MockLLMProvider(LLMProvider):
    """Deterministic Strategy used in unit tests and offline mode."""

    def __init__(self, response: Optional[Dict[str, Any]] = None):
        self._response = response or {}

    async def generate_json(
        self, system_prompt: str, payload: Any, fallback: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        return self._response


def get_llm_provider() -> LLMProvider:
    return OpenAICompatibleLLMProvider()
