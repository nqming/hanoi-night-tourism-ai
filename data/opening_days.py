"""Which days and hours a place is open, and the holidays that upset them.

Schedules are written as in OpenStreetMap ("Tu-Su 08:30-17:00; Mo off"). A text that cannot be read
in full counts as unknown: guessing would send people to a closed door.
"""

from __future__ import annotations

import datetime as dt
import re
from functools import lru_cache
from typing import Any, Dict, Iterable, List, Optional, Tuple

HANOI_TZ = dt.timezone(dt.timedelta(hours=7))
DAYS = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")

Shift = Tuple[float, float]  # hours; past 24 means after midnight
Week = Tuple[Tuple[Shift, ...], ...]  # Monday first, () on a closing day

_TOKEN = re.compile(
    r"\s*(?:(?P<shift>(\d{1,2}):(\d{2})\s*[-–]\s*(\d{1,2}):(\d{2})(?![:\d+]))"
    r"|(?P<days>(Mo|Tu|We|Th|Fr|Sa|Su)[a-z]*(?:\s*[-–]\s*(Mo|Tu|We|Th|Fr|Sa|Su)[a-z]*)?)"
    r"|(?P<holiday>PH|SH)|(?P<always>24/7)|(?P<off>off|closed)|(?P<sep>[,;:]))",
    re.IGNORECASE,
)


@lru_cache(maxsize=4096)
def parse_week(raw: str) -> Optional[Week]:
    """The week described by an opening_hours text, or None when it is not fully understood."""
    text = (raw or "").strip()
    week: List[Optional[List[Shift]]] = [None] * 7
    days: List[int] = []
    shifts: List[Shift] = []
    holiday = off = False
    understood = False

    def close_rule() -> None:
        nonlocal days, shifts, holiday, off, understood
        if shifts or off:
            understood = True
            for day in days or ([] if holiday else range(7)):
                week[day] = list(shifts)
        days, shifts, holiday, off = [], [], False, False

    pos = 0
    while pos < len(text):
        match = _TOKEN.match(text, pos)
        if not match:
            return None
        pos = match.end()
        if match["days"] or match["holiday"]:
            if shifts or off:  # "Mo-Sa 07:00-19:00, Su 07:00-17:00"
                close_rule()
            if match["days"]:
                first = DAYS.index(match[7].capitalize())
                last = DAYS.index((match[8] or match[7]).capitalize())
                days += [(first + i) % 7 for i in range((last - first) % 7 + 1)]
            else:
                holiday = True
        elif match["always"]:
            shifts.append((0.0, 24.0))
        elif match["off"]:
            off = True
        elif match["shift"]:
            h1, m1, h2, m2 = (int(match[i]) for i in range(2, 6))
            opens, closes = h1 + m1 / 60, h2 + m2 / 60
            if h1 > 24 or h2 > 30 or m1 > 59 or m2 > 59:
                return None
            shifts.append((round(opens, 2), round(closes if closes > opens else closes + 24, 2)))
        elif match["sep"] == ";":
            if (days or holiday) and not (shifts or off):
                return None
            close_rule()
    if (days or holiday) and not (shifts or off):
        return None
    close_rule()
    if not understood or not any(week):
        return None
    return tuple(tuple(sorted(day or ())) for day in week)


def week_of(poi: Dict[str, Any]) -> Optional[Week]:
    """`weekly_hours` (looked up by hand or set by the admin) wins over the OpenStreetMap text."""
    raw = poi.get("weekly_hours")
    return parse_week(raw if raw is not None else poi.get("osm_opening_hours") or "")


def with_week(poi: Dict[str, Any]) -> Dict[str, Any]:
    """The record as sent to visitors: `week` is null when the opening days are not known."""
    return {**poi, "week": week_of(poi)}


def same_hours_text(days: Iterable[int], open_hour: float, close_hour: float) -> str:
    """Schedule text for a place with the same hours on each of `days`."""
    def clock(hour: float) -> str:
        total = round(hour * 60)
        return f"{total // 60 % 24:02d}:{total % 60:02d}"

    if close_hour - open_hour >= 24:
        hours = "00:00-24:00"
    else:
        hours = f"{clock(open_hour)}-{'24:00' if close_hour == 24 else clock(close_hour)}"
    return f"{','.join(DAYS[d] for d in sorted(days))} {hours}"


def on_date(poi: Dict[str, Any], date: dt.date, start_hour: float, end_hour: float) -> Dict[str, Any]:
    """The place with the opening hours of `date` that fit the visit best.

    `closed_day` is set when it does not open at all then. Hours past 24 belong to the next morning.
    """
    week = week_of(poi)
    if week is None:
        return with_week(poi)
    shifts = list(week[date.weekday()])
    for opens, closes in week[(date.weekday() + 1) % 7]:
        opens, closes = opens + 24, closes + 24
        if shifts and shifts[-1][1] >= opens:  # open through midnight
            shifts[-1] = (shifts[-1][0], max(closes, shifts[-1][1]))
        elif opens < end_hour and closes > start_hour:
            shifts.append((opens, closes))
    record = {**poi, "week": week}
    if not shifts:
        return {**record, "closed_day": True}

    def fit(shift: Shift) -> Tuple[float, float, float]:
        opens, closes = shift
        overlap = max(0.0, min(closes, end_hour) - max(opens, start_hour))
        return overlap, max(0.0, closes - max(opens, 18.0)), closes - opens

    opens, closes = max(shifts, key=fit)
    if closes - opens >= 24:
        opens, closes = 0.0, 24.0
    return {**record, "open_hour": opens, "close_hour": closes}


def open_on(
    pois: List[Dict[str, Any]], date: Optional[dt.date], start_hour: float, end_hour: float
) -> List[Dict[str, Any]]:
    """Places that open on `date`, with the hours of that day (no date: every place, usual hours)."""
    if date is None:
        return [with_week(p) for p in pois]
    return [p for p in (on_date(p, date, start_hour, end_hour) for p in pois) if not p.get("closed_day")]


# First day of the lunar year in Vietnam
_TET = [dt.date(2026, 2, 17), dt.date(2027, 2, 6), dt.date(2028, 1, 26), dt.date(2029, 2, 13), dt.date(2030, 2, 2)]
# Hùng Kings' Commemoration Day (10th day of the 3rd lunar month)
_HUNG_KINGS = [dt.date(2026, 4, 26), dt.date(2027, 4, 16), dt.date(2028, 4, 4), dt.date(2029, 4, 23), dt.date(2030, 4, 12)]


def holiday_on(date: dt.date) -> Optional[str]:
    """Key of the public holiday around which many places close or change their hours."""
    if any(-3 <= (date - tet).days <= 5 for tet in _TET):
        return "tet"
    if date in _HUNG_KINGS:
        return "hung_kings"
    return {
        (1, 1): "new_year",
        (4, 30): "reunification",
        (5, 1): "reunification",
        (9, 1): "national_day",
        (9, 2): "national_day",
    }.get((date.month, date.day))


def tour_day(now: Optional[dt.datetime] = None) -> dt.date:
    """Today in Hanoi; until 6 in the morning the evening before is still going on."""
    now = now or dt.datetime.now(HANOI_TZ)
    return (now.astimezone(HANOI_TZ) - dt.timedelta(hours=6)).date()
