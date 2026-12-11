"""Exams with planned preparation, money, sleep ratings, Quran pages and people."""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Sum

from apps.accounts.models import Category, User
from apps.life.models import Budget, Contact, Exam, Expense, ExpenseCategory, Income, SleepRating
from common.exceptions import DomainValidationError

M = timedelta(minutes=1)
BUSY_TYPES = {"FIXED", "BUFFER", "FOCUS"}
PREP = "Подготовка"
QURAN_UNIT = "Коран"
QURAN_PAGES = 604  # the Madinah mushaf


def _tz(user: User) -> ZoneInfo:
    return ZoneInfo(user.profile.timezone)


def today(user: User) -> date:
    return datetime.now(_tz(user)).date()


# --- exams ------------------------------------------------------------------------------


def _free_slot(user: User, day: date, minutes: int) -> tuple[datetime, datetime] | None:
    """First gap of `minutes` between an hour after waking and an hour before the day ends."""
    from apps.schedule.selectors import events_in_range

    tz = _tz(user)
    lo = datetime.combine(day, time.min, tzinfo=tz)
    busy = [
        (e.start_at, e.end_at)
        for e in events_in_range(user, lo, lo + timedelta(days=1), include_cancelled=False)
        if not e.all_day and (e.time_type in BUSY_TYPES or e.title.startswith(("Намаз", "Жума")))
    ]
    t = datetime.combine(day, user.profile.day_start_time, tzinfo=tz) + 60 * M
    end = datetime.combine(day, user.profile.day_end_time, tzinfo=tz) - 60 * M
    while t + minutes * M <= end:
        hits = [b for a, b in busy if a < t + minutes * M and t < b]
        if not hits:
            return t, t + minutes * M
        t = max(hits)
    return None


def plan_preparation(user: User, exam: Exam) -> int:
    """Put one preparation block a day in the free time before the exam. Returns blocks made."""
    from apps.schedule.models import Event
    from apps.schedule.services import event_create

    title = f"{PREP} · {exam.subject}"
    study = Category.objects.filter(user=user, system_key="study").first()
    first = max(today(user), exam.date - timedelta(days=exam.prep_days))
    made = 0
    day = first
    while day < exam.date:
        lo = datetime.combine(day, time.min, tzinfo=_tz(user))
        exists = Event.objects.filter(
            user=user,
            deleted_at__isnull=True,
            title=title,
            start_at__gte=lo,
            start_at__lt=lo + timedelta(days=1),
        ).exists()
        # the last two days before the exam get twice the time when it fits
        minutes = exam.prep_minutes * (2 if (exam.date - day).days <= 2 else 1)
        slot = (
            None if exists else (_free_slot(user, day, minutes) or _free_slot(user, day, exam.prep_minutes))
        )
        if slot:
            event_create(
                user=user,
                data={
                    "title": title,
                    "category": study,
                    "time_type": "FOCUS",
                    "timezone": user.profile.timezone,
                    "start_at": slot[0],
                    "end_at": slot[1],
                    "reminder_minutes": 0,
                    "description": (
                        f"Экзамен {exam.date:%d.%m}. Отметь «Выполнено» и запиши билеты: "
                        f"«билеты {exam.subject} 5»."
                    ),
                },
                force=True,
            )
            made += 1
        day += timedelta(days=1)
    return made


@transaction.atomic
def exam_add(user: User, subject: str, day: date, tickets: int = 0) -> tuple[Exam, int]:
    subject = subject.strip()[:120]
    if not subject:
        raise DomainValidationError(details={"subject": ["Subject is required."]})
    if day < today(user):
        raise DomainValidationError(details={"date": ["The exam date is in the past."]})
    _unique_subject(user, subject)
    exam = Exam.objects.create(user=user, subject=subject, date=day, tickets_total=tickets)
    _exam_day_event(user, exam)
    return exam, plan_preparation(user, exam)


def _unique_subject(user: User, subject: str, exclude=None) -> None:
    """Preparation blocks are found by «Подготовка · <subject>», so two upcoming exams can't share it."""
    qs = Exam.objects.filter(user=user, subject__iexact=subject, date__gte=today(user))
    if qs.exclude(id=exclude).exists():
        raise DomainValidationError(
            details={"subject": ["An upcoming exam with this subject exists; name it differently."]}
        )


def _exam_day_event(user: User, exam: Exam) -> None:
    from apps.schedule.services import event_create

    tz = _tz(user)
    event_create(
        user=user,
        data={
            "title": f"📝 Экзамен · {exam.subject}",
            "category": Category.objects.filter(user=user, system_key="study").first(),
            "time_type": "FIXED",
            "timezone": user.profile.timezone,
            "all_day": True,
            "start_at": datetime.combine(exam.date, time.min, tzinfo=tz),
            "end_at": datetime.combine(exam.date + timedelta(days=1), time.min, tzinfo=tz),
        },
        force=True,
    )


def exam_find(user: User, text: str) -> Exam | None:
    """By a subject prefix, case-insensitive, among upcoming exams."""
    upcoming = Exam.objects.filter(user=user, date__gte=today(user))
    needle = text.strip().lower()
    return next((e for e in upcoming if e.subject.lower().startswith(needle)), None) or next(
        (e for e in upcoming if needle in e.subject.lower()), None
    )


def tickets_add(user: User, exam: Exam, n: int) -> Exam:
    exam.tickets_done = (
        min(exam.tickets_done + n, exam.tickets_total) if exam.tickets_total else exam.tickets_done + n
    )
    exam.save(update_fields=["tickets_done", "updated_at"])
    return exam


def exam_events(user: User, exam: Exam, *, prep_only: bool = False):
    """This exam's day event and its preparation blocks from today on."""
    from apps.schedule.models import Event

    tz = _tz(user)
    day_start = datetime.combine(exam.date, time.min, tzinfo=tz)
    events = Event.objects.filter(user=user, deleted_at__isnull=True)
    lo = max(today(user), exam.date - timedelta(days=exam.prep_days))
    prep = events.filter(
        title=f"{PREP} · {exam.subject}",
        start_at__gte=datetime.combine(lo, time.min, tzinfo=tz),
        start_at__lt=day_start,
    ).order_by("start_at")
    if prep_only:
        return list(prep)
    # only this exam's own day event, not one of a same-named exam on another date
    targets = list(events.filter(title=f"📝 Экзамен · {exam.subject}", all_day=True, start_at=day_start))
    twin = Exam.objects.filter(user=user, subject=exam.subject).exclude(id=exam.id).exists()
    return targets + ([] if twin else list(prep))  # prep blocks carry no exam id


def _drop_events(user: User, exam: Exam) -> None:
    """Delete the exam's events; preparation blocks already done stay as history."""
    from apps.schedule.services import event_delete

    for event in exam_events(user, exam):
        if event.status != "DONE":
            event_delete(user=user, event=event)


@transaction.atomic
def exam_delete(user: User, exam: Exam) -> None:
    """Drop the exam with its exam-day event and the preparation blocks still ahead."""
    _drop_events(user, exam)
    exam.delete()


@transaction.atomic
def exam_update(user: User, exam: Exam, data: dict) -> int:
    """Change subject/date/tickets/prep; a new subject, date or prep plan re-plans the schedule."""
    data = {k: v for k, v in data.items() if v != getattr(exam, k)}  # only real changes
    if "subject" in data:
        data["subject"] = data["subject"].strip()[:120]
        if not data["subject"]:
            raise DomainValidationError(details={"subject": ["Subject is required."]})
        _unique_subject(user, data["subject"], exclude=exam.id)
    if "date" in data and data["date"] < today(user):
        raise DomainValidationError(details={"date": ["The exam date is in the past."]})
    replan = any(k in data for k in ("subject", "date", "prep_minutes", "prep_days"))
    if replan:
        _drop_events(user, exam)
    for k, v in data.items():
        setattr(exam, k, v)
    if exam.tickets_total:
        exam.tickets_done = min(exam.tickets_done, exam.tickets_total)
    exam.save()
    if not replan:
        return 0
    _exam_day_event(user, exam)
    return plan_preparation(user, exam)


def extend_all_preparation() -> int:
    """Re-plan days that had no free slot yet (the schedule fills in over time)."""
    from common.time import now

    upcoming = Exam.objects.filter(date__gt=now().date()).select_related("user__profile")
    return sum(plan_preparation(e.user, e) for e in upcoming)


# --- money ------------------------------------------------------------------------------

KEYWORDS = {
    ExpenseCategory.FOOD: (
        "обед",
        "ужин",
        "завтрак",
        "еда",
        "кафе",
        "продукт",
        "магазин",
        "шаурм",
        "кофе",
        "чай",
        "самса",
        "лагман",
        "плов",
        "хлеб",
        "вода",
    ),
    ExpenseCategory.TRANSPORT: (
        "такси",
        "автобус",
        "маршрут",
        "яндекс",
        "бензин",
        "проезд",
        "метро",
        "поезд",
    ),
    ExpenseCategory.STUDY: ("книг", "учеб", "курс", "универ", "тетрад", "ручк", "печать", "распечат"),
    ExpenseCategory.HOME: ("квартир", "аренд", "свет", "газ", "интернет", "коммунал", "дом"),
    ExpenseCategory.HEALTH: ("аптек", "лекарств", "врач", "зуб", "спорт", "зал"),
    ExpenseCategory.FUN: ("кино", "игр", "развлеч", "каток", "поход", "отдых"),
    ExpenseCategory.GIFTS: ("подар", "садака", "закят", "помощ"),
    ExpenseCategory.TECH: (
        "телефон",
        "ноутбук",
        "подписк",
        "сервер",
        "домен",
        "openrouter",
        "github",
        "связь",
        "баланс",
    ),
}


def guess_category(note: str) -> str:
    low = note.lower()
    return next(
        (cat for cat, words in KEYWORDS.items() if any(w in low for w in words)), ExpenseCategory.OTHER
    )


def parse_amount(text: str) -> Decimal:
    """«1 200,50» → Decimal("1200.50"); rejects NaN, ≤ 0, sub-cent and absurd amounts."""
    try:
        amount = Decimal(str(text).replace(",", ".").replace(" ", ""))
    except InvalidOperation as e:
        raise DomainValidationError(details={"amount": ["Not a number."]}) from e
    if not amount.is_finite():  # NaN / Infinity parse but break comparisons
        raise DomainValidationError(details={"amount": ["Not a number."]})
    amount = amount.quantize(Decimal("0.01"))
    if amount <= 0 or amount > Decimal("10000000"):
        raise DomainValidationError(details={"amount": ["Out of range."]})
    return amount


def expense_add(user: User, amount_text: str, note: str) -> Expense:
    amount = parse_amount(amount_text)
    note = note.strip()[:200]
    return Expense.objects.create(
        user=user, amount=amount, note=note, category=guess_category(note), spent_on=today(user)
    )


def budget(user: User) -> Budget:
    return Budget.objects.get_or_create(user=user)[0]


def month_spent(user: User, first: date | None = None) -> tuple[Decimal, list[tuple[str, Decimal]]]:
    first = first or today(user).replace(day=1)
    nxt = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    qs = Expense.objects.filter(user=user, spent_on__gte=first, spent_on__lt=nxt)
    by_cat = [
        (row["category"], row["total"])
        for row in qs.values("category").annotate(total=Sum("amount")).order_by("-total")
    ]
    return sum((t for _, t in by_cat), Decimal(0)), by_cat


def month_income(user: User, first: date) -> Decimal:
    nxt = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    qs = Income.objects.filter(user=user, received_on__gte=first, received_on__lt=nxt)
    return qs.aggregate(s=Sum("amount"))["s"] or Decimal(0)


def day_spent(user: User, day: date) -> Decimal:
    return Expense.objects.filter(user=user, spent_on=day).aggregate(s=Sum("amount"))["s"] or Decimal(0)


def money(value: Decimal, currency: str) -> str:
    return f"{value:,.0f}".replace(",", " ") + f" {currency}"


# --- sleep ------------------------------------------------------------------------------


def sleep_rate(user: User, day: date, quality: int) -> SleepRating:
    if quality not in (1, 2, 3):
        raise DomainValidationError(details={"quality": ["1, 2 or 3."]})
    row, _ = SleepRating.objects.update_or_create(user=user, date=day, defaults={"quality": quality})
    return row


# --- quran ------------------------------------------------------------------------------


def quran_goal(user: User, create: bool = True):
    from apps.goals.models import Goal
    from apps.goals.services import goal_create

    goal = Goal.objects.filter(
        user=user, deleted_at__isnull=True, status="ACTIVE", progress_type="METRIC", metric_unit=QURAN_UNIT
    ).first()
    if goal is None and create:
        goal = goal_create(
            user=user,
            data={
                "title": "Хатм Корана",
                "progress_type": "METRIC",
                "metric_unit": QURAN_UNIT,
                "start_value": Decimal(0),
                "target_value": Decimal(QURAN_PAGES),
            },
        )
    return goal


def quran_add(user: User, pages: int):
    from apps.goals.services import goal_set_progress

    goal = quran_goal(user)
    value = min((goal.current_value or Decimal(0)) + pages, goal.target_value)
    return goal_set_progress(user=user, goal=goal, value=value, note=f"+{pages} стр")


# --- people -----------------------------------------------------------------------------

DAY_MONTH = re.compile(r"(\d{1,2})\.(\d{1,2})")


def contact_add(user: User, name: str, birthday: str | None = None, every_days: int | None = None) -> Contact:
    bday = None
    if birthday:
        m = DAY_MONTH.fullmatch(birthday)
        if not m:
            raise DomainValidationError(details={"birthday": ["Use DD.MM."]})
        try:
            bday = date(2000, int(m.group(2)), int(m.group(1)))  # a leap year keeps 29.02
        except ValueError as e:
            raise DomainValidationError(details={"birthday": ["No such date."]}) from e
    return Contact.objects.create(
        user=user, name=name.strip()[:80], birthday=bday, every_days=every_days, last_contact=today(user)
    )


def contact_touched(user: User, contact: Contact) -> Contact:
    contact.last_contact = today(user)
    contact.save(update_fields=["last_contact", "updated_at"])
    return contact


def next_birthday(bday: date, day: date) -> date:
    for year in (day.year, day.year + 1):
        try:
            candidate = bday.replace(year=year)
        except ValueError:  # 29.02 in a common year
            candidate = date(year, 3, 1)
        if candidate >= day:
            return candidate
    return bday.replace(year=day.year + 1)


def contacts_due(user: User, day: date) -> list[tuple[Contact, str]]:
    """(contact, reason) for birthdays today/tomorrow and people not contacted for too long."""
    text = {
        ("birthday", 0): "🎂 сегодня день рождения",
        ("birthday", 1): "🎂 завтра день рождения",
    }
    out = []
    for c in Contact.objects.filter(user=user):
        due = contact_due(c, day)
        if due:
            out.append((c, text.get(due) or f"давно не общались ({due[1]} дн)"))
    return out


def contact_due(c: Contact, day: date) -> tuple[str, int] | None:
    """("birthday", days left 0/1) or ("silent", days without contact), else None."""
    if c.birthday:
        left = (next_birthday(c.birthday, day) - day).days
        if left <= 1:
            return "birthday", left
    if c.every_days and c.last_contact and (day - c.last_contact).days >= c.every_days:
        return "silent", (day - c.last_contact).days
    return None
