# ruff: noqa: RUF001  (Russian event titles)
from datetime import timedelta

import pytest

from apps.life import services as life
from apps.schedule.models import Event

pytestmark = pytest.mark.django_db
URL = "/api/v1/life/"


def test_exam_flow_plans_and_cleans_schedule(api_client, user):
    day = (life.today(user) + timedelta(days=5)).isoformat()
    res = api_client.post(
        f"{URL}exams/", {"subject": "Алгоритмы", "date": day, "tickets_total": 30}, format="json"
    )
    assert res.status_code == 201, res.json()
    exam = res.json()["exam"]
    assert res.json()["blocks"] >= 1
    assert Event.objects.filter(user=user, title__endswith="Алгоритмы", deleted_at__isnull=True).count() > 1

    res = api_client.patch(f"{URL}exams/{exam['id']}/", {"tickets_done": 99}, format="json")
    assert res.json()["exam"]["tickets_done"] == 30  # capped at the total
    assert [e["subject"] for e in api_client.get(URL).json()["exams"]] == ["Алгоритмы"]

    assert api_client.delete(f"{URL}exams/{exam['id']}/").status_code == 204
    assert api_client.get(URL).json()["exams"] == []
    assert not Event.objects.filter(user=user, title__endswith="Алгоритмы", deleted_at__isnull=True).exists()


def test_past_exam_rejected(api_client, user):
    day = (life.today(user) - timedelta(days=1)).isoformat()
    assert api_client.post(f"{URL}exams/", {"subject": "X", "date": day}, format="json").status_code == 400


def test_money(api_client):
    a = api_client.post(f"{URL}expenses/", {"amount": "350", "note": "обед"}, format="json").json()
    assert a["category"] == "FOOD"
    b = api_client.post(f"{URL}expenses/", {"amount": "100", "note": "", "category": "FUN"}, format="json")
    assert b.json()["category"] == "FUN"
    assert api_client.post(f"{URL}expenses/", {"amount": "abc"}, format="json").status_code == 400
    assert api_client.put(f"{URL}budget/", {"monthly_limit": "20000"}, format="json").status_code == 200

    money = api_client.get(URL).json()["money"]
    assert float(money["month_total"]) == 450 and float(money["today_total"]) == 450
    assert float(money["monthly_limit"]) == 20000
    assert [c["category"] for c in money["by_category"]] == ["FOOD", "FUN"]

    assert api_client.delete(f"{URL}expenses/{a['id']}/").status_code == 204
    assert float(api_client.get(URL).json()["money"]["month_total"]) == 100


def test_sleep_upsert_and_future(api_client, user):
    today = life.today(user).isoformat()
    api_client.put(f"{URL}sleep/", {"date": today, "quality": 1}, format="json")
    api_client.put(f"{URL}sleep/", {"date": today, "quality": 3}, format="json")
    assert api_client.get(URL).json()["sleep"] == [{"date": today, "quality": 3}]
    tomorrow = (life.today(user) + timedelta(days=1)).isoformat()
    assert api_client.put(f"{URL}sleep/", {"date": tomorrow, "quality": 2}, format="json").status_code == 400
    assert api_client.put(f"{URL}sleep/", {"date": today, "quality": 4}, format="json").status_code == 400


def test_contacts(api_client, user):
    c = api_client.post(
        f"{URL}contacts/", {"name": "Мама", "birthday": "29.02", "every_days": 3}, format="json"
    )
    assert c.status_code == 201, c.json()
    cid = c.json()["id"]
    assert (
        api_client.post(f"{URL}contacts/", {"name": "X", "birthday": "31.02"}, format="json").status_code
        == 400
    )
    row = api_client.get(URL).json()["contacts"][0]
    assert row["name"] == "Мама" and row["next_birthday"] and row["due"] is None
    assert (
        api_client.post(f"{URL}contacts/{cid}/touch/").json()["last_contact"] == life.today(user).isoformat()
    )
    assert api_client.delete(f"{URL}contacts/{cid}/").status_code == 204


def test_isolation(api_client, other_client, user):
    exam = api_client.post(
        f"{URL}exams/",
        {"subject": "S", "date": (life.today(user) + timedelta(days=3)).isoformat()},
        format="json",
    ).json()["exam"]
    e = api_client.post(f"{URL}expenses/", {"amount": "5"}, format="json").json()
    c = api_client.post(f"{URL}contacts/", {"name": "P"}, format="json").json()
    assert (
        other_client.patch(f"{URL}exams/{exam['id']}/", {"tickets_done": 1}, format="json").status_code == 404
    )
    assert other_client.delete(f"{URL}exams/{exam['id']}/").status_code == 404
    assert other_client.delete(f"{URL}expenses/{e['id']}/").status_code == 404
    assert other_client.post(f"{URL}contacts/{c['id']}/touch/").status_code == 404
    assert other_client.get(URL).json()["exams"] == []


def test_same_subject_upcoming_exam_rejected(api_client, user):
    first = (life.today(user) + timedelta(days=4)).isoformat()
    second = (life.today(user) + timedelta(days=6)).isoformat()
    a = api_client.post(f"{URL}exams/", {"subject": "Физика", "date": first}, format="json").json()["exam"]
    assert (
        api_client.post(f"{URL}exams/", {"subject": "физика", "date": second}, format="json").status_code
        == 400
    )
    b = api_client.post(f"{URL}exams/", {"subject": "Физика 2", "date": second}, format="json").json()["exam"]
    assert api_client.patch(f"{URL}exams/{b['id']}/", {"subject": "Физика"}, format="json").status_code == 400
    # sending the unchanged subject back with other fields is fine
    res = api_client.patch(f"{URL}exams/{a['id']}/", {"subject": "Физика", "tickets_total": 5}, format="json")
    assert res.status_code == 200, res.json()


def test_replan_keeps_done_blocks(api_client, user):
    d1 = (life.today(user) + timedelta(days=5)).isoformat()
    exam = api_client.post(f"{URL}exams/", {"subject": "Био", "date": d1}, format="json").json()["exam"]
    block = exam["prep"][0]["id"]
    api_client.post(f"{URL}prep/{block}/done/")
    api_client.patch(f"{URL}exams/{exam['id']}/", {"prep_minutes": 60}, format="json")
    assert Event.objects.get(id=block).deleted_at is None


@pytest.mark.parametrize("amount", ["NaN", "Infinity", "0.001", "0"])
def test_bad_amounts(api_client, amount):
    assert api_client.post(f"{URL}expenses/", {"amount": amount}, format="json").status_code == 400


def test_due_is_a_code(api_client, user):
    api_client.post(f"{URL}contacts/", {"name": "Друг", "every_days": 1}, format="json")
    from apps.life.models import Contact

    Contact.objects.filter(name="Друг").update(last_contact=life.today(user) - timedelta(days=5))
    assert api_client.get(URL).json()["contacts"][0]["due"] == {"kind": "silent", "days": 5}


def test_spirit_settings_replan_and_quran(api_client, user):
    res = api_client.get(f"{URL}spirit/").json()
    assert set(res["times"]) == {"fajr", "sunrise", "dhuhr", "asr", "maghrib", "isha"}
    assert res["quran"] is None

    start = (life.today(user) + timedelta(days=2)).isoformat()
    end = (life.today(user) + timedelta(days=5)).isoformat()
    res = api_client.patch(f"{URL}spirit/", {"ramadan_start": start, "ramadan_end": end}, format="json")
    assert res.status_code == 200, res.json()
    live = Event.objects.filter(user=user, deleted_at__isnull=True)
    assert live.filter(title="Сухур").exists() and live.filter(title="Таравих").exists()
    assert live.filter(title="Сухур").count() == 4  # replanning does not duplicate

    bad = api_client.patch(f"{URL}spirit/", {"ramadan_start": end, "ramadan_end": start}, format="json")
    assert bad.status_code == 400

    q = api_client.post(f"{URL}quran/", {"pages": 5}, format="json").json()
    assert float(q["done"]) == 5 and float(q["total"]) == 604


def test_money_edit_income_limits_and_compare(api_client, user):
    from apps.life.models import Expense

    e = api_client.post(f"{URL}expenses/", {"amount": "100", "note": "кофе"}, format="json").json()
    res = api_client.patch(
        f"{URL}expenses/{e['id']}/", {"amount": "120,5", "note": " чай ", "category": "FUN"}, format="json"
    )
    assert res.status_code == 200, res.json()
    assert (
        res.json()["amount"] == "120.50" and res.json()["note"] == "чай" and res.json()["category"] == "FUN"
    )
    tomorrow = (life.today(user) + timedelta(days=1)).isoformat()
    assert (
        api_client.patch(f"{URL}expenses/{e['id']}/", {"spent_on": tomorrow}, format="json").status_code
        == 400
    )
    assert api_client.patch(f"{URL}expenses/{e['id']}/", {"amount": "NaN"}, format="json").status_code == 400

    # last month: one expense early in the month, one late
    first = life.today(user).replace(day=1)
    prev = (first - timedelta(days=1)).replace(day=1)
    Expense.objects.create(user=user, amount=50, spent_on=prev, category="FOOD")
    Expense.objects.create(user=user, amount=900, spent_on=first - timedelta(days=1), category="FOOD")

    i = api_client.post(f"{URL}incomes/", {"amount": "15000", "note": "стипендия"}, format="json")
    assert i.status_code == 201, i.json()
    assert (
        api_client.put(
            f"{URL}budget/", {"category_limits": {"FUN": "100", "FOOD": "0"}}, format="json"
        ).status_code
        == 200
    )
    assert (
        api_client.put(f"{URL}budget/", {"category_limits": {"XXX": "1"}}, format="json").status_code == 400
    )

    m = api_client.get(URL).json()["money"]
    assert float(m["month_income"]) == 15000 and m["incomes"][0]["note"] == "стипендия"
    assert float(m["prev_month_total"]) == 950
    assert float(m["prev_month_same_day"]) in (50, 950)  # 950 only when today is the month's last day
    assert {k: float(v) for k, v in m["category_limits"].items()} == {"FUN": 100}
    assert [(d["date"], float(d["total"])) for d in m["daily"]] == [(life.today(user).isoformat(), 120.5)]
    assert api_client.delete(f"{URL}incomes/{i.json()['id']}/").status_code == 204


def test_exam_edit_replans_and_prep_done(api_client, user):
    d1 = (life.today(user) + timedelta(days=5)).isoformat()
    exam = api_client.post(f"{URL}exams/", {"subject": "Химия", "date": d1}, format="json").json()["exam"]
    assert exam["prep"] and exam["classes_left"] == 0
    d2 = (life.today(user) + timedelta(days=8)).isoformat()
    res = api_client.patch(f"{URL}exams/{exam['id']}/", {"date": d2, "tickets_total": 10}, format="json")
    assert res.status_code == 200, res.json()
    live = Event.objects.filter(user=user, deleted_at__isnull=True, title="📝 Экзамен · Химия")
    tz = life._tz(user)
    assert [e.start_at.astimezone(tz).date().isoformat() for e in live] == [d2]

    block = res.json()["exam"]["prep"][0]["id"]
    assert api_client.post(f"{URL}prep/{block}/done/").json()["status"] == "DONE"
    assert api_client.post(f"{URL}prep/{block}/done/").json()["status"] == "PLANNED"
    other = Event.objects.filter(user=user, title="📝 Экзамен · Химия", deleted_at__isnull=True).first()
    assert api_client.post(f"{URL}prep/{other.id}/done/").status_code == 404  # not a prep block

    past = (life.today(user) - timedelta(days=1)).isoformat()
    assert api_client.patch(f"{URL}exams/{exam['id']}/", {"date": past}, format="json").status_code == 400


def test_sleep_effect(api_client, user):
    from datetime import datetime, time

    from apps.life.models import SleepRating

    assert api_client.get(URL).json()["sleep_effect"] == {"rated": 0}
    tz = life._tz(user)
    today = life.today(user)
    for i, (quality, done) in enumerate([(3, True), (3, True), (1, False), (1, True), (2, True)], start=1):
        day = today - timedelta(days=i)
        SleepRating.objects.create(user=user, date=day, quality=quality)
        start = datetime.combine(day, time(18), tzinfo=tz)
        Event.objects.create(
            user=user,
            title="English",
            time_type="PERSONAL",
            timezone=str(tz),
            start_at=start,
            end_at=start + timedelta(hours=1),
            status="DONE" if done else "PLANNED",
        )
    eff = api_client.get(URL).json()["sleep_effect"]
    assert eff == {"rated": 5, "good": {"pct": 100, "blocks": 2}, "bad": {"pct": 50, "blocks": 2}}


def test_replan_keeps_users_own_similar_events(api_client, user):
    from datetime import datetime, time

    tz = life._tz(user)
    start = datetime.combine(life.today(user) + timedelta(days=3), time(19), tzinfo=tz)
    own = Event.objects.create(
        user=user,
        title="Ифтар у родителей",
        time_type="PERSONAL",
        timezone=str(tz),
        start_at=start,
        end_at=start + timedelta(hours=2),
    )
    api_client.patch(f"{URL}spirit/", {"city": "Ош", "latitude": 40.5, "longitude": 72.8}, format="json")
    own.refresh_from_db()
    assert own.deleted_at is None
    before = Event.objects.filter(user=user, deleted_at__isnull=True).count()
    api_client.patch(f"{URL}spirit/", {"city": "Ош"}, format="json")  # no change, no replan
    assert Event.objects.filter(user=user, deleted_at__isnull=True).count() == before
