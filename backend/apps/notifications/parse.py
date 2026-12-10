"""Due dates in plain Russian: "сдать лабу в пятницу", "позвонить завтра в 15:00".

Only the forms people actually say are understood; anything else stays in the title.
"""

from __future__ import annotations

import re
from datetime import date, time, timedelta

WEEKDAYS = {
    "понедельник": 0,
    "вторник": 1,
    "среду": 2,
    "среда": 2,
    "четверг": 3,
    "пятницу": 4,
    "пятница": 4,
    "субботу": 5,
    "суббота": 5,
    "воскресенье": 6,
}
RELATIVE = {"сегодня": 0, "завтра": 1, "послезавтра": 2}

_DAY = re.compile(
    r"\b(?:до\s+|к\s+|в\s+|во\s+)?(" + "|".join(sorted(RELATIVE, key=len, reverse=True)) + r")\b", re.I
)
_WEEKDAY = re.compile(r"\b(?:до\s+|к\s+|в\s+|во\s+)?(" + "|".join(WEEKDAYS) + r")\b", re.I)
# "глава 2.3" is not a date: a bare D.M needs "до", "к", "на" or "в" in front
_DATE = re.compile(r"\b(?:до|к|на|в)\s+(\d{1,2})\.(\d{1,2})\b")
# "в 5 магазинах" is not a time: H alone must end the text or be followed by an hour word
_HOUR_WORDS = r"(?:ч|час|часа|часов|утра|вечера|дня)"
_TIME = re.compile(r"\b(?:в|к|до)\s+(\d{1,2})(?::(\d{2})|(?=\s*" + _HOUR_WORDS + r"?\s*$))", re.I)


def parse_due(text: str, today: date) -> tuple[str, date | None, time | None]:
    """(title without the date words, due date, due time)."""
    title, day, at = text, None, None

    if m := _DATE.search(title):
        d, mo = int(m.group(1)), int(m.group(2))
        try:
            day = date(today.year, mo, d)
            if day < today:
                day = date(today.year + 1, mo, d)  # "05.01" said in December means next year
            title = title[: m.start()] + title[m.end() :]
        except ValueError:
            day = None
    if day is None and (m := _DAY.search(title)):
        day = today + timedelta(days=RELATIVE[m.group(1).lower()])
        title = title[: m.start()] + title[m.end() :]
    if day is None and (m := _WEEKDAY.search(title)):
        ahead = (WEEKDAYS[m.group(1).lower()] - today.weekday()) % 7 or 7  # "в пятницу" on Friday = next week
        day = today + timedelta(days=ahead)
        title = title[: m.start()] + title[m.end() :]
    if (m := _TIME.search(title)) and int(m.group(1)) < 24 and int(m.group(2) or 0) < 60:
        at = time(int(m.group(1)), int(m.group(2) or 0))
        title = title[: m.start()] + title[m.end() :]
        title = re.sub(r"\s*\b" + _HOUR_WORDS + r"\s*$", "", title, flags=re.I)
        day = day or today

    title = re.sub(r"\s{2,}", " ", title).strip(" ,.-")
    return (title or text.strip()), day, at
