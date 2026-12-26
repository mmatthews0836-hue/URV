"""Locale-independent formatting and parsing for displayed calendar dates."""

from datetime import date
import re


MONTHS = (
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
    "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
)
FULL_MONTHS = (
    "JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE",
    "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER",
)


def format_display_date(value: date) -> str:
    return "{:04d} {} {:02d}".format(value.year, MONTHS[value.month - 1], value.day)


def parse_date_input(value: str) -> date:
    """Parse display, legacy ISO, or unambiguous English month-first dates."""
    text = value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return date.fromisoformat(text)
    match = re.fullmatch(r"(\d{4}) ([A-Za-z]{3}) (\d{2})", text)
    if match is not None:
        month = match.group(2).upper()
        if month not in MONTHS:
            raise ValueError("Invalid English month abbreviation")
        return date(int(match.group(1)), MONTHS.index(month) + 1, int(match.group(3)))
    match = re.fullmatch(r"([A-Za-z]+) (\d{1,2}),? (\d{4})", text)
    if match is not None:
        month = match.group(1).upper()
        if month in MONTHS:
            return date(int(match.group(3)), MONTHS.index(month) + 1, int(match.group(2)))
        if month in FULL_MONTHS:
            return date(int(match.group(3)), FULL_MONTHS.index(month) + 1, int(match.group(2)))
    raise ValueError("Expected YYYY MMM DD")


def format_known_date(value: str) -> str:
    """Format complete known dates, preserving unknown or partial source values."""
    if not value:
        return value
    try:
        return format_display_date(parse_date_input(value))
    except ValueError:
        return value


def format_month_day(value: str) -> str:
    """Format a complete or month-day date without displaying its year."""
    text = value.strip()
    if not text:
        return ""
    try:
        day = parse_date_input(text)
    except ValueError:
        match = re.fullmatch(r"([A-Za-z]+)\s+(\d{1,2})", text)
        if match is None:
            raise ValueError("Invalid month and day") from None
        month = match.group(1).upper()
        if month in MONTHS:
            number = MONTHS.index(month) + 1
        elif month in FULL_MONTHS:
            number = FULL_MONTHS.index(month) + 1
        else:
            raise ValueError("Invalid month and day") from None
        day = date(2000, number, int(match.group(2)))
    return "{} {:02d}".format(MONTHS[day.month - 1], day.day)
