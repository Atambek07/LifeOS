# ruff: noqa: RUF001, RUF002  (user-facing Cyrillic texts)
"""Telegram side of the life areas: plugs into apps.notifications.bot through its registry.

Messages it understands (everything else stays a task):
  /exam ASD 13.01 40   ·  билеты ASD 5   ·  /exams
  -300 такси           ·  /money         ·  /limit 15000
  коран 5 / /quran 5   ·  /quran
  /person Мама 05.03 7 ·  /people
  ? что у меня завтра  ·  /ask …
"""

from __future__ import annotations

import logging
import re
from datetime import date, timedelta
from decimal import Decimal

from apps.life import services as life
from apps.life.models import CategoryLimit, Contact, Exam, Expense, ExpenseCategory, SleepRating
from apps.notifications import bot

log = logging.getLogger(__name__)

bot.KINDS += [("📝", "Подготовка", (life.PREP,)), ("🤲", "Азкары", ("Азкары",))]
bot.COMMANDS += [
    {"command": "exams", "description": "Экзамены и подготовка"},
    {"command": "money", "description": "Траты за месяц"},
    {"command": "quran", "description": "Хатм Корана: /quran 5"},
    {"command": "people", "description": "Близкие: позвонить, поздравить"},
    {"command": "sleep", "description": "Сон и как он влияет на день"},
    {"command": "ask", "description": "Вопрос ИИ: /ask что у меня завтра?"},
]


def _bar(done: float, total: float) -> str:
    share = min(1.0, done / total) if total else 0.0
    filled = round(share * 10)
    return "▓" * filled + "░" * (10 - filled) + f" {round(share * 100)}%"


def _date(text: str, today: date) -> date | None:
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})(?:\.(\d{2,4}))?", text)
    if not m:
        return None
    year = int(m.group(3)) if m.group(3) else today.year
    year += 2000 if year < 100 else 0
    try:
        d = date(year, int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None
    if m.group(3) or d >= today:
        return d
    try:
        return d.replace(year=d.year + 1)
    except ValueError:  # 29.02 next year does not exist
        return None


# --- study ------------------------------------------------------------------------------


def view_exams(profile) -> tuple[str, None]:
    today = bot._today(profile)
    exams = list(Exam.objects.filter(user=profile.user, date__gte=today))
    if not exams:
        return (
            "📝 Экзаменов нет.\nДобавь: /exam ASD 13.01 40 — предмет, дата, билеты (можно без билетов).",
            None,
        )
    lines = ["📝 Экзамены"]
    for e in exams:
        left = (e.date - today).days
        when = "сегодня" if left == 0 else "завтра" if left == 1 else f"через {left} дн"
        lines.append(
            f"{'🔴' if left <= 2 else '🟡' if left <= 7 else '🟢'} {e.subject} — {e.date:%d.%m}, {when}"
        )
        if e.tickets_total:
            lines.append(
                f"   билеты {e.tickets_done}/{e.tickets_total} {_bar(e.tickets_done, e.tickets_total)}"
            )
            days = max(left, 1)
            rest = e.tickets_total - e.tickets_done
            if rest:
                lines.append(f"   темп: {-(-rest // days)} билетов в день")
    lines.append("Отметить: «билеты ASD 5»")
    return "\n".join(lines), None


def on_exam(profile, m) -> tuple[str, None]:
    today = bot._today(profile)
    words = m.group(1).split()
    tickets = int(words.pop()) if len(words) > 2 and words[-1].isdigit() else 0
    day = _date(words.pop(), today) if len(words) > 1 else None
    if day is None:
        return "Формат: /exam ASD 13.01 40 — предмет, дата ДД.ММ, билеты (необязательно).", None
    exam, blocks = life.exam_add(profile.user, " ".join(words), day, tickets)
    return (
        f"📝 {exam.subject} — {exam.date:%d.%m}\n"
        f"Поставил подготовку: {blocks} блок(ов) в свободное время до экзамена, напоминания придут.",
        None,
    )


def on_tickets(profile, m) -> tuple[str, None]:
    exam = life.exam_find(profile.user, m.group(1))
    if exam is None:
        return f"Не нашёл экзамен «{m.group(1)}». Список: /exams", None
    exam = life.tickets_add(profile.user, exam, int(m.group(2)))
    total = (
        f"/{exam.tickets_total} {_bar(exam.tickets_done, exam.tickets_total)}" if exam.tickets_total else ""
    )
    return f"📚 {exam.subject}: {exam.tickets_done}{total}", None


def morning_study(profile):
    today = bot._today(profile)
    exams = Exam.objects.filter(user=profile.user, date__gte=today, date__lte=today + timedelta(days=14))
    lines = []
    for e in exams:
        left = (e.date - today).days
        tail = f", билеты {e.tickets_done}/{e.tickets_total}" if e.tickets_total else ""
        lines.append(f"📝 {e.subject}: {'сегодня!' if left == 0 else f'через {left} дн'}{tail}")
    return lines, []


# --- money ------------------------------------------------------------------------------


def _limit_line(profile) -> str:
    b = life.budget(profile.user)
    spent, _ = life.month_spent(profile.user)
    if not b.monthly_limit:
        return f"За месяц: {life.money(spent, b.currency)}"
    left = b.monthly_limit - spent
    today = bot._today(profile)
    nxt = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
    days_left = (nxt - today).days
    per_day = left / days_left if left > 0 else Decimal(0)
    icon = "🔴" if left < 0 else "🟡" if spent >= b.monthly_limit * Decimal("0.8") else "🟢"
    return (
        f"{icon} Месяц: {life.money(spent, b.currency)} из {life.money(b.monthly_limit, b.currency)}; "
        f"осталось {life.money(left, b.currency)} (≈ {life.money(per_day, b.currency)} в день)"
    )


def on_expense(profile, m) -> tuple[str, dict]:
    e = life.expense_add(profile.user, m.group(1), m.group(2))
    b = life.budget(profile.user)
    label = ExpenseCategory(e.category).label
    text = f"💸 {life.money(e.amount, b.currency)} · {label}" + (f" · {e.note}" if e.note else "")
    text += "\n" + _limit_line(profile)
    cap = CategoryLimit.objects.filter(user=profile.user, category=e.category).first()
    if cap:
        spent = dict(life.month_spent(profile.user)[1]).get(e.category, Decimal(0))
        got, of = life.money(spent, b.currency), life.money(cap.monthly_limit, b.currency)
        if spent > cap.monthly_limit:
            text += f"\n🔴 {label}: {got} — лимит {of} превышен"
        elif spent >= cap.monthly_limit * Decimal("0.8") > spent - e.amount:  # just crossed 80%
            text += f"\n🟡 {label}: {got} из {of}"
    return text, {"inline_keyboard": [[{"text": "↩️ Отменить", "callback_data": f"mx:{e.id}"}]]}


def on_undo_expense(profile, parts, msg):
    e = Expense.objects.filter(id=parts[1], user=profile.user).first() if len(parts) == 2 else None
    if e is None:
        return "Уже отменено", None
    e.delete()
    return "Отменено", (f"{msg.get('text', '').splitlines()[0]}\n↩️ Отменено", None)


def view_money(profile) -> tuple[str, None]:
    b = life.budget(profile.user)
    _, by_cat = life.month_spent(profile.user)
    lines = [f"💰 Траты за {bot._today(profile):%m.%Y}", _limit_line(profile)]
    for cat, total in by_cat:
        lines.append(f"{ExpenseCategory(cat).label}: {life.money(total, b.currency)}")
    lines.append("Записать: «-300 такси». Лимит: /limit 15000")
    return "\n".join(lines), None


def on_limit(profile, m) -> tuple[str, None]:
    b = life.budget(profile.user)
    b.monthly_limit = Decimal(m.group(1))
    b.save(update_fields=["monthly_limit", "updated_at"])
    return "Лимит на месяц: " + life.money(b.monthly_limit, b.currency) + "\n" + _limit_line(profile), None


def evening_money(profile):
    spent = life.day_spent(profile.user, bot._today(profile))
    if not spent:
        return [], []
    return [f"💸 Потрачено сегодня: {life.money(spent, life.budget(profile.user).currency)}"], []


def month_money(profile, first):
    b = life.budget(profile.user)
    spent, by_cat = life.month_spent(profile.user, first)
    if not spent:
        return [], []
    top = ", ".join(f"{ExpenseCategory(c).label} {life.money(t, b.currency)}" for c, t in by_cat[:3])
    return [f"💰 Потрачено: {life.money(spent, b.currency)} ({top})"], []


# --- sleep ------------------------------------------------------------------------------

SLEEP = {1: "😴 Плохо", 2: "🙂 Нормально", 3: "💪 Отлично"}


def morning_sleep(profile):
    if SleepRating.objects.filter(user=profile.user, date=bot._today(profile)).exists():
        return [], []
    return ["Как спалось?"], [[{"text": label, "callback_data": f"sl:{q}"} for q, label in SLEEP.items()]]


def on_sleep(profile, parts, msg):
    if len(parts) != 2 or not parts[1].isdigit() or int(parts[1]) not in SLEEP:
        return "Не удалось отметить", None
    q = int(parts[1])
    life.sleep_rate(profile.user, bot._today(profile), q)
    text = msg.get("text", "").replace("\nКак спалось?", "")
    return SLEEP[q], (f"{text}\nСон: {SLEEP[q]}", None)


MIN_RATED = 5


def sleep_stats(profile, days: int = 30) -> dict:
    """Done-rate of schedule blocks after great nights (3) vs bad ones (1), last `days` days.

    {"rated": n} alone while there is too little data; with enough, also "good" and "bad"
    as {"pct", "blocks"}.
    """
    today = bot._today(profile)
    ratings = {
        r.date: r.quality
        for r in SleepRating.objects.filter(user=profile.user, date__gte=today - timedelta(days=days))
    }
    out: dict = {"rated": len(ratings)}
    if len(ratings) < MIN_RATED:
        return out
    groups: dict[str, list[int]] = {"good": [0, 0], "bad": [0, 0]}
    for e in bot._events(profile, today - timedelta(days=days), today - timedelta(days=1)):
        k = bot.kind_of(e.title)
        q = ratings.get(e.start_at.astimezone(bot._tz(profile)).date())
        if k in (None, 0) or q is None or q == 2 or e.all_day:
            continue
        g = groups["good" if q == 3 else "bad"]
        g[0] += e.status == "DONE"
        g[1] += 1
    if groups["good"][1] and groups["bad"][1]:
        for k, (done, total) in groups.items():
            out[k] = {"pct": round(done * 100 / total), "blocks": total}
    return out


def sleep_effect(profile, days: int = 30) -> str | None:
    st = sleep_stats(profile, days)
    if "good" not in st:
        return None
    good, bad = st["good"]["pct"], st["bad"]["pct"]
    return f"😴 После хорошего сна ты делаешь {good}% блоков, после плохого — {bad}%."


def view_sleep(profile) -> tuple[str, None]:
    today = bot._today(profile)
    rows = list(
        SleepRating.objects.filter(user=profile.user, date__gte=today - timedelta(days=6)).order_by("date")
    )
    if not rows:
        return "😴 Оценок сна пока нет — утром в плане будут кнопки «Как спалось?».", None
    marks = " ".join(SLEEP[r.quality].split()[0] for r in rows)
    lines = [f"😴 Сон за неделю: {marks}"]
    effect = sleep_effect(profile)
    lines.append(effect or "Связь сна с делами покажу, когда будет 5+ оценок.")
    return "\n".join(lines), None


def month_sleep(profile, first):
    effect = sleep_effect(profile)
    return ([effect] if effect else []), []


# --- quran ------------------------------------------------------------------------------


def quran_text(goal) -> str:
    done, total = float(goal.current_value or 0), float(goal.target_value or life.QURAN_PAGES)
    return f"📗 Хатм Корана: {int(done)}/{int(total)} стр\n{_bar(done, total)}"


def on_quran(profile, m) -> tuple[str, None]:
    if m.group(1):
        goal = life.quran_add(profile.user, int(m.group(1)))
        text = f"+{m.group(1)} стр 🤲\n{quran_text(goal)}"
        if goal.current_value >= goal.target_value:
            text += "\nМашаАллах, хатм завершён! 🎉"
        return text, None
    return quran_text(life.quran_goal(profile.user)) + "\nЗаписать: «коран 5»", None


def morning_quran(profile):
    goal = life.quran_goal(profile.user, create=False)
    return ([quran_text(goal).split("\n")[0]] if goal else []), []


def evening_fasting(profile):
    """Sunnah fast reminder on the evening before Monday and Thursday."""
    from apps.prayers.calc import prayer_times
    from apps.prayers.models import PrayerSettings

    s = PrayerSettings.objects.filter(user=profile.user, enabled=True).first()
    tomorrow = bot._today(profile) + timedelta(days=1)
    if s is None or tomorrow.weekday() not in (0, 3) or s.in_ramadan(tomorrow):
        return [], []
    t = prayer_times(
        tomorrow,
        lat=s.latitude,
        lng=s.longitude,
        tz=profile.timezone,
        fajr_angle=s.fajr_angle,
        isha_angle=s.isha_angle,
        asr_factor=s.asr_factor,
    )
    name = "понедельник" if tomorrow.weekday() == 0 else "четверг"
    return [f"🌙 Завтра {name} — сунна-пост. Сухур до {t.fajr:%H:%M}, ифтар в {t.maghrib:%H:%M}."], []


def on_ramadan(profile, m) -> tuple[str, None]:
    from apps.prayers.models import PrayerSettings

    today = bot._today(profile)
    start, end = _date(m.group(1), today), _date(m.group(2), today)
    if not start or not end or end < start:
        return "Формат: /ramadan 08.02 09.03 — первый и последний день.", None
    s, _ = PrayerSettings.objects.get_or_create(user=profile.user)
    s.ramadan_start, s.ramadan_end = start, end
    s.save(update_fields=["ramadan_start", "ramadan_end", "updated_at"])
    return (
        f"🌙 Рамадан {start:%d.%m}–{end:%d.%m}: в расписании будут сухур, ифтар и таравих. Рамадан мубарак!",
        None,
    )


# --- people -----------------------------------------------------------------------------


def view_people(profile) -> tuple[str, dict | None]:
    today = bot._today(profile)
    people = list(Contact.objects.filter(user=profile.user))
    if not people:
        return (
            "👥 Список пуст.\nДобавь: /person Мама 05.03 7 — имя, день рождения, «напоминать раз в 7 дней».",
            None,
        )
    lines = ["👥 Близкие (нажми, когда пообщался)"]
    rows = []
    for c in people:
        bits = []
        if c.birthday:
            left = (life.next_birthday(c.birthday, today) - today).days
            bits.append(f"🎂 {c.birthday:%d.%m}" + (f" (через {left} дн)" if left <= 30 else ""))
        if c.last_contact:
            bits.append(f"был(а) {((today - c.last_contact).days)} дн назад")
        lines.append(f"· {c.name}: " + ", ".join(bits) if bits else f"· {c.name}")
        rows.append([{"text": f"📞 {c.name}", "callback_data": f"pc:{c.id}"}])
    return "\n".join(lines), {"inline_keyboard": rows}


def on_person(profile, m) -> tuple[str, None]:
    words = m.group(1).split()
    every = int(words.pop()) if len(words) > 1 and words[-1].isdigit() else None
    bday = words.pop() if len(words) > 1 and re.fullmatch(r"\d{1,2}\.\d{1,2}", words[-1]) else None
    if not words:
        return "Формат: /person Мама 05.03 7", None
    c = life.contact_add(profile.user, " ".join(words), bday, every)
    extra = (f", 🎂 {c.birthday:%d.%m}" if c.birthday else "") + (
        f", раз в {c.every_days} дн" if c.every_days else ""
    )
    return f"👥 Добавил: {c.name}{extra}", None


def on_contacted(profile, parts, msg):
    c = Contact.objects.filter(id=parts[1], user=profile.user).first() if len(parts) == 2 else None
    if c is None:
        return "Не нашёл", None
    life.contact_touched(profile.user, c)
    return f"📞 {c.name}: отмечено", view_people(profile)


def morning_people(profile):
    due = life.contacts_due(profile.user, bot._today(profile))[:3]
    lines = [f"👥 {c.name}: {reason}" for c, reason in due]
    rows = [[{"text": f"📞 Написал(а) {c.name}", "callback_data": f"pc:{c.id}"}] for c, _ in due]
    return lines, rows


# --- AI ---------------------------------------------------------------------------------


def on_ask(profile, m) -> tuple[str, None]:
    from django.db import transaction

    from apps.ai_assistant import services as ai
    from apps.ai_assistant.models import AIConversation

    question = m.group(1).strip()
    if not question:
        return "Спроси после «?», например: «? что у меня завтра»", None
    try:
        conv = (
            AIConversation.objects.filter(user=profile.user, title="Telegram").order_by("-created_at").first()
        )
        if conv is None:
            conv = ai.conversation_create(user=profile.user, title="Telegram")
        if not ai.active_scopes(profile.user):
            ai.enable_defaults(user=profile.user)
        with transaction.atomic():
            _, answer = ai.send_message(
                user=profile.user, conversation=conv, content=question, run_inline=True
            )
        answer = ai.respond(answer.id)
    except Exception as e:  # the AI is optional: any failure becomes a plain reply, the bot goes on
        log.warning("ask failed: %s", e)
        return "🤖 ИИ сейчас недоступен (включи AI_ENABLED и пополни OpenRouter).", None
    if answer.status != "OK":
        return (
            f"🤖 Не получилось ответить ({answer.error_code or 'ошибка'}). Проверь баланс OpenRouter.",
            None,
        )
    pending = answer.actions.filter(status="PENDING").count()
    tail = (
        f"\n\n✋ Предложено действий: {pending} — подтверди в приложении (AI-ассистент)." if pending else ""
    )
    return f"🤖 {answer.content}{tail}", None


# --- registration -----------------------------------------------------------------------

bot.MESSAGES += [
    (re.compile(r"/exam(?:@\S+)?\s+(.+)", re.I), on_exam),
    (re.compile(r"(?:билеты?|бил)\s+(.+?)\s+\+?(\d{1,3})", re.I), on_tickets),
    (re.compile(r"[-−]\s*(\d{1,3}(?: \d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)\s*(.*)", re.S), on_expense),
    (re.compile(r"/limit(?:@\S+)?\s+(\d{1,9})", re.I), on_limit),
    (re.compile(r"(?:коран|/quran(?:@\S+)?)(?:\s+(\d{1,3}))?", re.I), on_quran),
    (re.compile(r"/ramadan(?:@\S+)?\s+(\S+)\s+(\S+)", re.I), on_ramadan),
    (re.compile(r"/person(?:@\S+)?\s+(.+)", re.I), on_person),
    (re.compile(r"(?:\?|/ask(?:@\S+)?)\s*(.*)", re.I | re.S), on_ask),
]
bot.CALLBACKS.update({"mx": on_undo_expense, "sl": on_sleep, "pc": on_contacted})
bot.VIEWS.update(
    {
        "/exams": view_exams,
        "/money": view_money,
        "/people": view_people,
        "/sleep": view_sleep,
    }
)
bot.MORNING += [morning_sleep, morning_study, morning_quran, morning_people]
bot.EVENING += [evening_money, evening_fasting]
bot.MONTH += [month_money, month_sleep]
