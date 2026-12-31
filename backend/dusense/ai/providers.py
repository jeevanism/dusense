"""Provider-agnostic LLM adapters: disabled | ollama (local) | openai_compatible (approved)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import httpx

from dusense.core.config import Settings


class LLMDisabledError(RuntimeError):
    """Raised when DUSENSE_LLM_PROVIDER=disabled."""


class LLMProviderError(RuntimeError):
    """Raised when the configured LLM endpoint fails or returns invalid data."""


class LLMProvider(ABC):
    provider_name: str
    privacy_mode: str  # "disabled" | "local" | "approved_external"
    model_name: str

    @abstractmethod
    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        """Send catalog-only system prompt + user question; return raw JSON text."""

    def status_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "privacy_mode": self.privacy_mode,
            "model_name": self.model_name,
            "enabled": self.provider_name != "disabled",
        }


class DisabledLLMProvider(LLMProvider):
    provider_name = "disabled"
    privacy_mode = "disabled"
    model_name = ""

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        raise LLMDisabledError(
            "AI assistant is disabled (DUSENSE_LLM_PROVIDER=disabled). "
            "Configure Ollama or a company-approved OpenAI-compatible gateway to enable Ask DuSense."
        )


class OllamaProvider(LLMProvider):
    """Local self-hosted Ollama adapter — zero data leaves local infrastructure."""

    provider_name = "ollama"
    privacy_mode = "local"

    def __init__(self, base_url: str, model_name: str, timeout_s: float = 45.0) -> None:
        self._base_url = base_url.rstrip("/")
        self.model_name = model_name or "qwen2.5:7b"
        self._timeout_s = timeout_s

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        try:
            with httpx.Client(timeout=self._timeout_s) as client:
                res = client.post(
                    f"{self._base_url}/api/chat",
                    json={
                        "model": self.model_name,
                        "stream": False,
                        "format": "json",
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                res.raise_for_status()
                body = res.json()
                return str(body["message"]["content"])
        except Exception as exc:
            raise LLMProviderError(f"Ollama request failed: {exc}") from exc


class OpenAICompatibleProvider(LLMProvider):
    """Company-approved OpenAI-compatible endpoint (e.g., vLLM, LiteLLM, Azure OpenAI)."""

    provider_name = "openai_compatible"
    privacy_mode = "approved_external"

    def __init__(
        self, base_url: str, model_name: str, api_key: str, timeout_s: float = 45.0
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self.model_name = model_name
        self._api_key = api_key
        self._timeout_s = timeout_s

    def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        if not self._base_url or not self.model_name:
            raise LLMProviderError(
                "Approved gateway requires DUSENSE_LLM_BASE_URL and DUSENSE_LLM_MODEL."
            )
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        try:
            with httpx.Client(timeout=self._timeout_s) as client:
                res = client.post(
                    f"{self._base_url}/chat/completions",
                    headers=headers,
                    json={
                        "model": self.model_name,
                        "temperature": 0,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                res.raise_for_status()
                body = res.json()
                return str(body["choices"][0]["message"]["content"])
        except Exception as exc:
            raise LLMProviderError(f"Approved LLM gateway request failed: {exc}") from exc


def build_llm_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "ollama":
        return OllamaProvider(settings.llm_base_url, settings.llm_model)
    if settings.llm_provider == "openai_compatible":
        return OpenAICompatibleProvider(
            settings.llm_base_url, settings.llm_model, settings.llm_api_key
        )
    return DisabledLLMProvider()
