"""Per-provider model defaults (SDD §9.2). AI_MODEL in the environment always wins."""

from __future__ import annotations

from django.conf import settings

DEFAULT_MODELS = {
    "anthropic": "claude-opus-5-5",
    "openrouter": "openai/gpt-4o-mini",
    "ollama": "qwen2.5:7b",
}


def current_model() -> str:
    """The model shown in the UI and stored on conversations; 'demo' for the fake provider."""
    if settings.AI_PROVIDER == "fake":
        return "demo"
    return settings.AI_MODEL or DEFAULT_MODELS.get(settings.AI_PROVIDER, "")
