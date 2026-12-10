# ruff: noqa: RUF001  (user-facing Cyrillic texts)
"""Sunday review: how the week went per kind of block, and one-tap changes for next week.

A kind that was done less than half the time (at least 3 blocks) gets two offers that
apply to the next 7 days only: move the blocks to the evening, or make them half as long.
"""

from __future__ import annotations

from datetime import datetime, time, timedelta

from apps.notifications import bot

MIN_BLOCKS = 3
WEAK_RATE = 0.5
EVENING_FROM = time(18, 0)
BUSY_TYPES = {"FIXED", "BUFFER", "FOCUS"}


def week_stats(profile) -> dict[int, tuple[int, int]]:
    """kind -> (done, total) for the last 7 days including today."""
    today = bot._today(profile)
    stats: dict[int, list[int]] = {}
    for e in bot._events(profile, today - timedelta(days=6), today):
        k = bot.kind_of(e.title)
        if k is None or e.all_day:
            continue
        done, total = stats.setdefault(k, [0, 0])
        stats[k] = [done + (e.status == "DONE"), total + 1]
    return {k: (d, t) for k, (d, t) in stats.items()}


def weak_kinds(profile) -> list[int]:
    return [
        k
        for k, (done, total) in sorted(week_stats(profile).items())
        if k != 0 and total >= MIN_BLOCKS and done / total < WEAK_RATE  # prayers are not moved around
    ]


def view_review(profile) -> tuple[str, dict | None]:
    stats = week_stats(profile)
    if not stats:
        return "📋 Обзор недели: отмеченных блоков пока нет.", None
    lines = ["📋 Обзор недели"]
    for k, (done, total) in sorted(stats.items()):
        icon, name, _ = bot.KINDS[k]
        lines.append(f"{icon} {name}: {done}/{total} ({round(done * 100 / total)}%)")
    lines += bot.streak_lines(profile)
    weak = weak_kinds(profile)
    rows = []
    if weak:
        lines.append("\nПодстроим следующую неделю?")
        for k in weak:
            icon, name, _ = bot.KINDS[k]
            lines.append(f"{icon} {name} получается реже половины.")
            rows.append(
                [
                    {"text": f"🌙 {name}: на вечер", "callback_data": f"ad:{k}:move"},
                    {"text": f"✂️ {name}: короче", "callback_data": f"ad:{k}:short"},
                ]
            )
    else:
        lines.append("\nНеделя ровная — оставляем расписание как есть. 💪")
    return "\n".join(lines), ({"inline_keyboard": rows} if rows else None)


def _upcoming(profile, kind: int):
    today = bot._today(profile)
    return [
        e
        for e in bot._events(profile, today + timedelta(days=1), today + timedelta(days=7))
        if not e.all_day and bot.kind_of(e.title) == kind and e.status == "PLANNED"
    ]


def _save(profile, e, start: datetime, end: datetime) -> None:
    from apps.schedule.models import Event, EventSeries
    from apps.schedule.services import event_update, occurrence_edit

    data = {"start_at": start, "end_at": end}
    if e.id:
        event = Event.objects.get(id=e.id, user=profile.user)
        event_update(user=profile.user, event=event, data=data, force=True, reason="weekly review")
    else:
        series = EventSeries.objects.get(id=e.series_id, user=profile.user)
        occurrence_edit(
            user=profile.user, series=series, original_start=e.original_start_at, data=data, force=True
        )


def _evening_slot(profile, e) -> tuple[datetime, datetime] | None:
    tz = bot._tz(profile)
    day = e.start_at.astimezone(tz).date()
    length = e.end_at - e.start_at
    busy = [
        (x.start_at, x.end_at)
        for x in bot._events(profile, day, day)
        if not x.all_day and x.key != e.key and (x.time_type in BUSY_TYPES or bot.kind_of(x.title) == 0)
    ]
    t = datetime.combine(day, EVENING_FROM, tzinfo=tz)
    last = datetime.combine(day, profile.day_end_time, tzinfo=tz) - timedelta(minutes=30)
    while t + length <= last:
        hits = [b for a, b in busy if a < t + length and t < b]
        if not hits:
            return t, t + length
        t = max(hits)
    return None


def adapt(profile, kind: int, action: str) -> int:
    """Apply a review offer to the next 7 days. Returns how many blocks changed."""
    changed = 0
    for e in _upcoming(profile, kind):
        if action == "short":
            minutes = max(15, int((e.end_at - e.start_at).total_seconds() // 120))
            _save(profile, e, e.start_at, e.start_at + timedelta(minutes=minutes))
            changed += 1
        elif action == "move" and e.start_at.astimezone(bot._tz(profile)).time() < EVENING_FROM:
            slot = _evening_slot(profile, e)
            if slot:
                _save(profile, e, *slot)
                changed += 1
    return changed
