# ruff: noqa: RUF001 - Russian sample answer
"""OpenAI-compatible provider (OpenRouter / Ollama): message and tool-loop mapping."""

from __future__ import annotations

from apps.ai_assistant.providers.base import ToolOutcome, ToolSpec
from apps.ai_assistant.providers.openai_compatible import OpenAICompatibleProvider, _tool_args


def test_argument_shapes():
    assert _tool_args('{"day": "2026-01-01"}') == {"day": "2026-01-01"}
    assert _tool_args({"day": "2026-01-01"}) == {"day": "2026-01-01"}
    assert _tool_args("not json") == {}
    assert _tool_args(None) == {}


def test_tool_loop_and_token_accounting(monkeypatch):
    provider = OpenAICompatibleProvider(base_url="http://example.test/v1", api_key="k", model="m")
    responses = [
        {
            "model": "m-1",
            "usage": {"prompt_tokens": 10, "completion_tokens": 2},
            "choices": [
                {
                    "finish_reason": "tool_calls",
                    "message": {
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call-1",
                                "function": {"name": "get_free_time", "arguments": '{"day": "2026-01-01"}'},
                            }
                        ],
                    },
                }
            ],
        },
        {
            "model": "m-1",
            "usage": {"prompt_tokens": 5, "completion_tokens": 3},
            "choices": [{"finish_reason": "stop", "message": {"content": "Свободно с 14:00."}}],
        },
    ]
    payloads = []

    def fake_post(payload):
        payloads.append(payload)
        return responses.pop(0)

    monkeypatch.setattr(provider, "_post", fake_post)
    seen: list[tuple[str, dict]] = []
    result = provider.run(
        system=[{"type": "text", "text": "You are LifeOS."}, {"type": "text", "text": "Context."}],
        messages=[{"role": "user", "content": "Когда я свободен?"}],
        tools=[ToolSpec("get_free_time", "Free time", {"type": "object", "properties": {}})],
        handle_tool=lambda name, args: seen.append((name, args)) or ToolOutcome("14:00-18:00"),
        max_iterations=3,
    )

    assert seen == [("get_free_time", {"day": "2026-01-01"})]
    assert result.text == "Свободно с 14:00."
    assert result.tool_calls == 1
    assert (result.input_tokens, result.output_tokens) == (15, 5)
    assert result.model == "m-1"
    # The system blocks are flattened into one system message, tool results come back as role=tool.
    assert payloads[0]["messages"][0] == {"role": "system", "content": "You are LifeOS.\n\nContext."}
    assert payloads[1]["messages"][-1]["role"] == "tool"


def test_tools_are_disabled_on_the_final_iteration(monkeypatch):
    provider = OpenAICompatibleProvider(base_url="http://example.test/v1", model="m")
    payloads = []

    def fake_post(payload):
        payloads.append(payload)
        return {
            "choices": [
                {
                    "finish_reason": "tool_calls",
                    "message": {
                        "content": None,
                        "tool_calls": [{"id": "c", "function": {"name": "t", "arguments": "{}"}}],
                    },
                }
            ]
        }

    monkeypatch.setattr(provider, "_post", fake_post)
    result = provider.run(
        system=[{"type": "text", "text": "s"}],
        messages=[{"role": "user", "content": "q"}],
        tools=[ToolSpec("t", "d", {"type": "object"})],
        handle_tool=lambda name, args: ToolOutcome("ok"),
        max_iterations=1,
    )

    assert "tools" in payloads[0] and "tools" not in payloads[1]
    assert result.tool_calls == 1
