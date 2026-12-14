"""Groq provider (fallback, free tier, JSON mode).

The model name comes from GROQ_MODEL and is never hard-coded.
"""

from __future__ import annotations

import json
from typing import Any

from backend.shared.llm.base import (
    TRANSIENT_STATUS,
    LLMProvider,
    LLMRequest,
    ProviderUnavailable,
    TransientError,
    load_prompt,
    render,
)


class GroqProvider(LLMProvider):
    name = "groq"

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_seconds: float = 60.0,
        reasoning_effort: str = "",
    ) -> None:
        self._api_key = api_key
        self.model = model
        self._timeout = timeout_seconds
        # Sent only when set: models without reasoning reject the parameter.
        self._extra: dict[str, Any] = (
            {"reasoning_effort": reasoning_effort} if reasoning_effort else {}
        )
        self._client: Any = None

    def is_configured(self) -> bool:
        return bool(self._api_key and self.model)

    def _get_client(self) -> Any:
        if self._client is None:
            from groq import Groq

            # SDK retries off: the chain owns back-off and fallback.
            self._client = Groq(api_key=self._api_key, timeout=self._timeout, max_retries=0)
        return self._client

    def generate(self, request: LLMRequest) -> str:
        import groq

        # JSON mode guarantees valid JSON, not the shape, so the schema goes in the system prompt.
        # The chain still validates the result with Pydantic.
        schema_note = render(
            load_prompt("json_instruction").text, schema=json.dumps(request.json_schema)
        )
        try:
            response = self._get_client().chat.completions.create(
                model=self.model,
                temperature=request.temperature,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": f"{request.system}\n\n{schema_note}"},
                    {"role": "user", "content": request.prompt},
                ],
                **self._extra,
            )
        except (groq.APITimeoutError, groq.APIConnectionError) as exc:
            raise TransientError(f"groq network/timeout: {exc}") from exc
        except groq.APIStatusError as exc:
            message = f"groq {exc.status_code}: {exc.message}"
            if exc.status_code in TRANSIENT_STATUS:
                raise TransientError(message, status=exc.status_code) from exc
            raise ProviderUnavailable(message) from exc
        content: str | None = response.choices[0].message.content
        return content or ""
