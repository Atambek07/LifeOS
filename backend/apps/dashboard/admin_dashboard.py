"""Admin home page: who uses LifeOS and how, which sections are used, and whether the system is healthy.

Activity is measured by records people create in the main sections (by `created_at`) plus the audit
log (logins, edits). Registration alone does not count as activity.
"""

from __future__ import annotations

import json
import logging
import time
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from django.apps import apps
from django.conf import settings
from django.db import connection
from django.db.models import Count, Max, Q
from django.db.models.functions import TruncDate
from django.http import HttpRequest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from common.models import AuditLog

logger = logging.getLogger(__name__)

# (model, label shown in reports, Material icon)
SOURCES: list[tuple[str, str, str]] = [
    ("tasks.Task", "Задачи", "task_alt"),
    ("schedule.Event", "События", "event"),
    ("habits.HabitLog", "Привычки", "check_circle"),
    ("goals.Goal", "Цели", "flag"),
    ("journal.JournalEntry", "Журнал", "book"),
    ("time_tracking.TimeEntry", "Учёт времени", "timer"),
    ("life.Expense", "Траты", "payments"),
    ("wellness.StateCheckin", "Самочувствие", "favorite"),
    ("ai_assistant.AIMessage", "AI-ассистент", "smart_toy"),
]
CHART_DAYS = 14
HEALTH_TIMEOUT = 2.0  # seconds per external check: the page must never hang on a dead service
NOT_ACTIVITY = ("REGISTER",)


def _manager(label: str):
    # _base_manager also sees soft-deleted rows: creating something is activity even if it was deleted later.
    return apps.get_model(label)._base_manager


def _audit():
    return AuditLog.objects.exclude(action__in=NOT_ACTIVITY).filter(user__isnull=False)


def _tz(request: HttpRequest) -> ZoneInfo:
    profile = getattr(request.user, "profile", None)
    try:
        return ZoneInfo(profile.timezone if profile else settings.TIME_ZONE)
    except (KeyError, ValueError):
        return ZoneInfo(settings.TIME_ZONE)


def _active_user_ids(since: datetime) -> set[Any]:
    ids: set[Any] = set(_audit().filter(created_at__gte=since).values_list("user_id", flat=True))
    for label, _, _ in SOURCES:
        ids.update(_manager(label).filter(created_at__gte=since).values_list("user_id", flat=True))
    return ids


def _people(week_ago: datetime) -> list[dict[str, Any]]:
    last: dict[Any, datetime] = {}
    week: dict[Any, dict[str, int]] = defaultdict(dict)
    total: dict[Any, int] = defaultdict(int)

    def seen(user_id: Any, when: datetime | None) -> None:
        if when and (user_id not in last or when > last[user_id]):
            last[user_id] = when

    for row in _audit().values("user_id").annotate(last=Max("created_at")):
        seen(row["user_id"], row["last"])
    for label, name, _ in SOURCES:
        rows = (
            _manager(label)
            .values("user_id")
            .annotate(
                last=Max("created_at"),
                total=Count("id"),
                week=Count("id", filter=Q(created_at__gte=week_ago)),
            )
        )
        for row in rows:
            seen(row["user_id"], row["last"])
            total[row["user_id"]] += row["total"]
            if row["week"]:
                week[row["user_id"]][name] = row["week"]

    people = []
    for user in User.objects.select_related("profile"):
        by_section = week.get(user.id, {})
        profile = getattr(user, "profile", None)
        people.append(
            {
                "id": user.id,
                "email": user.email,
                "name": (profile.display_name if profile else "") or user.email,
                "is_active": user.is_active,
                "is_staff": user.is_staff,
                "joined": user.date_joined,
                "last_activity": last.get(user.id),
                "actions_7d": sum(by_section.values()),
                "total": total.get(user.id, 0),
                "top": max(by_section, key=by_section.__getitem__) if by_section else "",
                "url": reverse("admin:accounts_user_change", args=[user.id]),
            }
        )
    # Most recently active first; people who never did anything go last, newest sign-ups first.
    people.sort(
        key=lambda p: (p["last_activity"] is not None, p["last_activity"] or p["joined"]), reverse=True
    )
    return people


def _usage(week_ago: datetime, month_ago: datetime) -> list[dict[str, Any]]:
    rows = []
    for label, name, icon in SOURCES:
        stats = _manager(label).aggregate(
            total=Count("id"),
            week=Count("id", filter=Q(created_at__gte=week_ago)),
            month=Count("id", filter=Q(created_at__gte=month_ago)),
            users_week=Count("user", distinct=True, filter=Q(created_at__gte=week_ago)),
        )
        meta = apps.get_model(label)._meta
        url = reverse(f"admin:{meta.app_label}_{meta.model_name}_changelist")
        rows.append({"label": name, "icon": icon, "url": url, **stats})
    return sorted(rows, key=lambda r: (r["week"], r["total"]), reverse=True)


def _activity_charts(tz: ZoneInfo, today: date) -> tuple[str, str]:
    """Two Chart.js payloads for the last CHART_DAYS days: records per day, active people per day."""
    start_day = today - timedelta(days=CHART_DAYS - 1)
    start = datetime.combine(start_day, datetime.min.time(), tzinfo=tz)
    records: dict[date, int] = defaultdict(int)
    people: dict[date, set[Any]] = defaultdict(set)
    for label, _, _ in SOURCES:
        rows = (
            _manager(label)
            .filter(created_at__gte=start)
            .annotate(day=TruncDate("created_at", tzinfo=tz))
            .values_list("day", "user_id")
        )
        for day, user_id in rows:
            records[day] += 1
            people[day].add(user_id)
    audit_rows = (
        _audit()
        .filter(created_at__gte=start)
        .annotate(day=TruncDate("created_at", tzinfo=tz))
        .values_list("day", "user_id")
    )
    for day, user_id in audit_rows:
        people[day].add(user_id)

    days = [start_day + timedelta(days=i) for i in range(CHART_DAYS)]
    labels = [d.strftime("%d.%m") for d in days]

    def chart(label: str, data: list[int], **style: str) -> str:
        return json.dumps({"labels": labels, "datasets": [{"label": label, "data": data, **style}]})

    return (
        chart(
            "Записей создано", [records.get(d, 0) for d in days], backgroundColor="var(--color-primary-600)"
        ),
        chart(
            "Активных людей",
            [len(people.get(d, ())) for d in days],
            borderColor="var(--color-primary-500)",
            backgroundColor="var(--color-primary-500)",
        ),
    )


def _recent(limit: int = 15) -> list[dict[str, Any]]:
    return [
        {
            "when": a.created_at,
            "email": a.user.email if a.user else "система",
            "action": a.action,
            "entity": a.entity_type,
        }
        for a in AuditLog.objects.select_related("user").order_by("-created_at")[:limit]
    ]


# --- health ---------------------------------------------------------------------------------------


def _redis_ping() -> str:
    import redis

    client = redis.Redis.from_url(
        settings.CELERY_BROKER_URL, socket_timeout=HEALTH_TIMEOUT, socket_connect_timeout=HEALTH_TIMEOUT
    )
    client.ping()
    return "отвечает"


def _celery_ping() -> str:
    from config.celery import app

    workers = app.control.ping(timeout=1.0)
    if not workers:
        raise RuntimeError("ни один воркер не ответил")
    return f"воркеров: {len(workers)}"


def _database() -> str:
    started = time.monotonic()
    size = ""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        if connection.vendor == "postgresql":
            cursor.execute("SELECT pg_size_pretty(pg_database_size(current_database()))")
            size = f", размер {cursor.fetchone()[0]}"
    return f"{(time.monotonic() - started) * 1000:.0f} мс{size}"


def _backup() -> str:
    folder = Path(settings.BACKUP_DIR)
    files = [p for p in folder.glob("*") if p.is_file()] if folder.is_dir() else []
    if not files:
        raise FileNotFoundError(f"нет файлов в {folder}")
    age_h = (time.time() - max(p.stat().st_mtime for p in files)) / 3600
    if age_h > 48:
        raise RuntimeError(f"последняя копия {age_h / 24:.0f} дн. назад")
    return f"{age_h:.0f} ч назад"


def _status(name: str, run: Callable[[], str]) -> dict[str, Any]:
    try:
        return {"name": name, "ok": True, "detail": run()}
    except FutureTimeout:
        return {"name": name, "ok": False, "detail": "не ответил вовремя"}
    except Exception as exc:  # a failing service is a status to show, not a reason to break the page
        logger.warning("admin health check %s failed: %s", name, exc)
        return {"name": name, "ok": False, "detail": str(exc) or exc.__class__.__name__}


def _health() -> list[dict[str, Any]]:
    pool = ThreadPoolExecutor(max_workers=3)
    try:
        # External checks run in parallel with a deadline; the database check stays on this thread
        # because Django connections (and test databases) are per thread.
        futures = {
            "Redis": pool.submit(_redis_ping),
            "Celery": pool.submit(_celery_ping),
            "Резервная копия": pool.submit(_backup),
        }
        checks = [_status("База данных", _database)]
        checks += [
            _status(name, lambda f=f: f.result(timeout=HEALTH_TIMEOUT + 1)) for name, f in futures.items()
        ]
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    flags = [
        ("Вход через Google", bool(settings.GOOGLE_CLIENT_ID)),
        ("Регистрация по паролю", settings.REGISTRATION_OPEN),
        ("Telegram-бот", bool(settings.TELEGRAM_BOT_TOKEN)),
    ]
    checks += [{"name": n, "ok": None, "detail": "включено" if on else "выключено"} for n, on in flags]
    return checks


def dashboard_callback(request: HttpRequest, context: dict[str, Any]) -> dict[str, Any]:
    tz = _tz(request)
    now = timezone.now()
    today = now.astimezone(tz).date()
    day_start = datetime.combine(today, datetime.min.time(), tzinfo=tz)
    week_ago, month_ago = now - timedelta(days=7), now - timedelta(days=30)

    users = User.objects.count()
    new_week = User.objects.filter(date_joined__gte=week_ago).count()
    records_chart, people_chart = _activity_charts(tz, today)
    actions_week = sum(_manager(label).filter(created_at__gte=week_ago).count() for label, _, _ in SOURCES)
    context.update(
        {
            "kpis": [
                {"key": "users", "title": "Пользователи", "value": users, "footer": f"+{new_week} за 7 дней"},
                {
                    "key": "active_today",
                    "title": "Активны сегодня",
                    "value": len(_active_user_ids(day_start)),
                    "footer": today.strftime("%d.%m.%Y"),
                },
                {
                    "key": "active_7d",
                    "title": "Активны за 7 дней",
                    "value": len(_active_user_ids(week_ago)),
                    "footer": f"из {users}",
                },
                {
                    "key": "actions_7d",
                    "title": "Записей за 7 дней",
                    "value": actions_week,
                    "footer": "задачи, привычки, траты и др.",
                },
            ],
            "people": _people(week_ago),
            "usage": _usage(week_ago, month_ago),
            "activity_chart": records_chart,
            "people_chart": people_chart,
            "recent": _recent(),
            "health": _health(),
            "people_description": f"Записи за 7 дней по всем разделам, время по {tz}",
        }
    )
    return context
