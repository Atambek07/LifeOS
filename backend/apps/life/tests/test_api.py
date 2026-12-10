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
    assert res.json()["tickets_done"] == 30  # capped at the total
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


def test_delete_keeps_same_subject_exam_events(api_client, user):
    first = (life.today(user) + timedelta(days=4)).isoformat()
    second = (life.today(user) + timedelta(days=6)).isoformat()
    a = api_client.post(f"{URL}exams/", {"subject": "Физика", "date": first}, format="json").json()["exam"]
    api_client.post(f"{URL}exams/", {"subject": "Физика", "date": second}, format="json")
    api_client.delete(f"{URL}exams/{a['id']}/")
    live = Event.objects.filter(user=user, deleted_at__isnull=True)
    assert live.filter(title="📝 Экзамен · Физика").count() == 1
    assert live.filter(title="Подготовка · Физика").exists()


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
