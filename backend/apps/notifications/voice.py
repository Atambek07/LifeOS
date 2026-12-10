"""Voice notes from Telegram turned into text with OpenRouter speech-to-text (Whisper)."""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request

from django.conf import settings

from apps.notifications import telegram

MAX_BYTES = 20 * 1024 * 1024  # Telegram bots can download up to 20 MB
TIMEOUT_S = 60


class VoiceError(Exception):
    pass


def enabled() -> bool:
    # the base URL comes from the environment: only https may be opened
    return bool(settings.OPENROUTER_API_KEY) and settings.OPENROUTER_BASE_URL.startswith("https://")


def _download(file_id: str) -> bytes:
    try:
        info = telegram.call("getFile", {"file_id": file_id}, retries=1)
        if int(info.get("file_size") or 0) > MAX_BYTES:
            raise VoiceError("voice note is too long")
        url = f"https://api.telegram.org/file/bot{settings.TELEGRAM_BOT_TOKEN}/{info['file_path']}"
        with urllib.request.urlopen(url, timeout=TIMEOUT_S) as res:  # nosec B310
            data = res.read(MAX_BYTES + 1)
    except (telegram.TelegramError, urllib.error.URLError, TimeoutError) as e:
        raise VoiceError(f"download failed: {e}") from e
    if len(data) > MAX_BYTES:
        raise VoiceError("voice note is too long")
    return data


def transcribe(file_id: str) -> str:
    if not enabled():
        raise VoiceError("speech-to-text is not configured")
    audio = _download(file_id)
    body = json.dumps(
        {
            "model": settings.STT_MODEL,
            # Telegram voice notes are Ogg/Opus, which Whisper reads directly
            "input_audio": {"data": base64.b64encode(audio).decode(), "format": "ogg"},
            "language": "ru",
        }
    ).encode()
    req = urllib.request.Request(  # noqa: S310 (https checked in enabled())
        f"{settings.OPENROUTER_BASE_URL.rstrip('/')}/audio/transcriptions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as res:  # noqa: S310  # nosec B310
            text = str(json.loads(res.read() or b"{}").get("text", "")).strip()
    except urllib.error.HTTPError as e:
        raise VoiceError(f"HTTP {e.code}: {e.read()[:200].decode(errors='replace')}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise VoiceError(f"network: {e}") from e
    if not text:
        raise VoiceError("empty transcription")
    return text
