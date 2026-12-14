# ruff: noqa: RUF001  (user-facing Cyrillic texts)
"""Telegram delivery: the in-app notification is also sent to the user's Telegram chat.

Off unless TELEGRAM_BOT_TOKEN is set and the profile has a chat id. Texts mirror
frontend/src/locales/*/notifications.json (message.*).
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

from django.conf import settings

from apps.notifications.models import Notification

log = logging.getLogger(__name__)
TIMEOUT_S = 30  # slow home network: TLS alone can take 4 s

TEXTS = {
    "ru": {
        "event": "⏰ «{title}» в {time}",
        "habit": "Не забудьте: {name}",
        "goalReached": "Цель «{title}» достигла 100% — завершите её, если готовы",
        "overload": "Похоже на перегрузку: {signals}",
        "reviewDue": "Неделя заканчивается — время для обзора недели",
        "announcement": "📢 {text}",
    },
    "en": {
        "event": "⏰ “{title}” at {time}",
        "habit": "Don’t forget: {name}",
        "goalReached": "Goal “{title}” reached 100% — complete it when you are ready",
        "overload": "Looks like overload: {signals}",
        "reviewDue": "The week is ending — time for your weekly review",
        "announcement": "📢 {text}",
    },
    "ky": {
        "event": "⏰ «{title}» саат {time}",
        "habit": "Унутпаңыз: {name}",
        "goalReached": "«{title}» максаты 100%га жетти — даяр болсоңуз аяктаңыз",
        "overload": "Ашыкча жүктөмгө окшош: {signals}",
        "reviewDue": "Апта бүтүп жатат — апталык сереп убактысы",
        "announcement": "📢 {text}",
    },
}


class TelegramError(Exception):
    pass


def enabled_for(user) -> bool:
    return bool(settings.TELEGRAM_BOT_TOKEN and user.profile.telegram_chat_id)


def render(n: Notification) -> str:
    profile = n.user.profile
    params = dict(n.params or {})
    if "start_at" in params:
        start = datetime.fromisoformat(params["start_at"]).astimezone(ZoneInfo(profile.timezone))
        params["time"] = start.strftime("%I:%M %p" if profile.time_format == "12h" else "%H:%M")
    if isinstance(params.get("signals"), list):
        params["signals"] = ", ".join(map(str, params["signals"]))
    texts = TEXTS.get(profile.language, TEXTS["ru"])
    template = texts.get(n.message_key)
    try:
        return template.format(**params) if template else n.message_key
    except (KeyError, IndexError):
        return n.message_key


BUTTONS = {
    "ru": ("✅ Выполнено", "❌ Пропустил"),
    "en": ("✅ Done", "❌ Missed"),
    "ky": ("✅ Аткарылды", "❌ Өткөрүп жибердим"),
}


def keyboard(n: Notification) -> dict | None:
    """Done/missed buttons for an event or one occurrence of a series ("<series id>:<epoch>")."""
    params = n.params or {}
    if n.message_key != "event":
        return None
    if params.get("event_id"):
        ref = f"ev:{params['event_id']}"
    elif params.get("occurrence"):
        ref = f"oc:{params['occurrence']}"  # 3 + 36 + 1 + 10 + 7 bytes: within Telegram's 64
    else:
        return None
    done, missed = BUTTONS.get(n.user.profile.language, BUTTONS["ru"])
    return {
        "inline_keyboard": [
            [
                {"text": done, "callback_data": f"{ref}:DONE"},
                {"text": missed, "callback_data": f"{ref}:MISSED"},
            ],
            [{"text": "⏰ +10 мин", "callback_data": f"sn:{n.id}"}],
        ]
    }


def call(method: str, payload: dict, timeout: float = TIMEOUT_S, retries: int = 0) -> dict | list:
    url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/{method}"
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:  # noqa: S310  # nosec B310
            data = json.loads(res.read() or b"{}")
    except urllib.error.HTTPError as e:
        detail = e.read()[:300].decode(errors="replace")
        if e.code >= 500 or e.code == 429:  # Telegram's side or flood control: worth another try
            if e.code == 429:
                time.sleep(min(5, int(e.headers.get("Retry-After") or 1)))
            if retries > 0:
                return call(method, payload, timeout, retries - 1)
            raise urllib.error.URLError(f"HTTP {e.code}: {detail}") from e
        # other 4xx (wrong chat id, bot blocked) will not fix itself: report, don't retry
        raise TelegramError(f"HTTP {e.code}: {detail}") from e
    except (urllib.error.URLError, TimeoutError):
        if retries <= 0:
            raise
        return call(method, payload, timeout, retries - 1)
    if not data.get("ok"):
        raise TelegramError(str(data)[:300])
    return data["result"]


def send(chat_id: str, text: str, reply_markup: dict | None = None) -> None:
    payload = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    call("sendMessage", payload)
