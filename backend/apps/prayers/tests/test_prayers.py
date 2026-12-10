# ruff: noqa: RUF001  (Russian event titles)
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from apps.prayers.calc import prayer_times
from apps.prayers.models import PrayerSettings
from apps.prayers.services import ensure_prayers, plan_day
from apps.schedule.models import Event

TZ = ZoneInfo("Asia/Bishkek")
BISHKEK = {"lat": 42.8746, "lng": 74.5698, "tz": "Asia/Bishkek"}


def hm(dt):
    return dt.astimezone(TZ).strftime("%H:%M")


def test_times_match_the_published_bishkek_calendar():
    # api.aladhan.com, MWL, Hanafi, 11.12.2026
    t = prayer_times(date(2026, 12, 11), **BISHKEK)
    assert [hm(x) for x in (t.fajr, t.sunrise, t.dhuhr, t.asr, t.maghrib, t.isha)] == [
        "06:40",
        "08:22",
        "12:55",
        "15:46",
        "17:27",
        "19:04",
    ]


def test_summer_times_are_sane():
    t = prayer_times(date(2027, 6, 21), **BISHKEK)
    assert t.fajr < t.sunrise < t.dhuhr < t.asr < t.maghrib < t.isha
    assert hm(t.sunrise) < "06:00"
    assert hm(t.maghrib) > "19:30"


def at(day, hhmm):
    return datetime.combine(day, time.fromisoformat(hhmm), tzinfo=TZ)


def fixed(user, day, start, end, title="Пара"):
    return Event.objects.create(
        user=user,
        title=title,
        timezone="Asia/Bishkek",
        time_type="FIXED",
        start_at=at(day, start),
        end_at=at(day, end),
    )


@pytest.mark.django_db
def test_prayer_moves_out_of_a_class_and_shrinks_in_a_short_gap(user):
    day = date(2026, 12, 12)  # Saturday
    fixed(user, day, "13:00", "14:20")
    fixed(user, day, "15:00", "16:20")
    fixed(user, day, "16:30", "17:50")
    s = PrayerSettings.objects.create(user=user)
    plan = {e["title"]: e for e in plan_day(user, s, day)}
    assert hm(plan["Намаз · Зухр"]["start_at"]) == "14:20"  # after the class, full 25 min fits
    asr = plan["Намаз · Аср"]
    assert hm(asr["start_at"]) == "16:20"
    assert asr["end_at"] - asr["start_at"] == timedelta(minutes=10)
    assert "только фард" in asr["description"]
    assert hm(plan["Намаз · Фаджр"]["start_at"]) == "07:20"  # day starts 07:00, Fajr lasts till sunrise


@pytest.mark.django_db
def test_friday_has_juma_instead_of_zuhr(user):
    s = PrayerSettings.objects.create(user=user)
    titles = [e["title"] for e in plan_day(user, s, date(2026, 12, 11))]
    assert "Жума намаз" in titles
    assert "Намаз · Зухр" not in titles


@pytest.mark.django_db
def test_ensure_is_idempotent_and_respects_disabled(user):
    PrayerSettings.objects.create(user=user)
    assert ensure_prayers(user, days=3, start=date(2027, 1, 4)) == 3
    count = Event.objects.filter(user=user).count()
    assert count == 21  # 5 prayers + morning and evening azkar, 3 days
    assert ensure_prayers(user, days=3, start=date(2027, 1, 4)) == 0
    assert Event.objects.filter(user=user).count() == count
    PrayerSettings.objects.filter(user=user).update(enabled=False)
    assert ensure_prayers(user, days=3, start=date(2027, 1, 10)) == 0


@pytest.mark.django_db
def test_ramadan_adds_suhoor_iftar_taraweeh_and_moves_maghrib(user):
    day = date(2027, 2, 10)  # Wednesday
    s = PrayerSettings.objects.create(user=user, ramadan_start=date(2027, 2, 8), ramadan_end=date(2027, 3, 9))
    plan = {e["title"]: e for e in plan_day(user, s, day)}
    assert {"Сухур", "Ифтар", "Таравих", "Азкары · утро", "Азкары · вечер"} <= set(plan)
    assert plan["Намаз · Магриб"]["start_at"] == plan["Ифтар"]["end_at"]
    assert plan["Сухур"]["end_at"] < plan["Намаз · Фаджр"]["start_at"]
