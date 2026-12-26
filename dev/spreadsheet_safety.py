"""Helpers for safely exporting text to spreadsheet-readable CSV files."""


def spreadsheet_safe_text(value: str) -> str:
    if value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + value
    return value
