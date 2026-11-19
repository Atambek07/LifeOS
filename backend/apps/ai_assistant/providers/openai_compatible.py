"""OpenAI-compatible chat providers: OpenRouter (cloud) and Ollama (local) (SDD §9.2).

Both expose `POST {base_url}/chat/completions` with function calling, so a single manual
tool loop serves them. As with Anthropic, every tool call goes through the orchestrator,
which enforces consent and records what data was shared. Only the stdlib is used here, so
switching provider needs no new dependency in the image.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from django.conf import settings

from apps.ai_assistant.providers.base import AIUnavailable, RunResult, ToolHandler, ToolSpec

MAX_TOKENS = 8_000


def _system_text(system: list[dict[str, Any]]) -> str:
    return "\n\n".join(str(block.get("text", "")) for block in system if block.get("text"))


def _tool_args(raw: Any) -> dict[str, Any]:
    """Local servers differ: arguments arrive as a JSON string or as an object."""
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


class OpenAICompatibleProvider:
    name = "openai-compatible"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str = "",
        model: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.extra_headers = extra_headers or {}

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        headers = {"Content-Type": "application/json", **self.extra_headers}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = urllib.request.Request(  # noqa: S310 - base URL comes from settings, not user input
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(  # noqa: S310 - same as above
                request, timeout=settings.AI_TIMEOUT_S
            ) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise AIUnavailable("authentication") from exc
            if exc.code == 429:
                raise AIUnavailable("rate_limited") from exc
            if exc.code >= 500:
                raise AIUnavailable("server") from exc
            raise AIUnavailable(f"http_{exc.code}") from exc
        except TimeoutError as exc:
            raise AIUnavailable("timeout") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise AIUnavailable("timeout") from exc
            raise AIUnavailable("connection") from exc
        except (ValueError, UnicodeDecodeError) as exc:
            raise AIUnavailable("invalid_response") from exc

    def run(
        self,
        *,
        system: list[dict[str, Any]],
        messages: list[dict[str, Any]],
        tools: list[ToolSpec],
        handle_tool: ToolHandler,
        max_iterations: int,
    ) -> RunResult:
        tool_defs = [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.input_schema,
                },
            }
            for tool in tools
        ]
        convo: list[dict[str, Any]] = [{"role": "system", "content": _system_text(system)}]
        convo.extend({"role": m["role"], "content": m["content"]} for m in messages)
        result = RunResult(text="", model=self.model)
        texts: list[str] = []

        for iteration in range(max_iterations + 1):
            last = iteration == max_iterations
            payload: dict[str, Any] = {
                "model": self.model,
                "messages": convo,
                "max_tokens": MAX_TOKENS,
            }
            if tool_defs and not last:
                payload["tools"] = tool_defs
                payload["tool_choice"] = "auto"
            data = self._post(payload)

            try:
                choice = data["choices"][0]
                message = choice["message"]
            except (KeyError, IndexError, TypeError) as exc:
                raise AIUnavailable("invalid_response") from exc

            usage = data.get("usage") or {}
            result.input_tokens += int(usage.get("prompt_tokens") or 0)
            result.output_tokens += int(usage.get("completion_tokens") or 0)
            result.model = data.get("model") or self.model
            result.stop_reason = choice.get("finish_reason") or "stop"
            if message.get("content"):
                texts.append(str(message["content"]))

            tool_calls = message.get("tool_calls") or []
            if last or not tool_calls:
                break

            convo.append(
                {
                    "role": "assistant",
                    "content": message.get("content") or "",
                    "tool_calls": tool_calls,
                }
            )
            for call in tool_calls:
                function = call.get("function") or {}
                outcome = handle_tool(str(function.get("name", "")), _tool_args(function.get("arguments")))
                result.tool_calls += 1
                convo.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.get("id") or function.get("name") or "call",
                        "content": outcome.content,
                    }
                )

        result.text = "\n\n".join(t for t in texts if t.strip())
        return result
