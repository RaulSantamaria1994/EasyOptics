"""Shared YAML/date parsing helpers for infrastructure schema loaders."""

from datetime import date, datetime
from typing import Any


def parse_iso_date(value: Any) -> date:
    """Accept a `date` (not `datetime`) or an ISO 8601 `YYYY-MM-DD` string."""
    if isinstance(value, datetime):
        raise ValueError("expected a calendar date (YYYY-MM-DD), not a datetime")
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            raise ValueError("date cannot be blank")
        return date.fromisoformat(stripped)
    raise ValueError("expected an ISO 8601 date (YYYY-MM-DD)")


def require_non_blank(value: str) -> str:
    """Strip `value` and reject empty/whitespace-only strings."""
    stripped = value.strip()
    if not stripped:
        raise ValueError("must not be empty")
    return stripped


def strip_optional_non_blank(value: str | None) -> str | None:
    """Strip an optional string and reject whitespace-only values."""
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        raise ValueError("must not be blank when provided")
    return stripped
