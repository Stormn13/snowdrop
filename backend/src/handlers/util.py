from __future__ import annotations

import re
from datetime import datetime, timezone

ISO_TS_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
DEMO_SESSION_RE = re.compile(r"^[0-9a-f]{24}$")
YEAR_RE = re.compile(r"^\d{4}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def iso_ts(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime(ISO_TS_FORMAT)


def utc_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def is_valid_safe_id(value: object) -> bool:
    return isinstance(value, str) and bool(SAFE_ID_RE.match(value))


def is_valid_demo_session_id(value: object) -> bool:
    return isinstance(value, str) and bool(DEMO_SESSION_RE.match(value))


def is_valid_date(value: object) -> bool:
    if not isinstance(value, str) or not DATE_RE.match(value):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False
