# ruff: noqa: RUF001  (user-facing Cyrillic texts)
"""Growth in the bot: an English phrase a day, the current book's pages, the month in review."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from apps.notifications import bot

PAGES = "стр"

# Everyday spoken English: (phrase, meaning). One a day, in order.
PHRASES = [
    ("I'm on it.", "Уже занимаюсь."),
    ("Let me get back to you.", "Я тебе отвечу чуть позже."),
    ("It slipped my mind.", "Совсем вылетело из головы."),
    ("I'm running late.", "Я опаздываю."),
    ("That makes sense.", "Логично, понятно."),
    ("Could you walk me through it?", "Объяснишь по шагам?"),
    ("I'll keep you posted.", "Буду держать в курсе."),
    ("No worries, take your time.", "Не спеши, всё нормально."),
    ("I'm not sure I follow.", "Кажется, я не понял."),
    ("Let's call it a day.", "На сегодня хватит."),
    ("It's up to you.", "Решай сам."),
    ("I'm looking forward to it.", "Жду с нетерпением."),
    ("What do you mean by that?", "Что ты имеешь в виду?"),
    ("I couldn't agree more.", "Полностью согласен."),
    ("That's a good point.", "Хорошее замечание."),
    ("Let me think it over.", "Дай подумать."),
    ("I'm getting the hang of it.", "Начинаю разбираться."),
    ("It's not a big deal.", "Ничего страшного."),
    ("Can I ask you something?", "Можно спросить?"),
    ("I'd rather not.", "Я бы не хотел."),
    ("It depends.", "Смотря как / зависит от ситуации."),
    ("Sounds good to me.", "Меня устраивает."),
    ("I've been meaning to tell you.", "Давно хотел тебе сказать."),
    ("Long time no see!", "Сто лет не виделись!"),
    ("I'm about to leave.", "Я как раз собираюсь уходить."),
    ("Better late than never.", "Лучше поздно, чем никогда."),
    ("Let's keep in touch.", "Давай на связи."),
    ("I didn't catch that.", "Я не расслышал."),
    ("It's worth a try.", "Стоит попробовать."),
    ("I'll figure it out.", "Разберусь."),
    ("Give me a second.", "Секунду."),
    ("What's the catch?", "В чём подвох?"),
    ("I'm all ears.", "Я весь внимание."),
    ("Let's get started.", "Давай начнём."),
    ("I owe you one.", "Я твой должник."),
    ("Take it easy.", "Не напрягайся / Спокойно."),
    ("That's the point.", "В этом и смысл."),
    ("I'm with you on that.", "Тут я с тобой."),
    ("Keep it up!", "Так держать!"),
    ("Never mind.", "Неважно, забудь."),
]


def phrase_of_day(day: date) -> str:
    en, ru = PHRASES[day.toordinal() % len(PHRASES)]
    return f"🗣 Фраза дня: {en} — {ru}"


def current_book(profile):
    from apps.goals.models import Goal

    return (
        Goal.objects.filter(
            user=profile.user,
            deleted_at__isnull=True,
            status="ACTIVE",
            progress_type="METRIC",
            metric_unit=PAGES,
        )
        .order_by("-created_at")
        .first()
    )


def _bar(done: Decimal, total: Decimal) -> str:
    share = float(done / total) if total else 0.0
    filled = round(min(1.0, share) * 10)
    return "▓" * filled + "░" * (10 - filled) + f" {round(share * 100)}%"


def book_text(goal) -> str:
    done, total = goal.current_value or Decimal(0), goal.target_value or Decimal(0)
    return f"📖 {goal.title}: {int(done)}/{int(total)} стр\n{_bar(done, total)}"


def start_book(profile, title: str, pages: int):
    from apps.goals.services import goal_create

    return goal_create(
        user=profile.user,
        data={
            "title": title,
            "progress_type": "METRIC",
            "metric_unit": PAGES,
            "start_value": Decimal(0),
            "target_value": Decimal(pages),
        },
    )


def add_pages(profile, pages: int) -> str:
    from apps.goals.services import goal_set_progress

    book = current_book(profile)
    if book is None:
        return "Сначала добавь книгу: /book Название 120 (120 — страниц в книге)."
    value = min((book.current_value or Decimal(0)) + pages, book.target_value or Decimal(pages))
    book = goal_set_progress(user=profile.user, goal=book, value=value, note=f"+{pages} стр")
    text = f"+{pages} стр\n{book_text(book)}"
    if book.target_value and value >= book.target_value:
        text += "\n🎉 Книга прочитана! Добавь следующую: /book Название страниц"
    return text


def _pages_in(profile, start: datetime, end: datetime) -> int:
    from apps.goals.models import GoalProgress

    total = 0
    for row in GoalProgress.objects.filter(
        user=profile.user, goal__metric_unit=PAGES, recorded_at__gte=start, recorded_at__lt=end
    ):
        if row.note.startswith("+") and row.note.split()[0][1:].isdigit():
            total += int(row.note.split()[0][1:])
    return total


def view_month(profile, first: date) -> tuple[str, None]:
    """The month that starts on `first`."""
    from apps.tasks.models import Task

    nxt = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    last = nxt - timedelta(days=1)
    tz = bot._tz(profile)
    start, end = datetime.combine(first, time.min, tzinfo=tz), datetime.combine(nxt, time.min, tzinfo=tz)
    counts: dict[int, list[int]] = {}
    for e in bot._events(profile, first, last):
        k = bot.kind_of(e.title)
        if k is None or e.all_day:
            continue
        done, total = counts.setdefault(k, [0, 0])
        counts[k] = [done + (e.status == "DONE"), total + 1]
    months = [
        "январь",
        "февраль",
        "март",
        "апрель",
        "май",
        "июнь",
        "июль",
        "август",
        "сентябрь",
        "октябрь",
        "ноябрь",
        "декабрь",
    ]
    lines = [f"🏁 Итоги месяца: {months[first.month - 1]} {first.year}"]
    for k, (done, total) in sorted(counts.items()):
        icon, name, _ = bot.KINDS[k]
        lines.append(f"{icon} {name}: {done}/{total} ({round(done * 100 / total)}%)")
    tasks = Task.objects.filter(user=profile.user, completed_at__gte=start, completed_at__lt=end).count()
    lines.append(f"📥 Задач выполнено: {tasks}")
    pages = _pages_in(profile, start, end)
    if pages:
        lines.append(f"📖 Прочитано: {pages} стр")
    best = [(bot.KINDS[k], b) for k, _, b in bot.streaks(profile) if b >= 3]
    if best:
        lines.append("🔥 Лучшие серии: " + ", ".join(f"{icon} {b} дн" for (icon, _, _), b in best))
    more, _ = bot._extra(bot.MONTH, profile, first)
    lines += more
    lines.append("Новый месяц — новая серия. Бисмиллях! 🌱")
    return "\n".join(lines), None
