# ruff: noqa: RUF001  (user-facing Cyrillic texts)
"""Telegram bot menu: day plan, prayers, week stats, tasks, quick capture, profile.

shortcut: menu texts are Russian only (the bot's only user reads Russian); move them to
per-language dicts like telegram.TEXTS when someone else links a chat.
"""

from __future__ import annotations

import logging
import re
import urllib.error
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.core.exceptions import ValidationError

from apps.notifications import telegram

log = logging.getLogger(__name__)

TODAY, NEXT, PRAYERS, WEEK, TASKS, PROFILE = (
    "📅 Сегодня",
    "⏭ Дальше",
    "🕌 Намазы",
    "📊 Неделя",
    "📥 Задачи",
    "⚙️ Профиль",
)
NOW = "🎯 Что сейчас?"
MENU = {
    "keyboard": [[NOW], [TODAY, NEXT], [PRAYERS, WEEK], [TASKS, PROFILE]],
    "resize_keyboard": True,
    "is_persistent": True,
}
COMMANDS = [
    {"command": "now", "description": "Что делать прямо сейчас"},
    {"command": "focus", "description": "Проект недели"},
    {"command": "review", "description": "Обзор недели и подстройка"},
    {"command": "today", "description": "План на сегодня"},
    {"command": "next", "description": "Что дальше и свободные окна"},
    {"command": "namaz", "description": "Намазы сегодня, отметить"},
    {"command": "week", "description": "Статистика недели"},
    {"command": "tasks", "description": "Открытые задачи"},
    {"command": "profile", "description": "Профиль и настройки"},
    {"command": "read", "description": "Прочитал страниц: /read 15"},
    {"command": "book", "description": "Новая книга: /book Название 120"},
    {"command": "status", "description": "Всё ли работает"},
    {"command": "help", "description": "Все команды"},
]
PRAYER_PREFIXES = ("Намаз", "Жума")
STATUS_ICON = {"DONE": "✅", "MISSED": "❌", "CANCELLED": "🚫"}
WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
LANGS = {"ru": "Русский", "en": "English", "ky": "Кыргызча"}
AWAIT_TTL = 600  # seconds the bot waits for a new display name
NET_ERRORS = (telegram.TelegramError, urllib.error.URLError, TimeoutError)
TEXT_LIMIT = 4000
DIGEST_WINDOW = timedelta(minutes=15)  # a busy worker may run the minute task late


# --- extensions ------------------------------------------------------------------------
# Other apps plug into the bot here (see apps/life/telegram.py) instead of growing this file:
#   MORNING / EVENING / MONTH: fn(profile) -> (lines, inline keyboard rows)   (MONTH gets (profile, first))
#   MESSAGES: (compiled regex, fn(profile, match) -> (text, markup)), tried before task capture
#   CALLBACKS: prefix -> fn(profile, parts, msg) -> (answer, (text, markup) or None)
#   VIEWS and COMMANDS below are plain dict/list: extend them directly.
MORNING: list = []
EVENING: list = []
MONTH: list = []
MESSAGES: list = []
CALLBACKS: dict = {}


def _extra(hooks: list, *args) -> tuple[list[str], list[list[dict]]]:
    lines: list[str] = []
    rows: list[list[dict]] = []
    for hook in hooks:
        more, buttons = hook(*args)
        lines += more
        rows += buttons
    return lines, rows


# --- helpers ---------------------------------------------------------------------------


def _profile(chat_id: Any):
    from apps.accounts.models import UserProfile

    return UserProfile.objects.select_related("user").filter(telegram_chat_id=str(chat_id)).first()


def _tz(profile) -> ZoneInfo:
    return ZoneInfo(profile.timezone)


def _hm(dt: datetime, profile) -> str:
    return dt.astimezone(_tz(profile)).strftime("%I:%M %p" if profile.time_format == "12h" else "%H:%M")


def _today(profile) -> date:
    return datetime.now(_tz(profile)).date()


def _events(profile, first: date, last: date):
    from apps.schedule.selectors import events_in_range, local_range

    start, end = local_range(profile.user, first, last)
    return events_in_range(profile.user, start, end, include_cancelled=False)


def _is_prayer(title: str) -> bool:
    return title.startswith(PRAYER_PREFIXES)


def _prayer_name(title: str) -> str:
    return title.split("·")[-1].strip() if "·" in title else title


def _send(chat_id: Any, text: str, markup: dict | None = None) -> None:
    payload: dict[str, Any] = {"chat_id": chat_id, "text": _fit(text), "disable_web_page_preview": True}
    if markup:
        payload["reply_markup"] = markup
    telegram.call("sendMessage", payload, retries=1)


def _fit(text: str) -> str:
    """Telegram rejects messages over 4096 characters."""
    return text if len(text) <= TEXT_LIMIT else text[: TEXT_LIMIT - 1] + "…"


def _edit(chat_id: Any, message_id: int, text: str, markup: dict | None) -> None:
    payload: dict[str, Any] = {"chat_id": chat_id, "message_id": message_id, "text": _fit(text)}
    if markup:
        payload["reply_markup"] = markup
    try:
        telegram.call("editMessageText", payload, retries=1)
    except NET_ERRORS as e:  # "message is not modified" or a flaky network: the data is saved anyway
        log.warning("edit %s failed: %s", message_id, e)


# --- views: each returns (text, inline keyboard or None) --------------------------------


def view_today(profile) -> tuple[str, None]:
    day = _today(profile)
    items = _events(profile, day, day)
    lines = [f"📅 {WEEKDAYS[day.weekday()]}, {day:%d.%m}"]
    for e in (e for e in items if e.all_day):
        lines.append(f"▫️ {e.title}")
    now = datetime.now(_tz(profile))
    for e in (e for e in items if not e.all_day):
        icon = STATUS_ICON.get(e.status) or ("▶️" if e.start_at <= now < e.end_at else "·")
        lines.append(f"{icon} {_hm(e.start_at, profile)}–{_hm(e.end_at, profile)} {e.title}")
    if len(lines) == 1:
        lines.append("Событий нет — свободный день.")
    return "\n".join(lines), None


def view_next(profile) -> tuple[str, None]:
    from apps.schedule.selectors import free_time

    now = datetime.now(_tz(profile))
    day = now.date()
    items = [e for e in _events(profile, day, day + timedelta(days=1)) if not e.all_day and e.end_at > now]
    lines = []
    current = [e for e in items if e.start_at <= now]
    if current:
        lines.append("Сейчас: " + ", ".join(f"{e.title} (до {_hm(e.end_at, profile)})" for e in current))
    upcoming = [e for e in items if e.start_at > now][:4]
    if upcoming:
        lines.append("Дальше:")
        for e in upcoming:
            when = "завтра " if e.start_at.astimezone(_tz(profile)).date() > day else ""
            lines.append(f"· {when}{_hm(e.start_at, profile)} {e.title}")
    windows = [(a, b) for a, b in free_time(profile.user, day).slots if b > now]
    if windows:
        lines.append("Свободно сегодня:")
        for a, b in windows[:4]:
            a = max(a, now)
            lines.append(f"· {_hm(a, profile)}–{_hm(b, profile)} ({int((b - a).total_seconds() // 60)} мин)")
    return "\n".join(lines) or "На сегодня больше ничего нет.", None


def view_prayers(profile) -> tuple[str, dict | None]:
    day = _today(profile)
    prayers = [e for e in _events(profile, day, day) if _is_prayer(e.title) and e.id]
    if not prayers:
        return "Сегодня в расписании нет намазов.", None
    done = sum(e.status == "DONE" for e in prayers)
    rows = [
        [
            {
                "text": f"{STATUS_ICON.get(e.status, '⬜')} {_prayer_name(e.title)} "
                f"· {_hm(e.start_at, profile)}",
                "callback_data": f"nz:{e.id}",
            }
        ]
        for e in prayers
    ]
    return f"🕌 Намазы сегодня: {done}/{len(prayers)}\nНажми, чтобы отметить или снять отметку.", {
        "inline_keyboard": rows
    }


def view_week(profile) -> tuple[str, None]:
    today = _today(profile)
    monday = today - timedelta(days=today.weekday())
    now = datetime.now(_tz(profile))
    items = [e for e in _events(profile, monday, today) if _is_prayer(e.title) and e.start_at <= now]
    lines = ["📊 Неделя: намазы"]
    total = done = full_days = 0
    for i in range((today - monday).days + 1):
        d = monday + timedelta(days=i)
        day_items = [e for e in items if e.start_at.astimezone(_tz(profile)).date() == d]
        if not day_items:
            continue
        marks = "".join(STATUS_ICON.get(e.status, "⬜") for e in day_items)
        n = sum(e.status == "DONE" for e in day_items)
        total, done, full_days = total + len(day_items), done + n, full_days + (n == len(day_items))
        lines.append(f"{WEEKDAYS[d.weekday()]} {marks} {n}/{len(day_items)}")
    if total == 0:
        return "На этой неделе намазов в расписании нет.", None
    lines.append(f"Итого {done}/{total} ({round(done * 100 / total)}%), полных дней: {full_days}")
    lines += streak_lines(profile)
    return "\n".join(lines), None


def view_tasks(profile) -> tuple[str, dict | None]:
    from django.db.models import Case, IntegerField, Value, When

    from apps.tasks.models import OPEN_STATUSES, Task

    rank = Case(
        When(priority="URGENT", then=Value(0)),
        When(priority="HIGH", then=Value(1)),
        When(priority="MEDIUM", then=Value(2)),
        default=Value(3),
        output_field=IntegerField(),
    )
    qs = Task.objects.filter(user=profile.user, deleted_at__isnull=True, status__in=OPEN_STATUSES)
    tasks = list(qs.annotate(rank=rank).order_by("rank", "due_at", "created_at")[:10])
    if not tasks:
        return "📥 Открытых задач нет.\nНапиши боту любой текст — он станет задачей во входящих.", None
    rows = [[{"text": f"✅ {t.title[:60]}", "callback_data": f"tk:{t.id}"}] for t in tasks]
    more = qs.count() - len(tasks)
    text = "📥 Задачи (нажми, чтобы выполнить)" + (f"\nЕщё {more} — в приложении." if more > 0 else "")
    return text + "\nЛюбой текст боту = новая задача.", {"inline_keyboard": rows}


def view_profile(profile) -> tuple[str, dict]:
    text = (
        f"⚙️ Профиль\nИмя: {profile.display_name}\nЯзык: {LANGS.get(profile.language, profile.language)}\n"
        f"Часовой пояс: {profile.timezone}\n"
        f"День: {profile.day_start_time:%H:%M}–{profile.day_end_time:%H:%M}"
    )
    markup = {
        "inline_keyboard": [
            [{"text": "✏️ Изменить имя", "callback_data": "pf:name"}],
            [
                {
                    "text": ("• " if profile.language == code else "") + name,
                    "callback_data": f"pf:lang:{code}",
                }
                for code, name in LANGS.items()
            ],
            [
                {
                    "text": f"{'✅' if profile.telegram_morning else '⬜'} Утренний план",
                    "callback_data": "pf:morning",
                },
                {
                    "text": f"{'✅' if profile.telegram_evening else '⬜'} Вечерний итог",
                    "callback_data": "pf:evening",
                },
            ],
            [{"text": "🔕 Отвязать Telegram", "callback_data": "pf:unlink"}],
        ]
    }
    return text, markup


def _open_tasks(profile, limit: int):
    from apps.tasks.models import OPEN_STATUSES, Task

    order = {"URGENT": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    qs = Task.objects.filter(user=profile.user, deleted_at__isnull=True, status__in=OPEN_STATUSES)
    return sorted(qs[:200], key=lambda t: (order.get(t.priority, 9), t.created_at))[:limit]


DEADLINE_DAYS = 3  # how far ahead the morning plan warns about due tasks


def _deadlines(profile) -> list[str]:
    """Overdue, today and the next DEADLINE_DAYS days, nearest first."""
    from apps.tasks.models import OPEN_STATUSES, Task

    today = _today(profile)
    horizon = datetime.combine(
        today + timedelta(days=DEADLINE_DAYS + 1), datetime.min.time(), tzinfo=_tz(profile)
    )
    start = datetime.combine(today, datetime.min.time(), tzinfo=_tz(profile))
    open_due = Task.objects.filter(user=profile.user, deleted_at__isnull=True, status__in=OPEN_STATUSES)
    overdue = list(open_due.filter(due_at__lt=start).order_by("-due_at")[:3])  # the most recent ones
    soon = list(open_due.filter(due_at__gte=start, due_at__lt=horizon).order_by("due_at")[:6])
    tasks = [*overdue, *soon]
    out = []
    for t in tasks:
        days = (t.due_at.astimezone(_tz(profile)).date() - today).days
        when = (
            "просрочено"
            if days < 0
            else "сегодня"
            if days == 0
            else "завтра"
            if days == 1
            else f"через {days} дн"
        )
        out.append(f"{'🔴' if days <= 0 else '🟡'} {t.title} — {when}")
    return out


def view_morning(profile) -> tuple[str, dict | None]:
    plan, _ = view_today(profile)
    lines = [f"☀️ Доброе утро, {profile.display_name}!", plan]
    focus = _focus(profile)
    if focus:
        lines.append(f"🗂 Проект недели: {focus.title}")
    from apps.notifications import growth

    lines.append(growth.phrase_of_day(_today(profile)))
    book = growth.current_book(profile)
    if book:
        lines.append(growth.book_text(book).split("\n")[0])
    deadlines = _deadlines(profile)
    if deadlines:
        lines.append("⏳ Сроки:")
        lines += deadlines
    top = _open_tasks(profile, 3)
    if top:
        lines.append("Главное из задач:")
        lines += [f"· {t.title}" for t in top]
    more, rows = _extra(MORNING, profile)
    lines += more
    return "\n".join(lines), ({"inline_keyboard": rows} if rows else None)


# Tracked kinds of blocks, found by title as the schedule names them.
KINDS = [
    ("🕌", "Намазы", ("Намаз", "Жума")),
    ("🗣", "English", ("English",)),
    ("💻", "Проекты", ("Проекты",)),
    ("📚", "Домашка", ("Домашка",)),
    ("🚶", "Прогулки", ("Прогулка", "Утренняя прогулка", "Вечерняя прогулка", "Выход")),
    ("📖", "Чтение", ("Чтение",)),
    ("🎸", "Гитара", ("Гитара",)),
]
STREAK_DAYS = 90  # how far back streaks and records look


def kind_of(title: str) -> int | None:
    return next((i for i, (_, _, prefixes) in enumerate(KINDS) if title.startswith(prefixes)), None)


def _ref(e) -> str:
    """Callback reference that toggles an event or a series occurrence."""
    return f"ne:{e.id}" if e.id else f"nq:{e.occurrence_key}"


def streaks(profile) -> list[tuple[int, int, int]]:
    """(kind, current, best) in days. A day counts when every block of that kind is done; days
    without such blocks are skipped; today only adds once it is complete, it never breaks a run."""
    today = _today(profile)
    by_day: dict[int, dict[date, list[bool]]] = {}
    for e in _events(profile, today - timedelta(days=STREAK_DAYS), today):
        k = kind_of(e.title)
        if k is not None and not e.all_day:
            by_day.setdefault(k, {}).setdefault(e.start_at.astimezone(_tz(profile)).date(), []).append(
                e.status == "DONE"
            )
    out = []
    for k, days in sorted(by_day.items()):
        best = run = 0
        for d in sorted(days):
            if all(days[d]):
                run += 1
                best = max(best, run)
            elif d != today:
                run = 0
        out.append((k, run, best))  # run is the current streak: an unfinished today never reset it
    return out


def streak_lines(profile) -> list[str]:
    lines = []
    for k, current, best in streaks(profile):
        if best == 0:
            continue  # nothing done yet for this kind: an empty "0 days" line is just noise
        icon, name, _ = KINDS[k]
        fire = "🔥" if current >= 3 else ""
        record = " — рекорд!" if current and current == best and current >= 2 else f" (рекорд {best})"
        lines.append(f"{icon} {name}: {current} дн{fire}{record}")
    return ["🔥 Серии:", *lines] if lines else ["🔥 Серии начнутся с первой отметки «Выполнено»."]


def view_evening(profile) -> tuple[str, dict | None]:
    from apps.tasks.models import Task

    day = _today(profile)
    now = datetime.now(_tz(profile))
    items = [e for e in _events(profile, day, day) if not e.all_day and kind_of(e.title) is not None]
    prayers = [e for e in items if kind_of(e.title) == 0]
    blocks = [e for e in items if kind_of(e.title) != 0]
    start = datetime.combine(day, datetime.min.time(), tzinfo=_tz(profile))
    finished = Task.objects.filter(user=profile.user, completed_at__gte=start).count()
    lines = [
        f"🌙 Итог дня {day:%d.%m}",
        f"🕌 Намазы: {sum(e.status == 'DONE' for e in prayers)}/{len(prayers)}",
        f"🧩 Блоки: {sum(e.status == 'DONE' for e in blocks)}/{len(blocks)}",
        f"📥 Задач выполнено: {finished}",
        *streak_lines(profile),
    ]
    open_ones = [e for e in items if e.status == "PLANNED" and e.start_at <= now]
    markup = None
    if open_ones:
        lines.append("Не отмечено — нажми, что сделал:")
        markup = {
            "inline_keyboard": [
                [{"text": f"⬜ {_hm(e.start_at, profile)} {e.title[:40]}", "callback_data": _ref(e)}]
                for e in open_ones[:12]
            ]
        }
    more, extra_rows = _extra(EVENING, profile)
    lines += more
    if extra_rows:
        markup = {"inline_keyboard": [*(markup or {}).get("inline_keyboard", []), *extra_rows]}
    if profile.telegram_morning:
        lines.append(f"Завтра в {profile.day_start_time:%H:%M} пришлю план.")
    lines.append("Спокойной ночи!")
    return "\n".join(lines), markup


def send_digests(moment: datetime | None = None) -> int:
    """Called every minute: the morning plan at day_start_time, the summary 30 min before day_end_time."""
    from django.conf import settings

    from apps.accounts.models import UserProfile

    if not settings.TELEGRAM_BOT_TOKEN:
        return 0
    sent = 0
    for profile in UserProfile.objects.select_related("user").exclude(telegram_chat_id=""):
        now = (moment or datetime.now(ZoneInfo("UTC"))).astimezone(_tz(profile))
        evening_at = (datetime.combine(now.date(), profile.day_end_time) - timedelta(minutes=30)).strftime(
            "%H:%M"
        )
        for kind, enabled, at, view in (
            ("morning", profile.telegram_morning, profile.day_start_time.strftime("%H:%M"), view_morning),
            ("evening", profile.telegram_evening, evening_at, view_evening),
            ("review", profile.telegram_evening and now.weekday() == 6, REVIEW_AT, _review),
            (
                "month",
                profile.telegram_morning and now.day == 1,
                _plus(profile.day_start_time, 1),
                _last_month,
            ),
        ):
            done = f"tg:digest:{kind}:{profile.pk}:{now.date()}"
            start = datetime.combine(now.date(), time.fromisoformat(at), tzinfo=now.tzinfo)
            if not enabled or not (start <= now < start + DIGEST_WINDOW) or cache.get(done):
                continue
            if not cache.add(f"{done}:lock", 1, 120):  # another run is sending it right now
                continue
            try:
                body, markup = view(profile)
                _send(profile.telegram_chat_id, body, markup or MENU)
                cache.set(done, 1, 2 * 86400)  # only after it went out: a failure is retried next minute
                sent += 1
                if kind == "review":  # the week's project comes right after the review
                    focus_body, focus_markup = view_focus(profile)
                    _send(profile.telegram_chat_id, focus_body, focus_markup or MENU)
            except NET_ERRORS as e:
                log.warning("digest %s for %s failed: %s", kind, profile.pk, e)
            finally:
                cache.delete(f"{done}:lock")
    return sent


# Short-window ideas, in the order "another" cycles through them.
QUICK = [
    "📖 10 страниц «Скотного двора»",
    "🗣 5 минут английского: перескажи свой день вслух",
    "🚶 10 минут пройтись без телефона",
    "📥 Разобрать входящие задачи",
    "💧 Вода и разминка шеи и спины",
]
DEEP_MINUTES = 25  # a free window this long gets a real task
REVIEW_AT = "20:00"  # Sunday, matches the "Недельный обзор" block


def _plus(t, minutes: int) -> str:
    return (datetime.combine(date(2000, 1, 1), t) + timedelta(minutes=minutes)).strftime(
        "%H:%M"
    )  # clock math only


def _last_month(profile):
    from apps.notifications.growth import view_month

    first = (_today(profile).replace(day=1) - timedelta(days=1)).replace(day=1)
    return view_month(profile, first)


def _review(profile):
    from apps.notifications.review import view_review

    return view_review(profile)


def _focus(profile):
    from apps.goals.services import focus_get

    return focus_get(user=profile.user, today=_today(profile))


def _task_for(profile, minutes: int, skip: int):
    """The open task that fits a window: focus project first, then priority, then age."""
    from apps.goals.models import GoalTask

    focus = _focus(profile)
    linked = set(GoalTask.objects.filter(goal=focus).values_list("task_id", flat=True)) if focus else set()
    fits = [t for t in _open_tasks(profile, 50) if not t.estimated_minutes or t.estimated_minutes <= minutes]
    fits.sort(key=lambda t: t.id not in linked)  # stable: keeps the priority order inside each group
    return fits[skip] if skip < len(fits) else None


def view_now(profile, skip: int = 0) -> tuple[str, dict | None]:
    now = datetime.now(_tz(profile))
    day = now.date()
    items = [e for e in _events(profile, day, day + timedelta(days=1)) if not e.all_day and e.end_at > now]
    current = [e for e in items if e.start_at <= now]
    upcoming = [e for e in items if e.start_at > now]
    focus = _focus(profile)
    again = {"inline_keyboard": [[{"text": "🔄 Другое", "callback_data": f"nw:{skip + 1}"}]]}

    if any(e.title.startswith("Проекты") for e in current) and focus:
        task = _task_for(profile, 120, skip)
        lines = [f"💻 Сейчас блок проектов: {focus.title}"]
        if task:
            lines.append(f"Сделай: {task.title}")
            again["inline_keyboard"][0].insert(0, {"text": "✅ Сделал", "callback_data": f"tk:{task.id}"})
        else:
            lines.append("Задач у проекта нет. Напиши «+ что сделать» — добавлю в проект.")
        return "\n".join(lines), again
    if current:
        e = current[0]
        nxt = f"\nДальше: {_hm(upcoming[0].start_at, profile)} {upcoming[0].title}" if upcoming else ""
        return f"▶️ Сейчас: {e.title} (до {_hm(e.end_at, profile)}).{nxt}", None

    day_end = datetime.combine(day, profile.day_end_time, tzinfo=_tz(profile))
    until = min([upcoming[0].start_at, day_end]) if upcoming else day_end
    minutes = int((until - now).total_seconds() // 60)
    if minutes <= 0:
        return "🌙 День закончился. Отдыхай — завтра утром пришлю план.", None
    head = f"🕐 Свободно {minutes} мин" + (
        f" (до {upcoming[0].title})" if upcoming and upcoming[0].start_at == until else ""
    )
    task = _task_for(profile, minutes, skip) if minutes >= DEEP_MINUTES else None
    if task:
        tag = f" · {focus.title}" if focus else ""
        again["inline_keyboard"][0].insert(0, {"text": "✅ Сделал", "callback_data": f"tk:{task.id}"})
        return f"{head}\n🎯 Сделай: {task.title}{tag}", again
    return f"{head}\n{QUICK[skip % len(QUICK)]}", again


def view_focus(profile) -> tuple[str, dict | None]:
    from apps.goals.models import Goal
    from apps.goals.services import focus_week_start

    today = _today(profile)
    monday = focus_week_start(today)
    projects = list(
        Goal.objects.filter(
            user=profile.user, deleted_at__isnull=True, status="ACTIVE", category__system_key="work"
        ).order_by("title")[:20]
    )
    if not projects:
        return "Проектов нет. Добавь цель в категории «Работа» в приложении.", None
    from apps.goals.models import WeeklyFocus

    chosen = WeeklyFocus.objects.filter(user=profile.user, week_start=monday).select_related("goal").first()
    current = chosen.goal if chosen else None
    head = f"🗂 Проект на неделю с {monday:%d.%m}" + (f"\nВыбран: {current.title}" if current else "")
    rows = [
        [
            {
                "text": ("• " if current and p.id == current.id else "") + p.title[:40],
                "callback_data": f"fc:{p.id}",
            }
        ]
        for p in projects
    ]
    return head + "\nВыбери один — блоки «Проекты» на неделе будут про него.", {"inline_keyboard": rows}


def view_status() -> tuple[str, None]:
    from apps.notifications.health import status_text

    return status_text(), None


def view_help(profile) -> tuple[str, None]:
    lines = ["ℹ️ Команды"] + [f"/{c['command']} — {c['description']}" for c in COMMANDS]
    lines += [
        "",
        "Просто напиши: «сдать лабу в пятницу» — задача, «+ …» — задача проекта, «-300 такси» — трата,",
        "«билеты ASD 5», «коран 5», «стр 15», «? вопрос» — ИИ, голосовое — как текст.",
    ]
    return "\n".join(lines), None


VIEWS = {
    "/help": view_help,
    NOW: view_now,
    "/now": view_now,
    "/focus": view_focus,
    "/review": lambda profile: _review(profile),
    TODAY: view_today,
    "/today": view_today,
    NEXT: view_next,
    "/next": view_next,
    PRAYERS: view_prayers,
    "/namaz": view_prayers,
    WEEK: view_week,
    "/week": view_week,
    TASKS: view_tasks,
    "/tasks": view_tasks,
    PROFILE: view_profile,
    "/profile": view_profile,
    "/status": lambda profile: view_status(),
}


# --- updates --------------------------------------------------------------------------


def _task_fields(profile, text: str) -> dict[str, Any]:
    from apps.notifications.parse import parse_due

    title, day, at = parse_due(text.strip(), _today(profile))
    fields: dict[str, Any] = {"title": title[:300]}
    if day and at:
        fields["due_at"] = datetime.combine(day, at, tzinfo=_tz(profile))
    elif day:
        fields["due_date"] = day
    return fields


def _due_label(task, profile) -> str:
    if not task.due_at:
        return ""
    local = task.due_at.astimezone(_tz(profile))
    when = f"{WEEKDAYS[local.weekday()]} {local:%d.%m}"
    return f"\n⏳ Срок: {when}" + (f" {_hm(task.due_at, profile)}" if task.due_has_time else "")


def _await_key(chat_id: Any) -> str:
    return f"tg:await-name:{chat_id}"


def handle_message(msg: dict) -> None:
    from apps.accounts.services import profile_update
    from apps.tasks.services import task_create

    chat_id = msg["chat"]["id"]
    text = str(msg.get("text", "")).strip()
    profile = _profile(chat_id)
    if profile is not None and msg.get("voice"):
        from apps.notifications import voice

        try:
            text = voice.transcribe(msg["voice"]["file_id"])
        except voice.VoiceError as e:
            log.warning("voice from %s failed: %s", chat_id, e)
            reason = (
                "на OpenRouter закончились кредиты для распознавания речи"
                if "HTTP 402" in str(e)
                else "не получилось разобрать"
            )
            _send(chat_id, f"🎙 Голосовое: {reason}. Пока напиши текстом.", MENU)
            return
        _send(chat_id, f"🎙 «{text}»")
    if profile is None:
        _send(chat_id, f"Ваш chat ID: {chat_id}\nВставьте его в LifeOS: Настройки → Профиль → Telegram.")
        return
    if text.startswith("/start") or text == "/menu":
        _send(chat_id, f"Ассалому алейкум, {profile.display_name}! Меню внизу.", MENU)
        return
    command = text.split("@")[0]
    if command in VIEWS:
        cache.delete(_await_key(chat_id))
        body, markup = VIEWS[command](profile)
        _send(chat_id, body, markup or MENU)
        return
    if not text:
        return  # stickers, photos: nothing to do
    if m := re.fullmatch(r"(?:/read|стр\.?|📖)\s*(\d{1,4})", text, re.I):
        from apps.notifications import growth

        _send(chat_id, growth.add_pages(profile, int(m.group(1))), MENU)
        return
    if text.split("@")[0] == "/read":
        from apps.notifications import growth

        book = growth.current_book(profile)
        _send(chat_id, growth.book_text(book) if book else "Книги нет: /book Название 120", MENU)
        return
    if text.startswith("/book"):
        from apps.notifications import growth

        m = re.fullmatch(r"/book(?:@\S+)?\s+(.+?)\s+(\d{1,4})", text)
        if not m:
            _send(chat_id, "Формат: /book Скотный двор 120 — название и число страниц.", MENU)
            return
        book = growth.start_book(profile, m.group(1).strip()[:200], int(m.group(2)))
        _send(chat_id, f"📚 Новая книга!\n{growth.book_text(book)}\nПрочитал — пиши «стр 15».", MENU)
        return
    if cache.get(_await_key(chat_id)):
        cache.delete(_await_key(chat_id))
        try:
            profile = profile_update(user=profile.user, data={"display_name": text[:80]})
        except ValidationError:
            _send(chat_id, "Не получилось сохранить имя.", MENU)
            return
        _send(chat_id, f"Имя изменено: {profile.display_name}", MENU)
        return
    from common.exceptions import LifeOSError

    for pattern, handler in MESSAGES:
        if m := pattern.fullmatch(text):
            try:
                body, markup = handler(profile, m)
            except LifeOSError as e:
                log.info("bot input rejected: %s", e)
                body, markup = "Не получилось — проверь формат. Все команды: /help", None
            _send(chat_id, body, markup or MENU)
            return
    if text.startswith("/"):
        _send(chat_id, "Не знаю такую команду. Все команды: /help", MENU)
        return
    if text.startswith("+") and text[1:].strip():
        from apps.goals.services import goal_link_task

        focus = _focus(profile)
        if focus is None:
            _send(chat_id, "Сначала выбери проект недели: /focus", MENU)
            return
        task = task_create(user=profile.user, **_task_fields(profile, text[1:]))
        goal_link_task(user=profile.user, goal=focus, task=task)
        _send(chat_id, f"💻 В проект «{focus.title}»: {task.title}{_due_label(task, profile)}", MENU)
        return
    task = task_create(user=profile.user, inbox=True, **_task_fields(profile, text))
    _send(chat_id, f"📥 Во входящих: {task.title}{_due_label(task, profile)}", MENU)


def celebrate(profile, title: str) -> str:
    """Answer for a done mark: a cheer when it completes the day or sets a record."""
    k = kind_of(title)
    if k is None:
        return "✅ Отмечено: выполнено"
    icon, name, _ = KINDS[k]
    day = _today(profile)
    same = [e for e in _events(profile, day, day) if kind_of(e.title) == k and not e.all_day]
    if not same or not all(e.status == "DONE" for e in same):
        return "✅ Отмечено: выполнено"
    current, best = next(((c, b) for kk, c, b in streaks(profile) if kk == k), (1, 1))
    if k == 0:
        return f"🎉 Все намазы за сегодня! Серия {current} дн" + (" — рекорд!" if current == best > 1 else "")
    return f"🔥 {icon} {name}: серия {current} дн" + (" — рекорд!" if current == best > 1 else "")


def handle_callback(cb: dict) -> None:
    from apps.accounts.services import profile_update
    from apps.schedule.models import Event
    from apps.schedule.services import event_set_status
    from apps.tasks.models import Task
    from apps.tasks.services import task_complete

    msg = cb.get("message") or {}
    chat_id = str(msg.get("chat", {}).get("id", ""))
    profile = _profile(chat_id) if chat_id else None
    parts = str(cb.get("data", "")).split(":")
    answer, after = "Не удалось отметить", None

    def own_event(event_id: str):
        return Event.objects.filter(id=event_id, user=profile.user, deleted_at__isnull=True).first()

    def set_occurrence(series_id: str, epoch: str, status: str | None) -> str | None:
        """Status of one series occurrence (an override is created on first change)."""
        from apps.schedule.models import EventSeries
        from apps.schedule.services import occurrence_edit

        series = EventSeries.objects.filter(id=series_id, user=profile.user, deleted_at__isnull=True).first()
        if series is None or not epoch.isdigit():
            return None
        start = datetime.fromtimestamp(int(epoch), ZoneInfo("UTC"))
        current = Event.objects.filter(
            series=series, original_start_at=start, deleted_at__isnull=True
        ).first()
        if status is None:  # toggle
            status = "PLANNED" if current is not None and current.status == "DONE" else "DONE"
        occurrence_edit(
            user=profile.user, series=series, original_start=start, data={"status": status}, force=True
        )
        return status

    if profile is not None and len(parts) >= 2:
        kind = parts[0]
        if kind == "ev" and len(parts) == 3 and parts[2] in ("DONE", "MISSED"):
            event = own_event(parts[1])
            if event is not None:
                event_set_status(user=profile.user, event=event, status=parts[2])
                answer = celebrate(profile, event.title) if parts[2] == "DONE" else "❌ Отмечено: пропущено"
                after = (f"{msg.get('text', '')}\n{answer}", None)  # text without buttons
        elif kind == "oc" and len(parts) == 4 and parts[3] in ("DONE", "MISSED"):
            if set_occurrence(parts[1], parts[2], parts[3]):
                answer = "✅ Отмечено: выполнено" if parts[3] == "DONE" else "❌ Отмечено: пропущено"
                after = (f"{msg.get('text', '')}\n{answer}", None)
        elif kind == "nq" and len(parts) == 3:
            new = set_occurrence(parts[1], parts[2], None)
            if new:
                answer = "✅ Выполнено" if new == "DONE" else "Отметка снята"
                after = view_evening(profile)
        elif kind == "nz":
            event = own_event(parts[1])
            if event is not None:
                new = "PLANNED" if event.status == "DONE" else "DONE"
                event_set_status(user=profile.user, event=event, status=new)
                answer = celebrate(profile, event.title) if new == "DONE" else "Отметка снята"
                after = view_prayers(profile)
        elif kind == "ne":
            event = own_event(parts[1])
            if event is not None:
                new = "PLANNED" if event.status == "DONE" else "DONE"
                event_set_status(user=profile.user, event=event, status=new)
                answer = celebrate(profile, event.title) if new == "DONE" else "Отметка снята"
                after = view_evening(profile)
        elif kind == "tk":
            task = Task.objects.filter(id=parts[1], user=profile.user, deleted_at__isnull=True).first()
            if task is not None and task.status != "COMPLETED":
                task_complete(user=profile.user, task=task)
                answer, after = f"✅ {task.title[:40]}", view_tasks(profile)
        elif kind == "ad" and len(parts) == 3 and parts[1].isdigit() and parts[2] in ("move", "short"):
            from apps.notifications.review import adapt

            k = int(parts[1])
            if 0 < k < len(KINDS):
                n = adapt(profile, k, parts[2])
                what = "на вечер" if parts[2] == "move" else "короче"
                answer = f"{KINDS[k][1]}: {n} блоков {what}" if n else "Нечего менять"
                after = (f"{msg.get('text', '')}\n✔️ {KINDS[k][1]} — {what}: изменено {n}", None)
        elif kind == "nw" and parts[1].isdigit():
            answer, after = "🔄", view_now(profile, skip=int(parts[1]))
        elif kind == "fc":
            from apps.goals.models import Goal
            from apps.goals.services import focus_set

            goal = Goal.objects.filter(id=parts[1], user=profile.user, deleted_at__isnull=True).first()
            if goal is not None:
                monday = focus_set(user=profile.user, goal=goal, today=_today(profile))
                answer = f"🗂 {goal.title[:40]} — с {monday:%d.%m}"
                after = view_focus(profile)
        elif parts == ["pf", "name"]:
            cache.set(_await_key(chat_id), 1, AWAIT_TTL)
            answer = "Напиши новое имя одним сообщением"
        elif kind == "pf" and len(parts) == 3 and parts[1] == "lang" and parts[2] in LANGS:
            profile = profile_update(user=profile.user, data={"language": parts[2]})
            answer, after = f"Язык: {LANGS[parts[2]]}", view_profile(profile)
        elif kind == "pf" and parts[1] in ("morning", "evening") and len(parts) == 2:
            field = f"telegram_{parts[1]}"
            profile = profile_update(user=profile.user, data={field: not getattr(profile, field)})
            on = getattr(profile, field)
            answer = ("Утренний план" if parts[1] == "morning" else "Вечерний итог") + (
                " включён" if on else " выключен"
            )
            after = view_profile(profile)
        elif kind == "sn":
            from apps.notifications.models import Notification
            from apps.notifications.tasks import send_telegram

            n = Notification.objects.filter(id=parts[1], user=profile.user).first()
            if n is not None:
                send_telegram.apply_async((str(n.id),), countdown=600)
                answer = "Напомню через 10 минут"
                after = (f"{msg.get('text', '')}\n⏰ Отложено на 10 минут", None)
        elif parts == ["pf", "unlink"]:
            answer = "Точно отвязать?"
            after = (
                "🔕 Отвязать Telegram? Напоминания перестанут приходить.",
                {"inline_keyboard": [[{"text": "Да, отвязать", "callback_data": "pf:unlink:yes"}]]},
            )
        elif parts == ["pf", "unlink", "yes"]:
            profile_update(user=profile.user, data={"telegram_chat_id": ""})
            answer = "Telegram отвязан"
            after = ("🔕 Telegram отвязан. Напоминаний больше не будет. /start — снова узнать chat ID.", None)

    if profile is not None and answer == "Не удалось отметить" and parts[0] in CALLBACKS:
        answer, after = CALLBACKS[parts[0]](profile, parts, msg)

    # answer first: it stops the button spinner; the change is already saved either way
    try:
        telegram.call("answerCallbackQuery", {"callback_query_id": cb["id"], "text": answer}, retries=1)
    except NET_ERRORS as e:  # "query is too old" on a slow link: still redraw the message below
        log.warning("answerCallbackQuery failed: %s", e)
    if after is not None and msg.get("message_id"):
        _edit(chat_id, msg["message_id"], after[0], after[1])


def handle_update(update: dict) -> None:
    if update.get("message"):
        handle_message(update["message"])
    elif update.get("callback_query"):
        handle_callback(update["callback_query"])


def setup_commands() -> None:
    telegram.call("setMyCommands", {"commands": COMMANDS}, retries=1)
