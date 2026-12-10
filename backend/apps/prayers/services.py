# ruff: noqa: RUF001  (event titles are Russian, as the user named them)
"""Keeps the next days of the schedule filled with prayer events.

Each prayer goes to the first free slot inside its time window: classes, commute and focus
blocks are busy; personal and rest blocks are not (one can pray during a walk). When the full
prayer (with sunnah) does not fit, the fard-only length is used and the description says so.
A day that already has prayer events is left alone, so manual edits survive.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db import transaction

from apps.accounts.models import Category, User
from apps.prayers.calc import prayer_times
from apps.prayers.models import PrayerSettings

HORIZON_DAYS = 14
PREFIXES = ("Намаз", "Жума")
BUSY_TYPES = {"FIXED", "BUFFER", "FOCUS"}
# full length with sunnah, and the fard-only minimum, in minutes
DURATIONS = {"Фаджр": (10, 10), "Зухр": (25, 10), "Аср": (15, 10), "Магриб": (10, 10), "Иша": (30, 15)}
M = timedelta(minutes=1)


def _first_free(start: datetime, latest: datetime, minutes: int, busy: list[tuple[datetime, datetime]]):
    t, dur = start, minutes * M
    while t + dur <= latest:
        hits = [e for s, e in busy if s < t + dur and t < e]
        if not hits:
            return t
        t = max(hits)
    return None


def plan_day(user: User, s: PrayerSettings, day: date) -> list[dict]:
    """The prayer events for one day, not saved yet."""
    from apps.schedule.selectors import events_in_range

    profile = user.profile
    tz = ZoneInfo(profile.timezone)
    p = prayer_times(
        day,
        lat=s.latitude,
        lng=s.longitude,
        tz=profile.timezone,
        fajr_angle=s.fajr_angle,
        isha_angle=s.isha_angle,
        asr_factor=s.asr_factor,
    )
    lo, hi = (
        datetime.combine(day, time.min, tzinfo=tz),
        datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz),
    )
    busy = [
        (e.start_at, e.end_at)
        for e in events_in_range(user, lo, hi, include_cancelled=False)
        if not e.all_day and e.time_type in BUSY_TYPES
    ]
    wake = datetime.combine(day, profile.day_start_time, tzinfo=tz) + 20 * M
    night = datetime.combine(day, profile.day_end_time, tzinfo=tz) - 45 * M
    fajr_from = wake if wake + 10 * M <= p.sunrise else p.fajr  # summer: sunrise comes before waking
    windows = [
        ("Фаджр", p.fajr, fajr_from, p.sunrise),
        ("Зухр", p.dhuhr, p.dhuhr, p.asr),
        ("Аср", p.asr, p.asr, p.maghrib),
        ("Магриб", p.maghrib, p.maghrib, p.isha),
        ("Иша", p.isha, p.isha, max(night, p.isha + 60 * M)),
    ]
    out = []
    if s.juma and day.weekday() == 4:
        windows = [w for w in windows if w[0] != "Зухр"]
        start = datetime.combine(day, s.juma_start, tzinfo=tz)
        end = start + s.juma_minutes * M
        busy.append((start, end))
        out.append(
            {
                "title": "Жума намаз",
                "start_at": start,
                "end_at": end,
                "reminder_minutes": 30,
                "description": "Пятничный намаз в мечети вместо Зухра.",
            }
        )
    for name, azan, start, end in windows:
        full, low = DURATIONS[name]
        minutes, slot = full, _first_free(start, end, full, busy)
        if slot is None:
            minutes, slot = low, _first_free(start, end, low, busy)
        note = ""
        if slot is None:  # every gap is too short: keep the azan time, the user decides
            minutes, slot, note = low, start, " Окно занято — найди минуту рядом."
        elif minutes != full:
            note = f" Полный не помещается: только фард ({minutes} мин), сунну позже."
        busy.append((slot, slot + minutes * M))
        out.append(
            {
                "title": f"Намаз · {name}",
                "start_at": slot,
                "end_at": slot + minutes * M,
                "reminder_minutes": s.reminder_minutes,
                "description": f"Время: {azan.astimezone(tz):%H:%M}.{note}",
            }
        )
    return sorted(out, key=lambda e: e["start_at"])


def _has_prayers(user: User, day: date, tz: ZoneInfo) -> bool:
    from apps.schedule.models import Event

    lo = datetime.combine(day, time.min, tzinfo=tz)
    qs = Event.objects.filter(
        user=user, deleted_at__isnull=True, start_at__gte=lo, start_at__lt=lo + timedelta(days=1)
    )
    return any(qs.filter(title__startswith=p).exists() for p in PREFIXES)


def ensure_prayers(user: User, days: int = HORIZON_DAYS, start: date | None = None) -> int:
    """Create prayer events for the next `days` days that have none. Returns days filled."""
    from apps.schedule.services import event_create

    s, _ = PrayerSettings.objects.get_or_create(user=user)
    if not s.enabled:
        return 0
    tz = ZoneInfo(user.profile.timezone)
    first = start or datetime.now(tz).date()
    category = Category.objects.filter(user=user, system_key="personal").first()
    filled = 0
    for i in range(days):
        day = first + timedelta(days=i)
        if _has_prayers(user, day, tz):
            continue
        with transaction.atomic():
            for e in plan_day(user, s, day):
                event_create(
                    user=user,
                    data={
                        **e,
                        "category": category,
                        "time_type": "PERSONAL",
                        "timezone": user.profile.timezone,
                    },
                    force=True,
                )
        filled += 1
    return filled


def ensure_all() -> int:
    return sum(
        ensure_prayers(s.user)
        for s in PrayerSettings.objects.filter(enabled=True).select_related("user__profile")
    )
