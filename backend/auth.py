"""Authentication (signed bearer tokens) and role-based authorisation scopes."""
import re
import time
import threading
from functools import wraps

from flask import current_app, g, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from .config import Config
from .constants import CATEGORIES, CLOSED, RESOLVED
from .db import get_db
from .utils import ApiError

PASSWORD_RE = re.compile(r"^(?=.*[A-Za-z])(?=.*\d).{8,128}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(pw: str) -> str:
    return generate_password_hash(pw, method="pbkdf2:sha256:260000", salt_length=16)


def verify_password(hashed: str, pw: str) -> bool:
    return check_password_hash(hashed, pw)


def validate_password(pw: str):
    if not pw or not PASSWORD_RE.match(pw):
        raise ApiError("Password must be 8+ characters and contain at least one letter and one digit", 422,
                       {"field": "password"})


def _serializer(salt="samriddhi-auth"):
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt=salt)


def issue_token(user) -> str:
    return _serializer().dumps({"uid": user["id"], "v": user["token_version"]})


def sign_file_token(evidence_id: int, user_id: int) -> str:
    return _serializer("samriddhi-file").dumps({"e": evidence_id, "u": user_id})


def read_file_token(token: str, max_age=3600):
    try:
        return _serializer("samriddhi-file").loads(token, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None


# --- simple in-memory brute-force protection -------------------------------
_fail_lock = threading.Lock()
_failures: dict[str, list[float]] = {}


def check_login_rate(key: str):
    now = time.time()
    with _fail_lock:
        hits = [t for t in _failures.get(key, []) if now - t < 300]
        _failures[key] = hits
        if len(hits) >= 8:
            raise ApiError("Too many failed login attempts. Try again in a few minutes.", 429)


def record_login_failure(key: str):
    with _fail_lock:
        _failures.setdefault(key, []).append(time.time())


def clear_login_failures(key: str):
    with _fail_lock:
        _failures.pop(key, None)


def load_user_from_request():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    token = header[7:].strip()
    try:
        data = _serializer().loads(token, max_age=Config.TOKEN_MAX_AGE)
    except SignatureExpired:
        raise ApiError("Session expired, please log in again", 401)
    except BadSignature:
        raise ApiError("Invalid authentication token", 401)
    user = get_db().execute("SELECT * FROM users WHERE id=? AND active=1", (data["uid"],)).fetchone()
    if not user or user["token_version"] != data.get("v"):
        raise ApiError("Session is no longer valid", 401)
    return dict(user)


def login_required(*roles):
    """Decorator: require a valid token; optionally restrict to roles."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            user = load_user_from_request()
            if not user:
                raise ApiError("Authentication required", 401)
            if roles and user["role"] not in roles:
                raise ApiError("You do not have permission for this action", 403)
            g.user = user
            return fn(*a, **kw)
        return wrapper
    return deco


def public_user(u):
    if not u:
        return None
    return {k: u.get(k) for k in ("id", "name", "email", "role", "community_id", "pmc_id", "vendor_id",
                                  "org_name", "flat_no", "phone", "created_at", "last_login_at")}


# --- data scopes (federated governance) ------------------------------------
INSURABLE = tuple(k for k, v in CATEGORIES.items() if v[3])


def community_ids_for(user) -> list[int] | None:
    """Communities a user may see. None means all communities (auditor)."""
    db = get_db()
    r = user["role"]
    if r in ("resident", "rwa_admin"):
        return [user["community_id"]]
    if r == "pmc":
        return [x["id"] for x in db.execute("SELECT id FROM communities WHERE pmc_id=?", (user["pmc_id"],))]
    if r == "vendor":
        return [x["community_id"] for x in db.execute(
            "SELECT community_id FROM vendor_communities WHERE vendor_id=?", (user["vendor_id"],))]
    if r in ("auditor", "insurer"):
        return None
    return []


def incident_scope(user, alias="i"):
    """SQL predicate + params restricting incidents to what the user may read."""
    r = user["role"]
    a = alias
    if r == "resident":
        return f"{a}.reporter_id = ?", [user["id"]]
    if r == "rwa_admin":
        return f"{a}.community_id = ?", [user["community_id"]]
    if r == "pmc":
        return f"{a}.community_id IN (SELECT id FROM communities WHERE pmc_id = ?)", [user["pmc_id"]]
    if r == "vendor":
        return f"{a}.id IN (SELECT incident_id FROM vendor_assignments WHERE vendor_id = ?)", [user["vendor_id"]]
    if r == "auditor":
        return "1=1", []
    if r == "insurer":
        ph = ",".join("?" * len(INSURABLE))
        return (f"(({a}.status IN ('{RESOLVED}','{CLOSED}') AND {a}.category IN ({ph})) "
                f"OR {a}.id IN (SELECT incident_id FROM insurance_claims))"), list(INSURABLE)
    return "0=1", []


def analytics_scope(user, alias="i"):
    """Aggregate statistics scope. Residents see community-level aggregates (no record details)."""
    if user["role"] == "resident":
        return f"{alias}.community_id = ?", [user["community_id"]]
    return incident_scope(user, alias)


def can_read_incident(user, incident_id) -> bool:
    pred, params = incident_scope(user)
    return get_db().execute(f"SELECT 1 FROM incidents i WHERE i.id=? AND {pred}",
                            [incident_id, *params]).fetchone() is not None


def require_community_access(user, community_id, manage=False):
    ids = community_ids_for(user)
    if manage:
        if user["role"] != "rwa_admin" or user["community_id"] != community_id:
            raise ApiError("Only this community's RWA admin can manage it", 403)
        return
    if ids is not None and community_id not in ids:
        raise ApiError("You are not authorised for this community", 403)
