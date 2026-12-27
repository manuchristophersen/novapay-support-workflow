"""Custom CrewAI LLM adapter for any OpenAI-compatible chat completions endpoint."""

import logging
import time
from typing import Any
from urllib.parse import urlparse

import requests
from crewai import BaseLLM
from pydantic import PrivateAttr

from novapay.config import Settings

# CrewAI warns on every call that it estimates token counts for custom LLMs; that is expected here.
logging.getLogger("crewai.llms.base_llm").setLevel(logging.ERROR)

RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3
# CrewAI adds bookkeeping keys to its messages; strict gateways reject unknown keys.
MESSAGE_KEYS = ("role", "content", "name", "tool_calls", "tool_call_id")


class LLMRequestError(RuntimeError):
    """The request failed or the endpoint returned an unexpected response."""


class GatewayLLM(BaseLLM):
    """Sends chat-completion requests over HTTP. One instance is shared by both agents."""

    _settings: Settings = PrivateAttr()

    def __init__(self, settings: Settings):
        super().__init__(model=settings.model, temperature=settings.temperature)
        self._settings = settings

    # Capabilities reported to CrewAI
    def supports_function_calling(self) -> bool:
        """Lets CrewAI offer tools through native function calling."""
        return True

    def supports_stop_words(self) -> bool:
        """GPT-5 models reject the `stop` parameter, so it is never sent."""
        return False

    # Request / response
    def call(
        self,
        messages: str | list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        callbacks: list[Any] | None = None,
        available_functions: dict[str, Any] | None = None,
        from_task: Any | None = None,
        from_agent: Any | None = None,
        response_model: Any | None = None,
    ) -> str | list[dict[str, Any]]:
        """Return the message text, or the tool-call list when the model requests a tool."""
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]
        payload: dict[str, Any] = {
            "model": self._settings.model,
            "messages": [{k: m[k] for k in MESSAGE_KEYS if k in m} for m in messages],
        }
        if self._settings.temperature is not None:
            payload["temperature"] = self._settings.temperature
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        return self._parse(self._post(payload))

    def _headers(self) -> dict[str, str]:
        key = self._settings.api_key
        host = urlparse(self._settings.endpoint_url).hostname or ""
        if host.endswith(".azure-api.net"):  # Azure API Management gateway
            return {"api-key": key, "Ocp-Apim-Subscription-Key": key}
        if host.endswith(".azure.com"):  # Azure OpenAI resource
            return {"api-key": key}
        return {"Authorization": f"Bearer {key}"}

    def _post(self, payload: dict[str, Any]) -> requests.Response:
        """POST with a short retry for transient failures only."""
        for attempt in range(1, MAX_ATTEMPTS + 1):
            last_attempt = attempt == MAX_ATTEMPTS
            try:
                response = requests.post(
                    self._settings.endpoint_url,
                    headers=self._headers(),
                    json=payload,
                    timeout=self._settings.timeout_seconds,
                )
            except (requests.ConnectionError, requests.Timeout) as exc:
                if last_attempt:
                    raise LLMRequestError(
                        f"Could not reach the LLM endpoint ({type(exc).__name__}). "
                        "Check LLM_ENDPOINT_URL and your network."
                    ) from exc
            else:
                if response.ok:
                    return response
                if response.status_code not in RETRY_STATUS or last_attempt:
                    raise LLMRequestError(
                        f"LLM request failed with HTTP {response.status_code}: "
                        f"{response.text[:300]}"
                    )
            time.sleep(2 ** (attempt - 1))
        raise AssertionError("unreachable")

    def _parse(self, response: requests.Response) -> str | list[dict[str, Any]]:
        try:
            body = response.json()
            message = body["choices"][0]["message"]
            tool_calls, content = message.get("tool_calls"), message.get("content")
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise LLMRequestError(
                f"Unexpected response format from the LLM endpoint: {response.text[:300]}"
            ) from exc

        if isinstance(body.get("usage"), dict):
            self._track_token_usage_internal(body["usage"])
        if tool_calls:
            return tool_calls  # CrewAI executes the requested tool
        if isinstance(content, str) and content.strip():
            return content
        raise LLMRequestError("The LLM returned neither text nor a tool call.")
