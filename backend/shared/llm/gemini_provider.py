"""Gemini provider (primary, free tier). Model name comes from GEMINI_MODEL, never hard-coded."""

from __future__ import annotations

from typing import Any

import httpx

from backend.shared.llm.base import (
    TRANSIENT_STATUS,
    LLMProvider,
    LLMRequest,
    ProviderUnavailable,
    TransientError,
)


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout_seconds: float = 60.0) -> None:
        self._api_key = api_key
        self.model = model
        self._timeout_ms = int(timeout_seconds * 1000)
        self._client: Any = None

    def is_configured(self) -> bool:
        return bool(self._api_key and self.model)

    def _get_client(self) -> Any:
        if self._client is None:
            from google import genai
            from google.genai import types

            # SDK retries off: the chain owns back-off and fallback.
            self._client = genai.Client(
                api_key=self._api_key,
                http_options=types.HttpOptions(
                    timeout=self._timeout_ms, retry_options=types.HttpRetryOptions(attempts=1)
                ),
            )
        return self._client

    def generate(self, request: LLMRequest) -> str:
        from google.genai import errors, types

        config = types.GenerateContentConfig(
            system_instruction=request.system,
            temperature=request.temperature,
            response_mime_type="application/json",
            response_json_schema=request.json_schema,
        )
        try:
            response = self._get_client().models.generate_content(
                model=self.model, contents=request.prompt, config=config
            )
        except errors.APIError as exc:
            message = f"gemini {exc.code}: {exc.message}"
            if exc.code in TRANSIENT_STATUS:
                raise TransientError(message, status=exc.code) from exc
            raise ProviderUnavailable(message) from exc
        except httpx.TimeoutException as exc:
            raise TransientError(f"gemini timeout: {exc}") from exc
        except httpx.TransportError as exc:
            raise TransientError(f"gemini network error: {exc}") from exc
        text: str | None = response.text
        return text or ""
