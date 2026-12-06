"""Deterministic temporal reasoning and half-open validity interval logic."""

from __future__ import annotations

import calendar
import re
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from backend.models.memory import MemoryRecord, MemoryStatus


MONTHS = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}


def parse_datetime_utc(value: Optional[str], default_year: Optional[int] = None) -> Optional[datetime]:
    """Parse an ISO date/datetime or common natural-language date into UTC datetime."""
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None

    ref_year = default_year or datetime.now(timezone.utc).year

    m_iso_date = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text)
    if m_iso_date:
        y, mo, d = int(m_iso_date.group(1)), int(m_iso_date.group(2)), int(m_iso_date.group(3))
        try:
            return datetime(y, mo, d, 0, 0, 0, tzinfo=timezone.utc)
        except ValueError:
            return None

    try:
        iso_candidate = text.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass

    m_ym = re.fullmatch(r"(\d{4})-(\d{2})", text)
    if m_ym:
        y, mo = int(m_ym.group(1)), int(m_ym.group(2))
        try:
            return datetime(y, mo, 1, 0, 0, 0, tzinfo=timezone.utc)
        except ValueError:
            return None

    lowered = text.lower().strip()
    m_mdy = re.fullmatch(r"([a-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(\d{4}))?", lowered)
    if m_mdy and m_mdy.group(1) in MONTHS:
        mo = MONTHS[m_mdy.group(1)]
        d = int(m_mdy.group(2))
        y = int(m_mdy.group(3)) if m_mdy.group(3) else ref_year
        try:
            return datetime(y, mo, d, 0, 0, 0, tzinfo=timezone.utc)
        except ValueError:
            return None

    m_dmy = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]+)(?:,?\s*(\d{4}))?", lowered)
    if m_dmy and m_dmy.group(2) in MONTHS:
        d = int(m_dmy.group(1))
        mo = MONTHS[m_dmy.group(2)]
        y = int(m_dmy.group(3)) if m_dmy.group(3) else ref_year
        try:
            return datetime(y, mo, d, 0, 0, 0, tzinfo=timezone.utc)
        except ValueError:
            return None

    m_my = re.fullmatch(r"([a-z]+)(?:\s+(\d{4}))?", lowered)
    if m_my and m_my.group(1) in MONTHS:
        mo = MONTHS[m_my.group(1)]
        y = int(m_my.group(2)) if m_my.group(2) else ref_year
        try:
            return datetime(y, mo, 1, 0, 0, 0, tzinfo=timezone.utc)
        except ValueError:
            return None

    return None


def parse_query_time_range(
    time_expr: Optional[str],
    default_year: Optional[int] = None,
) -> Optional[Tuple[datetime, datetime]]:
    """Convert a query time reference ('February', '2026-02-15', '2026-02') into a half-open [start, end) range."""
    if not time_expr or not isinstance(time_expr, str):
        return None
    text = time_expr.strip().lower()
    if not text:
        return None

    ref_year = default_year or datetime.now(timezone.utc).year

    m_my = re.fullmatch(r"(?:in\s+)?([a-z]+)(?:\s+(\d{4}))?", text)
    if m_my and m_my.group(1) in MONTHS:
        mo = MONTHS[m_my.group(1)]
        y = int(m_my.group(2)) if m_my.group(2) else ref_year
        try:
            start = datetime(y, mo, 1, 0, 0, 0, tzinfo=timezone.utc)
            days_in_month = calendar.monthrange(y, mo)[1]
        except (ValueError, calendar.IllegalMonthError):
            return None
        end = start + timedelta(days=days_in_month)
        return (start, end)

    m_ym = re.fullmatch(r"(\d{4})-(\d{2})", text)
    if m_ym:
        y, mo = int(m_ym.group(1)), int(m_ym.group(2))
        try:
            start = datetime(y, mo, 1, 0, 0, 0, tzinfo=timezone.utc)
            days_in_month = calendar.monthrange(y, mo)[1]
        except (ValueError, calendar.IllegalMonthError):
            return None
        end = start + timedelta(days=days_in_month)
        return (start, end)

    m_y = re.fullmatch(r"(?:in\s+)?(\d{4})", text)
    if m_y:
        y = int(m_y.group(1))
        try:
            return (
                datetime(y, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
                datetime(y + 1, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            )
        except ValueError:
            return None

    dt = parse_datetime_utc(text, default_year=ref_year)
    if dt is not None:
        if dt.hour == 0 and dt.minute == 0 and dt.second == 0:
            return (dt, dt + timedelta(days=1))
        return (dt, dt + timedelta(seconds=1))

    return None


def extract_date_mentions(text: str, reference_date: Optional[str] = None) -> list[str]:
    """Extract normalized ISO date strings (YYYY-MM-DD) found in text."""
    ref_dt = parse_datetime_utc(reference_date) or datetime.now(timezone.utc)
    ref_year = ref_dt.year
    found: list[str] = []

    for m in re.finditer(r"\b(\d{4}-\d{2}-\d{2})\b", text):
        found.append(m.group(1))

    month_pattern = "|".join(sorted(MONTHS.keys(), key=len, reverse=True))
    for m in re.finditer(rf"\b({month_pattern})\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s*(\d{{4}}))?\b", text, re.IGNORECASE):
        mo = MONTHS[m.group(1).lower()]
        d = int(m.group(2))
        y = int(m.group(3)) if m.group(3) else ref_year
        try:
            dt = datetime(y, mo, d, tzinfo=timezone.utc)
            found.append(dt.date().isoformat())
        except ValueError:
            continue

    for m in re.finditer(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({month_pattern})(?:,?\s*(\d{{4}}))?\b", text, re.IGNORECASE):
        d = int(m.group(1))
        mo = MONTHS[m.group(2).lower()]
        y = int(m.group(3)) if m.group(3) else ref_year
        try:
            dt = datetime(y, mo, d, tzinfo=timezone.utc)
            found.append(dt.date().isoformat())
        except ValueError:
            continue

    seen = set()
    unique: list[str] = []
    for item in found:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


class TemporalEngine:
    """Evaluates half-open validity intervals [valid_from, valid_to) and temporal ordering."""

    @staticmethod
    def normalize_date_str(value: Optional[str], default_year: Optional[int] = None) -> Optional[str]:
        if not value:
            return None
        dt = parse_datetime_utc(value, default_year=default_year)
        if not dt:
            return None
        if dt.hour == 0 and dt.minute == 0 and dt.second == 0:
            return dt.date().isoformat()
        return dt.isoformat()

    @staticmethod
    def is_valid_at(memory: MemoryRecord, as_of: Optional[datetime] = None) -> bool:
        """Check whether memory is valid at instant `as_of` using [valid_from, valid_to)."""
        target = as_of or datetime.now(timezone.utc)
        vf = parse_datetime_utc(memory.valid_from, default_year=target.year)
        vt = parse_datetime_utc(memory.valid_to, default_year=target.year)

        if vf is not None and target < vf:
            return False
        if vt is not None and target >= vt:
            return False

        if as_of is None and memory.status == MemoryStatus.HISTORICAL:
            return False

        return True

    @staticmethod
    def overlaps_range(memory: MemoryRecord, start: datetime, end: datetime) -> bool:
        """Check whether memory's [valid_from, valid_to) overlaps [start, end)."""
        vf = parse_datetime_utc(memory.valid_from, default_year=start.year)
        vt = parse_datetime_utc(memory.valid_to, default_year=start.year)

        if vf is not None and vf >= end:
            return False
        if vt is not None and vt <= start:
            return False

        if vf is None and vt is None:
            obs = parse_datetime_utc(memory.observed_at, default_year=start.year)
            if memory.status in (MemoryStatus.HISTORICAL, MemoryStatus.UNCERTAIN, MemoryStatus.DISPUTED):
                return obs is not None and obs < end
            return True

        return True

    @staticmethod
    def compare_dates(date_a: Optional[str], date_b: Optional[str]) -> Optional[int]:
        """Return -1 if a < b, 0 if equal, 1 if a > b, or None if either is unparseable."""
        dt_a = parse_datetime_utc(date_a)
        dt_b = parse_datetime_utc(date_b)
        if dt_a is None or dt_b is None:
            return None
        if dt_a < dt_b:
            return -1
        if dt_a > dt_b:
            return 1
        return 0
