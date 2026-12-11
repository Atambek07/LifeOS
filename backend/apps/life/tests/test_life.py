# ruff: noqa: RUF001  (Russian texts)
from datetime import date, timedelta

import pytest

from apps.life import services as life
from apps.life.models import Contact, Exam, Expense, SleepRating
from apps.notifications import bot, telegram
from apps.schedule.models import Event

CHAT = "555002"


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


def say(text):
    bot.handle_update({"message": {"text": text, "chat": {"id": int(CHAT)}, "message_id": 1}})


def press(data):
    message = {"message_id": 9, "chat": {"id": int(CHAT)}, "text": "План\nКак спалось?"}
    bot.handle_update({"callback_query": {"id": "cb", "data": data, "message": message}})


def sent_texts(calls):
    return [p for m, p in calls if m == "sendMessage"]


def last(calls):
    return sent_texts(calls)[-1]["text"]


# --- study ------------------------------------------------------------------------------


@pytest.mark.django_db
def test_exam_creates_prep_blocks_and_tickets(linked, calls):
    soon = life.today(linked) + timedelta(days=4)
    say(f"/exam Алгоритмы {soon:%d.%m} 40")
    exam = Exam.objects.get(user=linked)
    assert (exam.subject, exam.date, exam.tickets_total) == ("Алгоритмы", soon, 40)
    assert Event.objects.filter(user=linked, title="Подготовка · Алгоритмы").count() >= 3
    assert Event.objects.filter(user=linked, title="📝 Экзамен · Алгоритмы", all_day=True).exists()
    say("билеты алго 5")
    exam.refresh_from_db()
    assert exam.tickets_done == 5
    assert "5/40" in last(calls)
    say("/exams")
    assert "темп:" in last(calls)


@pytest.mark.django_db
def test_exam_in_the_past_is_refused(linked):
    from common.exceptions import DomainValidationError

    with pytest.raises(DomainValidationError):
        life.exam_add(linked, "ASD", life.today(linked) - timedelta(days=1))


# --- money ------------------------------------------------------------------------------


@pytest.mark.django_db
def test_expense_category_limit_and_undo(linked, calls):
    say("/limit 10000")
    say("-300 такси до универа")
    e = Expense.objects.get(user=linked)
    assert (int(e.amount), e.category) == (300, "TRANSPORT")
    assert "осталось 9 700 сом" in last(calls)
    undo = sent_texts(calls)[-1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    press(undo)
    assert not Expense.objects.filter(user=linked).exists()
    say("-1 250,50 обед")
    assert float(Expense.objects.get(user=linked).amount) == 1250.50
    say("/money")
    assert "🍽 Еда" in last(calls)


def test_category_limit_warning(linked, calls):
    from apps.life.models import CategoryLimit

    CategoryLimit.objects.create(user=linked, category="FOOD", monthly_limit=1000)
    say("-850 обед")
    assert "🟡 🍽 Еда" in last(calls)
    say("-200 ужин")
    assert "лимит 1 000 сом превышен" in last(calls)


def test_guess_category():
    assert life.guess_category("шаурма и чай") == "FOOD"
    assert life.guess_category("непонятно что") == "OTHER"


# --- sleep ------------------------------------------------------------------------------


@pytest.mark.django_db
def test_sleep_buttons_in_morning_and_rating(linked, calls):
    text, markup = bot.view_morning(linked.profile)
    assert "Как спалось?" in text
    assert markup["inline_keyboard"][-1][0]["callback_data"] == "sl:1"
    press("sl:3")
    assert SleepRating.objects.get(user=linked).quality == 3
    text, _ = bot.view_morning(linked.profile)
    assert "Как спалось?" not in text  # asked once a day


# --- quran ------------------------------------------------------------------------------


@pytest.mark.django_db
def test_quran_pages(linked, calls):
    say("коран 5")
    assert "5/604" in last(calls)
    say("/quran 10")
    assert "15/604" in last(calls)


# --- people -----------------------------------------------------------------------------


@pytest.mark.django_db
def test_people_birthday_and_contacted(linked, calls):
    tomorrow = life.today(linked) + timedelta(days=1)
    say(f"/person Мама {tomorrow:%d.%m} 7")
    c = Contact.objects.get(user=linked)
    assert c.every_days == 7
    lines, _ = bot._extra(bot.MORNING, linked.profile)
    assert "👥 Мама: 🎂 завтра день рождения" in lines
    Contact.objects.filter(id=c.id).update(birthday=None, last_contact=life.today(linked) - timedelta(days=9))
    assert life.contacts_due(linked, life.today(linked))[0][1].startswith("давно не общались")
    press(f"pc:{c.id}")
    c.refresh_from_db()
    assert c.last_contact == life.today(linked)


def test_next_birthday_handles_29_february():
    assert life.next_birthday(date(2000, 2, 29), date(2027, 2, 1)) == date(2027, 3, 1)


# --- AI ---------------------------------------------------------------------------------


@pytest.mark.django_db
def test_ask_without_ai_gives_a_plain_reply(linked, calls, settings):
    settings.AI_ENABLED = False
    say("? что у меня завтра")
    assert last(calls).startswith("🤖 ИИ сейчас недоступен")


@pytest.mark.django_db
def test_ask_with_fake_provider_answers(linked, calls, settings):
    settings.AI_ENABLED = True
    settings.AI_PROVIDER = "fake"
    say("? привет")
    assert last(calls).startswith("🤖")
    assert "недоступен" not in last(calls)
