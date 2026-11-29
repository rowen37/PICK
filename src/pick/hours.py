"""Opening hours: parse OSM `opening_hours` and Vinted Go schedules, then test time windows.

A weekly schedule is a dict {weekday: [(open_minute, close_minute), ...]} with Monday = 0 and
minutes counted from midnight; a missing weekday means closed all day.
"""
from __future__ import annotations

import json
import re

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
DAY_CODES = {"mo": 0, "tu": 1, "we": 2, "th": 3, "fr": 4, "sa": 5, "su": 6}
TIME = r"(\d{1,2}):(\d{2})(?::\d{2})?"
TIME_RANGE = re.compile(rf"^{TIME}\s*(?:-\s*{TIME}|\+)$")
TIME_ONLY = re.compile(rf"^{TIME}$")
DAY_ITEM = re.compile(r"^(mo|tu|we|th|fr|sa|su)(?:\s*-\s*(mo|tu|we|th|fr|sa|su))?$", re.IGNORECASE)
# one whitespace-separated day selector: a day, a range, or a comma list of them, e.g. "Mo,We-Fr"
DAY_TOKEN = re.compile(
    r"^(?:mo|tu|we|th|fr|sa|su)(?:\s*-\s*(?:mo|tu|we|th|fr|sa|su))?(?:,(?:mo|tu|we|th|fr|sa|su)(?:\s*-\s*(?:mo|tu|we|th|fr|sa|su))?)*:?$",
    re.IGNORECASE,
)


def _minute(hour: str, minute: str) -> int:
    value = int(hour) * 60 + int(minute)
    if value > 1440 or int(minute) > 59:
        raise ValueError(f"invalid time {hour}:{minute}")
    return value


def _day_set(text: str) -> set[int] | None:
    """Days named by a selector such as 'Mo-Fr' or 'Mo, We, Fr'; None when it is not plain weekdays."""
    days: set[int] = set()
    for item in re.split(r"[,\s]+", text.strip()):
        if not item:
            continue
        match = DAY_ITEM.match(item.rstrip(":"))
        if not match:
            return None
        start = DAY_CODES[match.group(1).lower()]
        if match.group(2):
            end = DAY_CODES[match.group(2).lower()]
            # ranges may wrap past Sunday, e.g. Sa-Mo
            days |= set(range(start, end + 1)) if start <= end else set(range(start, 7)) | set(end + 1)
        else:
            days.add(start)
    return days


def parse_opening_hours(value: str | None) -> dict[int, list[tuple[int, int]]] | None:
    """Best-effort parse of a single-week OSM opening_hours value.

    Returns None when the value is missing or uses rules this does not understand (months,
    week-of-month rules, school holidays, sunrise/sunset, overnight ranges); those need manual
    entry. Public-holiday rules are ignored because the study windows are ordinary weeks.
    """
    if not value or not value.strip():
        return None
    text = value.strip()
    if text.lower() == "24/7":
        return {day: [(0, 1440)] for day in range(7)}
    if text.lower() in {"closed", "off"}:
        return {}
    schedule: dict[int, list[tuple[int, int]]] = {}
    for rule in text.split(";"):
        rule = rule.strip()
        if not rule or rule.upper().startswith("PH"):
            continue
        tokens = rule.split()
        day_tokens = []
        while tokens and DAY_TOKEN.match(tokens[0]):
            day_tokens.append(tokens.pop(0))
        days = set(range(7)) if not day_tokens else _day_set(" ".join(day_tokens))
        if days is None:
            return None
        rest = " ".join(tokens).strip()
        if rest.lower() in {"off", "closed"}:
            ranges: list[tuple[int, int]] = []
        else:
            ranges = []
            for part in rest.split(","):
                match = TIME_RANGE.match(part.strip())
                if not match:
                    return None
                try:
                    start = _minute(match.group(1), match.group(2))
                    # "09:00+" means open-ended: treat as open until midnight
                    end = 1440 if match.group(3) is None else _minute(match.group(3), match.group(4))
                except ValueError:
                    return None
                if end <= start:  # overnight ranges need next-day logic, so leave them for manual entry
                    return None
                ranges.append((start, end))
        for day in days:  # a later rule replaces an earlier one for the same weekday
            schedule[day] = list(ranges)
    return schedule


def from_business_hours(rows: list[dict]) -> dict[int, list[tuple[int, int]]]:
    """Schedule from Vinted Go's `business_hours` list of {day, open, close}."""
    schedule = {}
    for row in rows or []:
        if row.get("day") not in DAYS:
            continue
        open_minute, close_minute = _minute(*row["open"].split(":")), _minute(*row["close"].split(":"))
        schedule[DAY_CODES[row["day"][:2]]] = [(open_minute, close_minute)]
    return schedule


def from_day_columns(row) -> dict[int, list[tuple[int, int]]]:
    """Schedule from a manual table with <day>_open / <day>_close columns; blanks are closed days."""
    schedule = {}
    for day, name in enumerate(DAYS):
        opening, closing = row.get(f"{name}_open"), row.get(f"{name}_close")
        if opening and closing and str(opening).strip() and str(closing).strip():
            schedule[day] = [(_minute(*str(opening).strip().split(":")), _minute(*str(closing).strip().split(":")))]
    return schedule


def is_open(schedule: dict | None, weekday: int, minute: int) -> bool | None:
    """None when hours are unknown, otherwise whether the schedule covers the moment."""
    if schedule is None:
        return None
    return any(start <= minute < end for start, end in schedule.get(weekday, []))


def to_json(schedule: dict | None) -> str:
    return "" if schedule is None else json.dumps({str(day): spans for day, spans in sorted(schedule.items())}, separators=(",", ":"))


def from_json(text) -> dict | None:
    """Reverse of `to_json`; NaN from a CSV round-trip also means unknown."""
    if not isinstance(text, str) or not text or text == "nan":
        return None
    return {int(day): [tuple(span) for span in spans] for day, spans in json.loads(text).items()}
