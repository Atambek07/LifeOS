# ruff: noqa: RUF001  (user-facing Cyrillic texts)
"""Watchdog: is the system still doing its job? Problems go to Telegram once per 6 hours each."""

from __future__ import annotations

import logging
import urllib.error
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.cache import cache

from common.time import now

log = logging.getLogger(__name__)

REMINDERS_KEY = "health:reminders-at"
REMINDERS_STALE = timedelta(minutes=10)  # the dispatcher runs every minute
BACKUP_STALE = timedelta(hours=26)  # the backup service dumps once a day
ALERT_EVERY = 6 * 3600


def mark_reminders_ran() -> None:
    cache.set(REMINDERS_KEY, now().isoformat(), 7 * 86400)


def _newest_backup() -> datetime | None:
    folder = Path(settings.BACKUP_DIR)
    if not folder.is_dir():
        return None
    dumps = sorted(folder.glob("lifeos-*.dump"), key=lambda p: p.stat().st_mtime)
    return datetime.fromtimestamp(dumps[-1].stat().st_mtime, ZoneInfo("UTC")) if dumps else None


def checks(moment: datetime | None = None) -> list[tuple[str, bool, str]]:
    """(code, ok, text) for every check."""
    from apps.prayers.models import PrayerSettings
    from apps.schedule.models import Event

    moment = moment or now()
    out = []

    ran = cache.get(REMINDERS_KEY)
    fresh = ran is not None and moment - datetime.fromisoformat(ran) < REMINDERS_STALE
    out.append(
        ("reminders", fresh, "Напоминания уходят" if fresh else "Напоминания не отправлялись больше 10 минут")
    )

    if settings.BACKUP_DIR:
        newest = _newest_backup()
        ok = newest is not None and moment - newest < BACKUP_STALE
        when = (
            f"последний {newest.astimezone(ZoneInfo('Asia/Bishkek')):%d.%m %H:%M}"
            if newest
            else "нет ни одного"
        )
        out.append(("backup", ok, f"Бэкап базы: {when}"))

    for s in PrayerSettings.objects.filter(enabled=True).select_related("user__profile"):
        tz = ZoneInfo(s.user.profile.timezone)
        start = datetime.combine(moment.astimezone(tz).date() + timedelta(days=1), time.min, tzinfo=tz)
        has = Event.objects.filter(
            user=s.user,
            deleted_at__isnull=True,
            title__startswith="Намаз",
            start_at__gte=start,
            start_at__lt=start + timedelta(days=1),
        ).exists()
        out.append(
            ("prayers", has, "Намазы на завтра в расписании" if has else "На завтра нет намазов в расписании")
        )
    return out


def status_text(moment: datetime | None = None) -> str:
    lines = ["🩺 Состояние LifeOS"]
    lines += [f"{'✅' if ok else '⚠️'} {text}" for _, ok, text in checks(moment)]
    return "\n".join(lines)


def recipients():
    """Staff with a linked chat; for a one-person setup without staff, every linked chat.

    shortcut: fine while the only user is the owner; mark the owner is_staff before
    inviting anyone else."""
    from apps.accounts.models import UserProfile

    linked = UserProfile.objects.exclude(telegram_chat_id="")
    staff = linked.filter(user__is_staff=True)
    return staff if staff.exists() else linked


def alert() -> int:
    """Send each failing check at most once per ALERT_EVERY. Returns alerts sent."""
    from apps.notifications import telegram

    if not settings.TELEGRAM_BOT_TOKEN:
        return 0
    sent = 0
    for code, ok, text in checks():
        if ok or not cache.add(f"health:alerted:{code}", 1, ALERT_EVERY):
            continue
        for profile in recipients():
            try:
                telegram.send(profile.telegram_chat_id, f"⚠️ LifeOS: {text}\nПроверь: /status")
                sent += 1
            except (telegram.TelegramError, urllib.error.URLError, TimeoutError) as e:
                log.warning("health alert %s failed: %s", code, e)
    return sent
