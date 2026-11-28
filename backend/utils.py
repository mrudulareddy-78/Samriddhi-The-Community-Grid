"""Small shared helpers."""
import hashlib
import json
from datetime import datetime, timedelta, timezone

from flask import jsonify


class ApiError(Exception):
    def __init__(self, message, status=400, details=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.details = details


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    s = s.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def hours_between(a: str | None, b: str | None) -> float | None:
    da, db_ = parse_iso(a), parse_iso(b)
    if not da or not db_:
        return None
    return (db_ - da).total_seconds() / 3600.0


def add_hours(s: str, hours: float) -> str:
    return iso(parse_iso(s) + timedelta(hours=hours))


def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha256_hex(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def ok(data=None, status=200, **extra):
    body = {"ok": True}
    if data is not None:
        body["data"] = data
    body.update(extra)
    return jsonify(body), status


def clean_str(value, field, *, required=True, min_len=1, max_len=2000):
    if value is None:
        value = ""
    if not isinstance(value, str):
        value = str(value)
    value = value.strip()
    if not value:
        if required:
            raise ApiError(f"{field} is required", 422, {"field": field})
        return None
    if len(value) < min_len:
        raise ApiError(f"{field} must be at least {min_len} characters", 422, {"field": field})
    if len(value) > max_len:
        raise ApiError(f"{field} must be at most {max_len} characters", 422, {"field": field})
    return value
