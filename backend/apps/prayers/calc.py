"""Prayer times from the sun's position, no network (the PrayTimes.org method).

Fajr and Isha use the twilight angles of the chosen method; Asr uses the shadow
factor (1 = Shafi'i, 2 = Hanafi). Accuracy is about a minute, as with the usual
online calendars.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


def _sin(d: float) -> float:
    return math.sin(math.radians(d))


def _cos(d: float) -> float:
    return math.cos(math.radians(d))


def _tan(d: float) -> float:
    return math.tan(math.radians(d))


def _arcsin(x: float) -> float:
    return math.degrees(math.asin(x))


def _arccos(x: float) -> float:
    return math.degrees(math.acos(max(-1.0, min(1.0, x))))


def _arccot(x: float) -> float:
    return math.degrees(math.atan(1 / x))


def _fix(a: float, b: float) -> float:
    return a - b * math.floor(a / b)


def _sun(jd: float) -> tuple[float, float]:
    """(declination in degrees, equation of time in hours) for a Julian date."""
    d = jd - 2451545.0
    g = _fix(357.529 + 0.98560028 * d, 360)
    q = _fix(280.459 + 0.98564736 * d, 360)
    lon = _fix(q + 1.915 * _sin(g) + 0.020 * _sin(2 * g), 360)
    e = 23.439 - 0.00000036 * d
    ra = math.degrees(math.atan2(_cos(e) * _sin(lon), _cos(lon))) / 15
    return _arcsin(_sin(e) * _sin(lon)), q / 15 - _fix(ra, 24)


@dataclass(frozen=True)
class Times:
    fajr: datetime
    sunrise: datetime
    dhuhr: datetime
    asr: datetime
    maghrib: datetime
    isha: datetime


def prayer_times(
    day: date,
    *,
    lat: float,
    lng: float,
    tz: str,
    fajr_angle: float = 18.0,
    isha_angle: float = 17.0,
    asr_factor: int = 2,
) -> Times:
    zone = ZoneInfo(tz)
    offset = datetime.combine(day, time(12), tzinfo=zone).utcoffset().total_seconds() / 3600
    jd = day.toordinal() + 1721424.5 - lng / 360

    def noon(t: float) -> float:
        return _fix(12 - _sun(jd + t / 24)[1], 24)

    def angle_time(angle: float, t: float, before_noon: bool) -> float:
        decl = _sun(jd + t / 24)[0]
        h = _arccos((-_sin(angle) - _sin(decl) * _sin(lat)) / (_cos(decl) * _cos(lat))) / 15
        return noon(t) - h if before_noon else noon(t) + h

    def asr_time(t: float) -> float:
        decl = _sun(jd + t / 24)[0]
        return angle_time(-_arccot(asr_factor + _tan(abs(lat - decl))), t, False)

    # times in hours of local solar day; one refinement pass moves each sun position to its own time
    t = {"fajr": 5.0, "sunrise": 6.0, "dhuhr": 12.0, "asr": 13.0, "maghrib": 18.0, "isha": 18.0}
    for _ in range(2):
        t = {
            "fajr": angle_time(fajr_angle, t["fajr"], True),
            "sunrise": angle_time(0.833, t["sunrise"], True),
            "dhuhr": noon(t["dhuhr"]),
            "asr": asr_time(t["asr"]),
            "maghrib": angle_time(0.833, t["maghrib"], False),
            "isha": angle_time(isha_angle, t["isha"], False),
        }

    midnight = datetime.combine(day, time(0), tzinfo=zone)

    def at(hours: float) -> datetime:
        return midnight + timedelta(minutes=round((hours + offset - lng / 15) * 60))

    return Times(
        fajr=at(t["fajr"]),
        sunrise=at(t["sunrise"]),
        dhuhr=at(t["dhuhr"]),
        asr=at(t["asr"]),
        maghrib=at(t["maghrib"]),
        isha=at(t["isha"]),
    )
