# ruff: noqa: RUF001  (Cyrillic test data)
from datetime import timedelta

import pytest

from apps.notifications import bot, telegram
from apps.notifications.services import notification_create
from apps.schedule.models import Event, EventStatus
from common.time import now

CHAT = "555001"


@pytest.fixture
def calls(monkeypatch):
    sent = []
    monkeypatch.setattr(
        telegram, "call", lambda method, payload, timeout=10, retries=0: sent.append((method, payload))
    )
    return sent


@pytest.fixture
def linked(user, settings):
    settings.TELEGRAM_BOT_TOKEN = "test-token"
    user.profile.telegram_chat_id = CHAT
    user.profile.save()
    return user


def make_event(user):
    start = now() + timedelta(minutes=5)
    return Event.objects.create(
        user=user,
        title="Намаз · Зухр",
        timezone="Asia/Bishkek",
        start_at=start,
        end_at=start + timedelta(minutes=25),
    )


@pytest.mark.django_db(transaction=True)
def test_reminder_is_sent_with_buttons(linked, calls):
    ev = make_event(linked)
    notification_create(
        user=linked,
        type="REMINDER",
        message_key="event",
        params={
            "title": ev.title,
            "start_at": "2026-12-11T06:55:00+00:00",
            "minutes": 5,
            "event_id": str(ev.id),
        },
    )
    [(method, payload)] = calls
    assert method == "sendMessage"
    assert payload["chat_id"] == CHAT
    assert payload["text"] == "⏰ «Намаз · Зухр» в 12:55"  # local Bishkek time, 24h
    buttons = payload["reply_markup"]["inline_keyboard"][0]
    assert [b["callback_data"] for b in buttons] == [f"ev:{ev.id}:DONE", f"ev:{ev.id}:MISSED"]


@pytest.mark.django_db(transaction=True)
def test_nothing_sent_without_chat_id(user, calls, settings):
    settings.TELEGRAM_BOT_TOKEN = "test-token"
    notification_create(user=user, type="REVIEW_DUE", message_key="reviewDue")
    assert calls == []


@pytest.mark.django_db
def test_button_marks_own_event_done(linked, calls):
    ev = make_event(linked)
    message = {"message_id": 7, "chat": {"id": int(CHAT)}, "text": "⏰"}
    bot.handle_update({"callback_query": {"id": "cb1", "data": f"ev:{ev.id}:DONE", "message": message}})
    ev.refresh_from_db()
    assert ev.status == EventStatus.DONE
    assert [m for m, _ in calls] == ["answerCallbackQuery", "editMessageText"]


@pytest.mark.django_db
def test_button_from_other_chat_changes_nothing(linked, calls):
    ev = make_event(linked)
    message = {"message_id": 7, "chat": {"id": 999}}
    bot.handle_update({"callback_query": {"id": "cb2", "data": f"ev:{ev.id}:DONE", "message": message}})
    ev.refresh_from_db()
    assert ev.status == EventStatus.PLANNED
    assert calls == [("answerCallbackQuery", {"callback_query_id": "cb2", "text": "Не удалось отметить"})]


@pytest.mark.django_db
def test_start_tells_chat_id(calls):
    bot.handle_update({"message": {"text": "/start", "chat": {"id": 4242}}})
    [(method, payload)] = calls
    assert method == "sendMessage"
    assert "4242" in payload["text"]


@pytest.mark.django_db
def test_profile_rejects_non_numeric_chat_id(api_client):
    assert api_client.patch("/api/v1/profile/", {"telegram_chat_id": "@me"}, format="json").status_code == 400
    assert api_client.patch("/api/v1/profile/", {"telegram_chat_id": CHAT}, format="json").status_code == 200


def msg(text, chat=CHAT):
    return {"message": {"text": text, "chat": {"id": int(chat)}, "message_id": 1}}


def press(data, chat=CHAT):
    return {
        "callback_query": {"id": "cb", "data": data, "message": {"message_id": 9, "chat": {"id": int(chat)}}}
    }


def today_event(user, title, hour, status="PLANNED"):
    from datetime import datetime, time
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Asia/Bishkek")
    start = datetime.combine(datetime.now(tz).date(), time(hour), tzinfo=tz)
    return Event.objects.create(
        user=user,
        title=title,
        timezone="Asia/Bishkek",
        start_at=start,
        end_at=start + timedelta(minutes=10),
        status=status,
    )


@pytest.mark.django_db
def test_linked_start_shows_menu(linked, calls):
    bot.handle_update(msg("/start"))
    [(_, payload)] = calls
    assert payload["reply_markup"] == bot.MENU


@pytest.mark.django_db
def test_free_text_becomes_inbox_task(linked, calls):
    from apps.tasks.models import Task

    bot.handle_update(msg("Купить тетрадь"))
    task = Task.objects.get(user=linked)
    assert task.title == "Купить тетрадь"
    assert task.triaged_at is None  # inbox
    assert "Во входящих" in calls[0][1]["text"]


@pytest.mark.django_db
def test_prayers_view_and_toggle(linked, calls):
    fajr = today_event(linked, "Намаз · Фаджр", 7, status="DONE")
    today_event(linked, "Намаз · Зухр", 13)
    today_event(linked, "Прогулка", 15)  # not a prayer
    text, markup = bot.view_prayers(linked.profile)
    assert text.startswith("🕌 Намазы сегодня: 1/2")
    assert [row[0]["text"][:1] for row in markup["inline_keyboard"]] == ["✅", "⬜"]
    bot.handle_update(press(f"nz:{fajr.id}"))
    fajr.refresh_from_db()
    assert fajr.status == "PLANNED"  # second tap removes the mark
    assert [m for m, _ in calls] == ["answerCallbackQuery", "editMessageText"]


@pytest.mark.django_db
def test_week_counts_prayers(linked):
    today_event(linked, "Намаз · Фаджр", 0, status="DONE")  # 00:00: already started
    today_event(linked, "Намаз · Зухр", 0, status="MISSED")
    today_event(linked, "Намаз · Иша", 23, status="PLANNED")  # later today: not counted yet
    text, _ = bot.view_week(linked.profile)
    assert "Итого 1/2 (50%)" in text


@pytest.mark.django_db
def test_task_button_completes(linked, calls):
    from apps.tasks.services import task_create

    task = task_create(user=linked, title="Лаба 5")
    bot.handle_update(press(f"tk:{task.id}"))
    task.refresh_from_db()
    assert task.status == "COMPLETED"


@pytest.mark.django_db
def test_profile_name_language_unlink(linked, calls):
    bot.handle_update(press("pf:name"))
    bot.handle_update(msg("Атамбек"))
    linked.profile.refresh_from_db()
    assert linked.profile.display_name == "Атамбек"
    bot.handle_update(press("pf:lang:en"))
    linked.profile.refresh_from_db()
    assert linked.profile.language == "en"
    bot.handle_update(press("pf:unlink"))
    linked.profile.refresh_from_db()
    assert linked.profile.telegram_chat_id == CHAT  # asks first
    bot.handle_update(press("pf:unlink:yes"))
    linked.profile.refresh_from_db()
    assert linked.profile.telegram_chat_id == ""


@pytest.mark.django_db
def test_other_chat_cannot_complete_task(linked, calls):
    from apps.tasks.services import task_create

    task = task_create(user=linked, title="Чужая")
    bot.handle_update(press(f"tk:{task.id}", chat="999"))
    task.refresh_from_db()
    assert task.status == "TODO"


@pytest.mark.django_db
def test_morning_digest_once_at_day_start(linked, calls, settings):
    from datetime import datetime, time
    from zoneinfo import ZoneInfo

    from django.core.cache import cache

    cache.clear()
    tz = ZoneInfo("Asia/Bishkek")
    at = datetime.combine(datetime.now(tz).date(), time(7, 0), tzinfo=tz)
    assert bot.send_digests(at) == 1
    assert bot.send_digests(at) == 0  # same minute again: no duplicate
    assert "Доброе утро" in calls[0][1]["text"]
    assert bot.send_digests(at + timedelta(minutes=1)) == 0


@pytest.mark.django_db
def test_evening_lists_unmarked_prayers(linked):
    today_event(linked, "Намаз · Фаджр", 7, status="DONE")
    zuhr = today_event(linked, "Намаз · Зухр", 0)  # already passed, not marked
    text, markup = bot.view_evening(linked.profile)
    assert "Намазы: 1/2" in text
    assert markup["inline_keyboard"][0][0]["callback_data"] == f"ne:{zuhr.id}"


@pytest.mark.django_db
def test_toggle_morning_digest(linked, calls):
    bot.handle_update(press("pf:morning"))
    linked.profile.refresh_from_db()
    assert linked.profile.telegram_morning is False


@pytest.mark.django_db
def test_snooze_resends_in_10_minutes(linked, calls, monkeypatch):
    from apps.notifications import tasks

    scheduled = []
    monkeypatch.setattr(
        tasks.send_telegram, "apply_async", lambda args, countdown: scheduled.append((args, countdown))
    )
    n = notification_create(user=linked, type="REMINDER", message_key="reviewDue")
    bot.handle_update(press(f"sn:{n.id}"))
    assert scheduled == [((str(n.id),), 600)]


def make_series(user, title="Проекты · фокус"):
    from datetime import datetime, time
    from zoneinfo import ZoneInfo

    from apps.schedule.recurrence import Recurrence
    from apps.schedule.services import event_create

    tz = ZoneInfo("Asia/Bishkek")
    start = datetime.combine(datetime.now(tz).date(), time(9), tzinfo=tz)
    series, _ = event_create(
        user=user,
        data={
            "title": title,
            "timezone": "Asia/Bishkek",
            "start_at": start,
            "end_at": start + timedelta(hours=2),
        },
        recurrence=Recurrence(freq="DAILY", interval=1),
        force=True,
    )
    return series, int(start.timestamp())


@pytest.mark.django_db
def test_occurrence_reminder_has_buttons(linked):
    series, epoch = make_series(linked)
    n = notification_create(
        user=linked,
        type="REMINDER",
        message_key="event",
        params={"title": "x", "start_at": "2026-12-11T03:00:00+00:00", "occurrence": f"{series.id}:{epoch}"},
    )
    data = telegram.keyboard(n)["inline_keyboard"][0][0]["callback_data"]
    assert data == f"oc:{series.id}:{epoch}:DONE"
    assert len(data.encode()) <= 64


@pytest.mark.django_db
def test_occurrence_button_marks_only_that_day(linked, calls):
    series, epoch = make_series(linked)
    bot.handle_update(press(f"oc:{series.id}:{epoch}:DONE"))
    [override] = Event.objects.filter(series=series)
    assert override.status == "DONE"
    assert int(override.original_start_at.timestamp()) == epoch
    bot.handle_update(press(f"nq:{series.id}:{epoch}"))  # toggle back
    override.refresh_from_db()
    assert override.status == "PLANNED"


@pytest.mark.django_db
def test_occurrence_of_other_users_series_is_ignored(linked, other_user, calls):
    series, epoch = make_series(other_user)
    bot.handle_update(press(f"oc:{series.id}:{epoch}:DONE"))
    assert not Event.objects.filter(series=series).exists()


def day_event(user, title, days_ago, status):
    from datetime import datetime, time
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Asia/Bishkek")
    d = datetime.now(tz).date() - timedelta(days=days_ago)
    start = datetime.combine(d, time(7), tzinfo=tz)
    return Event.objects.create(
        user=user,
        title=title,
        timezone="Asia/Bishkek",
        start_at=start,
        end_at=start + timedelta(minutes=10),
        status=status,
    )


@pytest.mark.django_db
def test_streak_counts_done_days_and_keeps_unfinished_today(linked):
    for ago, status in [(5, "DONE"), (4, "DONE"), (3, "DONE"), (2, "MISSED"), (1, "DONE"), (0, "PLANNED")]:
        day_event(linked, "Намаз · Фаджр", ago, status)
    [(kind, current, best)] = bot.streaks(linked.profile)
    assert (kind, current, best) == (0, 1, 3)


@pytest.mark.django_db
def test_completing_the_day_celebrates(linked, calls):
    day_event(linked, "English · дневник", 1, "DONE")
    today = day_event(linked, "English · разговор", 0, "PLANNED")
    bot.handle_update(press(f"ne:{today.id}"))
    answer = next(p for m, p in calls if m == "answerCallbackQuery")["text"]
    assert answer == "🔥 🗣 English: серия 2 дн — рекорд!"


@pytest.mark.django_db
def test_watchdog_alerts_once_and_status_lists_checks(linked, calls, settings, tmp_path):
    from django.core.cache import cache

    from apps.notifications import health
    from apps.prayers.models import PrayerSettings

    cache.clear()
    settings.BACKUP_DIR = str(tmp_path)  # empty folder: no backup yet
    PrayerSettings.objects.create(user=linked)  # no prayer events for tomorrow
    health.mark_reminders_ran()
    codes = {code: ok for code, ok, _ in health.checks()}
    assert codes == {"reminders": True, "backup": False, "prayers": False}
    assert health.alert() == 2
    assert health.alert() == 0  # same problems: no repeat within 6 hours
    (tmp_path / "lifeos-20261211T000000Z.dump").write_bytes(b"x")
    assert "✅ Бэкап базы" in health.status_text()


def project(user, title="LifeOS"):
    from apps.accounts.models import Category
    from apps.goals.services import goal_create

    work = Category.objects.get(user=user, system_key="work")
    return goal_create(user=user, data={"title": title, "category": work, "progress_type": "TASKS"})


def freeze(monkeypatch, hhmm, day=None):
    """Make the bot believe it is hh:mm today (Bishkek)."""
    from datetime import datetime as real
    from datetime import time
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Asia/Bishkek")
    d = day or real.now(tz).date()
    fixed = real.combine(d, time.fromisoformat(hhmm), tzinfo=tz)

    class Clock(real):
        @classmethod
        def now(cls, tz=None):
            return fixed.astimezone(tz) if tz else fixed.replace(tzinfo=None)

    monkeypatch.setattr(bot, "datetime", Clock)
    return d


@pytest.mark.django_db
def test_now_offers_focus_task_in_a_long_window(linked, monkeypatch):
    from apps.goals.services import focus_set, goal_link_task
    from apps.tasks.services import task_create

    day = freeze(monkeypatch, "10:00")
    goal = project(linked)
    focus_set(user=linked, goal=goal, today=day if day.weekday() != 6 else day - timedelta(days=1))
    task_create(user=linked, title="Чужая срочная", priority="URGENT")
    mine = task_create(user=linked, title="Сделать бэкап", priority="LOW")
    goal_link_task(user=linked, goal=goal, task=mine)
    text, markup = bot.view_now(linked.profile)
    assert "Сделай: Сделать бэкап" in text  # the focus project's task wins over priority
    assert markup["inline_keyboard"][0][0]["callback_data"] == f"tk:{mine.id}"


@pytest.mark.django_db
def test_now_short_window_gives_a_quick_idea(linked, monkeypatch):
    day = freeze(monkeypatch, "10:00")
    from datetime import datetime, time
    from zoneinfo import ZoneInfo

    start = datetime.combine(day, time(10, 15), tzinfo=ZoneInfo("Asia/Bishkek"))
    Event.objects.create(
        user=linked, title="Пара", timezone="Asia/Bishkek", start_at=start, end_at=start + timedelta(hours=1)
    )
    text, _ = bot.view_now(linked.profile)
    assert text.startswith("🕐 Свободно 15 мин")
    assert bot.QUICK[0] in text
    text2, _ = bot.view_now(linked.profile, skip=1)
    assert bot.QUICK[1] in text2


@pytest.mark.django_db
def test_focus_picker_and_plus_task(linked, calls, monkeypatch):
    from apps.goals.models import GoalTask, WeeklyFocus

    goal = project(linked, "ASTL")
    _text, markup = bot.view_focus(linked.profile)
    assert markup["inline_keyboard"][0][0]["callback_data"] == f"fc:{goal.id}"
    bot.handle_update(press(f"fc:{goal.id}"))
    assert WeeklyFocus.objects.filter(user=linked, goal=goal).exists()
    monkeypatch.setattr(bot, "_focus", lambda profile: goal)
    bot.handle_update(msg("+ Разметить полосы"))
    link = GoalTask.objects.get(goal=goal)
    assert link.task.title == "Разметить полосы"


def test_sunday_choice_is_for_next_week():
    from datetime import date

    from apps.goals.services import focus_week_start

    assert focus_week_start(date(2026, 12, 13)) == date(2026, 12, 14)  # Sunday -> next Monday
    assert focus_week_start(date(2026, 12, 16)) == date(2026, 12, 14)  # Wednesday -> this Monday


def block(user, title, days_from_today, hhmm, minutes=30, status="PLANNED", time_type="PERSONAL"):
    from datetime import datetime, time
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Asia/Bishkek")
    d = datetime.now(tz).date() + timedelta(days=days_from_today)
    start = datetime.combine(d, time.fromisoformat(hhmm), tzinfo=tz)
    return Event.objects.create(
        user=user,
        title=title,
        timezone="Asia/Bishkek",
        time_type=time_type,
        start_at=start,
        end_at=start + timedelta(minutes=minutes),
        status=status,
    )


@pytest.mark.django_db
def test_review_offers_changes_for_a_weak_kind(linked):
    from apps.notifications import review

    for ago in (1, 2, 3):
        block(linked, "English · разговор", -ago, "07:40", status="MISSED")
    block(linked, "English · дневник", -4, "07:40", status="DONE")
    block(linked, "Чтение", -1, "22:15", status="DONE")
    text, markup = review.view_review(linked.profile)
    assert "🗣 English: 1/4 (25%)" in text
    assert "📖 Чтение: 1/1 (100%)" in text
    english = bot.kind_of("English")
    assert [b["callback_data"] for b in markup["inline_keyboard"][0]] == [
        f"ad:{english}:move",
        f"ad:{english}:short",
    ]


@pytest.mark.django_db
def test_adapt_moves_to_a_free_evening_slot_and_shortens(linked, calls):
    from apps.notifications import review

    english = bot.kind_of("English")
    e = block(linked, "English · разговор", 2, "07:40")
    block(linked, "Домашка", 2, "18:00", minutes=60, time_type="FOCUS")  # busy at 18:00
    bot.handle_update(press(f"ad:{english}:move"))
    e.refresh_from_db()
    assert e.start_at.astimezone(bot._tz(linked.profile)).strftime("%H:%M") == "19:00"
    assert review.adapt(linked.profile, english, "short") == 1
    e.refresh_from_db()
    assert e.end_at - e.start_at == timedelta(minutes=15)


@pytest.mark.parametrize(
    ("text", "title", "day", "at"),
    [
        ("Сдать лабу по ASD в пятницу", "Сдать лабу по ASD", 18, None),  # today is Fri 11.12 -> next Fri
        ("позвонить маме завтра в 15:00", "позвонить маме", 12, "15:00"),
        ("Купить тетрадь", "Купить тетрадь", None, None),
        ("отчёт к 20.12", "отчёт", 20, None),
        ("встреча в 9", "встреча", 11, "09:00"),
    ],
)
def test_parse_due(text, title, day, at):
    from datetime import date

    from apps.notifications.parse import parse_due

    got_title, got_day, got_at = parse_due(text, date(2026, 12, 11))
    assert got_title == title
    assert (got_day.day if got_day else None) == day
    assert (got_at.strftime("%H:%M") if got_at else None) == at


@pytest.mark.django_db
def test_voice_becomes_a_task_with_due_date(linked, calls, monkeypatch):
    from apps.notifications import voice
    from apps.tasks.models import Task

    monkeypatch.setattr(voice, "transcribe", lambda file_id: "сдать лабу завтра")
    bot.handle_update({"message": {"voice": {"file_id": "f1"}, "chat": {"id": int(CHAT)}, "message_id": 2}})
    task = Task.objects.get(user=linked)
    assert task.title == "сдать лабу"
    assert task.due_at is not None
    assert calls[0][1]["text"] == "🎙 «сдать лабу завтра»"
    assert "⏳ Срок" in calls[1][1]["text"]


@pytest.mark.django_db
def test_voice_error_is_reported(linked, calls, monkeypatch):
    from apps.notifications import voice

    def fail(file_id):
        raise voice.VoiceError("speech-to-text is not configured")

    monkeypatch.setattr(voice, "transcribe", fail)
    bot.handle_update({"message": {"voice": {"file_id": "f1"}, "chat": {"id": int(CHAT)}, "message_id": 2}})
    assert "не получилось разобрать" in calls[0][1]["text"]


@pytest.mark.django_db
def test_morning_lists_deadlines(linked):
    from apps.tasks.services import task_create

    today = bot._today(linked.profile)
    task_create(user=linked, title="Лаба 6", due_date=today + timedelta(days=2))
    task_create(user=linked, title="Курсовая", due_date=today + timedelta(days=30))
    text, _ = bot.view_morning(linked.profile)
    assert "🟡 Лаба 6 — через 2 дн" in text
    assert "Курсовая —" not in text  # 30 days away: not in the deadlines block


@pytest.mark.django_db
def test_book_and_pages(linked, calls):
    bot.handle_update(msg("/book Скотный двор 120"))
    assert "Скотный двор: 0/120 стр" in calls[-1][1]["text"]
    bot.handle_update(msg("стр 30"))
    assert "30/120 стр" in calls[-1][1]["text"]
    assert "25%" in calls[-1][1]["text"]
    bot.handle_update(msg("📖 200"))  # capped at the book's length
    assert "120/120" in calls[-1][1]["text"]
    assert "Книга прочитана" in calls[-1][1]["text"]


@pytest.mark.django_db
def test_morning_has_phrase_and_month_summary_counts(linked):
    from apps.notifications import growth

    text, _ = bot.view_morning(linked.profile)
    assert "🗣 Фраза дня:" in text
    day_event(linked, "Намаз · Фаджр", 0, "DONE")
    today = bot._today(linked.profile)
    month_text, _ = growth.view_month(linked.profile, today.replace(day=1))
    assert "🕌 Намазы: 1/1 (100%)" in month_text


@pytest.mark.parametrize(
    ("text", "title", "day", "at"),
    [
        ("прочитать главу 2.3", "прочитать главу 2.3", None, None),
        ("купить в 5 магазинах", "купить в 5 магазинах", None, None),
        ("тренировка в 7 утра", "тренировка", 11, "07:00"),
    ],
)
def test_parse_due_false_positives(text, title, day, at):
    from datetime import date

    from apps.notifications.parse import parse_due

    got_title, got_day, got_at = parse_due(text, date(2026, 12, 11))
    assert got_title == title
    assert (got_day.day if got_day else None) == day
    assert (got_at.strftime("%H:%M") if got_at else None) == at


@pytest.mark.django_db
def test_unknown_command_is_not_a_task(linked, calls):
    from apps.tasks.models import Task

    bot.handle_update(msg("/help"))
    assert "/exams" in calls[-1][1]["text"]
    bot.handle_update(msg("/nonsense"))
    assert "Не знаю такую команду" in calls[-1][1]["text"]
    assert not Task.objects.filter(user=linked).exists()


@pytest.mark.django_db
def test_digest_retried_within_window_after_failure(linked, monkeypatch):
    from datetime import datetime as dt
    from datetime import time as tm
    from zoneinfo import ZoneInfo

    from django.core.cache import cache

    cache.clear()
    tz = ZoneInfo("Asia/Bishkek")
    at = dt.combine(dt.now(tz).date(), tm(7, 3), tzinfo=tz)  # 3 minutes late
    attempts = []

    def flaky(chat_id, text, markup=None):
        attempts.append(1)
        if len(attempts) == 1:
            raise telegram.TelegramError("boom")

    monkeypatch.setattr(bot, "_send", flaky)
    assert bot.send_digests(at) == 0
    assert bot.send_digests(at + timedelta(minutes=1)) == 1
    assert bot.send_digests(at + timedelta(minutes=2)) == 0
