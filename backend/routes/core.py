"""Auth, communities, notifications."""
from flask import Blueprint, g, request

from .. import audit
from ..auth import (EMAIL_RE, check_login_rate, clear_login_failures, community_ids_for, hash_password,
                    issue_token, login_required, public_user, record_login_failure, require_community_access,
                    validate_password, verify_password)
from ..config import Config
from ..constants import CLOSED, REJECTED
from ..db import WRITE_LOCK, get_db, row, rows
from ..utils import ApiError, clean_str, iso, ok, utcnow

bp = Blueprint("core", __name__)

DEMO_ACCOUNTS = [
    ("resident", "ananya.resident@samriddhi.demo", "Ananya Rao – Resident, Green Meadows (A-302)"),
    ("resident", "rahul.resident@samriddhi.demo", "Rahul Menon – Resident, Lakeview Heights (T2-1104)"),
    ("rwa_admin", "admin.greenmeadows@samriddhi.demo", "Suresh Iyer – RWA Admin, Green Meadows"),
    ("rwa_admin", "admin.lakeview@samriddhi.demo", "Kavita Shah – RWA Admin, Lakeview Heights"),
    ("pmc", "pmc@samriddhi.demo", "Arjun Malhotra – Portfolio Manager, Samriddhi Estate Services"),
    ("vendor", "aquafix@samriddhi.demo", "AquaFix Plumbing Services – Vendor"),
    ("vendor", "liftcare@samriddhi.demo", "LiftCare Elevators – Vendor"),
    ("vendor", "voltsafe@samriddhi.demo", "VoltSafe Electricals – Vendor"),
    ("auditor", "auditor@samriddhi.demo", "Meera Krishnan – Independent Auditor"),
    ("insurer", "insurer@samriddhi.demo", "Shield General Insurance – Claims Desk"),
]
DEMO_PASSWORD = "Demo@123"


def _me(db, user):
    u = public_user(user)
    if user.get("community_id"):
        u["community"] = row(db.execute("SELECT id, code, name, city FROM communities WHERE id=?",
                                        (user["community_id"],)).fetchone())
    if user.get("pmc_id"):
        u["pmc"] = row(db.execute("SELECT id, name FROM pmc_orgs WHERE id=?", (user["pmc_id"],)).fetchone())
    if user.get("vendor_id"):
        u["vendor"] = row(db.execute("SELECT id, code, name, categories FROM vendors WHERE id=?",
                                     (user["vendor_id"],)).fetchone())
    u["unread_notifications"] = db.execute("SELECT COUNT(*) n FROM notifications WHERE user_id=? AND is_read=0",
                                           (user["id"],)).fetchone()["n"]
    return u


@bp.post("/auth/login")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    pw = data.get("password") or ""
    if not email or not pw:
        raise ApiError("Email and password are required", 422)
    key = f"{request.remote_addr}:{email}"
    check_login_rate(key)
    db = get_db()
    u = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not u or not u["active"] or not verify_password(u["password_hash"], pw):
        record_login_failure(key)
        raise ApiError("Invalid email or password", 401)
    clear_login_failures(key)
    with WRITE_LOCK:
        db.execute("UPDATE users SET last_login_at=? WHERE id=?", (iso(utcnow()), u["id"]))
        db.commit()
    u = dict(u)
    return ok({"token": issue_token(u), "user": _me(db, u)})


@bp.post("/auth/register")
def register():
    data = request.get_json(silent=True) or {}
    name = clean_str(data.get("name"), "Name", min_len=2, max_len=80)
    email = clean_str(data.get("email"), "Email", max_len=120).lower()
    if not EMAIL_RE.match(email):
        raise ApiError("Enter a valid email address", 422, {"field": "email"})
    pw = data.get("password") or ""
    validate_password(pw)
    flat = clean_str(data.get("flat_no"), "Flat / unit number", max_len=20)
    phone = clean_str(data.get("phone"), "Phone", required=False, max_len=20)
    try:
        cid = int(data.get("community_id"))
    except (TypeError, ValueError):
        raise ApiError("Select your community", 422, {"field": "community_id"})
    db = get_db()
    if not db.execute("SELECT 1 FROM communities WHERE id=?", (cid,)).fetchone():
        raise ApiError("Unknown community", 422, {"field": "community_id"})
    with WRITE_LOCK:
        if db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise ApiError("An account with this email already exists", 409, {"field": "email"})
        now = iso(utcnow())
        cur = db.execute("""INSERT INTO users (name, email, password_hash, role, community_id, flat_no, phone, created_at)
                            VALUES (?,?,?,?,?,?,?,?)""", (name, email, hash_password(pw), "resident", cid, flat, phone, now))
        u = dict(db.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone())
        audit.append(db, action="USER_REGISTERED", entity_type="user", entity_id=u["id"], community_id=cid, actor=u,
                     now=now, payload={"role": "resident", "flat_no": flat})
        db.commit()
    return ok({"token": issue_token(u), "user": _me(db, u)}, 201)


@bp.get("/auth/me")
@login_required()
def me():
    return ok(_me(get_db(), g.user))


@bp.post("/auth/change-password")
@login_required()
def change_password():
    data = request.get_json(silent=True) or {}
    db = get_db()
    if not verify_password(g.user["password_hash"], data.get("current_password") or ""):
        raise ApiError("Current password is incorrect", 422, {"field": "current_password"})
    validate_password(data.get("new_password") or "")
    with WRITE_LOCK:
        db.execute("UPDATE users SET password_hash=?, token_version=token_version+1 WHERE id=?",
                   (hash_password(data["new_password"]), g.user["id"]))
        db.commit()
    u = dict(db.execute("SELECT * FROM users WHERE id=?", (g.user["id"],)).fetchone())
    return ok({"token": issue_token(u)})


@bp.post("/auth/logout-all")
@login_required()
def logout_all():
    db = get_db()
    with WRITE_LOCK:
        db.execute("UPDATE users SET token_version=token_version+1 WHERE id=?", (g.user["id"],))
        db.commit()
    return ok()


@bp.get("/auth/demo-accounts")
def demo_accounts():
    if not Config.DEMO_MODE:
        return ok([])
    return ok([{"role": r, "email": e, "label": l, "password": DEMO_PASSWORD} for r, e, l in DEMO_ACCOUNTS])


@bp.get("/communities/public")
def communities_public():
    return ok(rows(get_db().execute("SELECT id, name, city, code FROM communities ORDER BY name")))


@bp.get("/communities")
@login_required()
def communities():
    db = get_db()
    ids = community_ids_for(g.user)
    q = """SELECT c.*, p.name pmc_name,
             (SELECT COUNT(*) FROM incidents i WHERE i.community_id=c.id) incidents,
             (SELECT COUNT(*) FROM incidents i WHERE i.community_id=c.id AND i.status NOT IN (?,?)) open_incidents,
             (SELECT COUNT(*) FROM users u WHERE u.community_id=c.id AND u.role='resident') residents,
             (SELECT COUNT(*) FROM vendor_communities vc WHERE vc.community_id=c.id) vendors
           FROM communities c LEFT JOIN pmc_orgs p ON p.id=c.pmc_id"""
    params = [CLOSED, REJECTED]
    if ids is not None:
        q += f" WHERE c.id IN ({','.join('?' * len(ids)) or 'NULL'})"
        params += ids
    data = rows(db.execute(q + " ORDER BY c.name", params))
    if g.user["role"] == "resident":
        for d in data:
            d.pop("residents", None)
    return ok(data)


@bp.get("/communities/<int:cid>")
@login_required()
def community_get(cid):
    require_community_access(g.user, cid)
    db = get_db()
    c = row(db.execute("SELECT c.*, p.name pmc_name FROM communities c LEFT JOIN pmc_orgs p ON p.id=c.pmc_id WHERE c.id=?",
                       (cid,)).fetchone())
    if not c:
        raise ApiError("Community not found", 404)
    c["admins"] = rows(db.execute("SELECT id, name, email, phone FROM users WHERE role='rwa_admin' AND community_id=?",
                                  (cid,)))
    c["sla_policies"] = rows(db.execute("SELECT severity, hours, updated_at FROM sla_policies WHERE community_id=?",
                                        (cid,)))
    if g.user["role"] in ("rwa_admin", "pmc", "auditor"):
        c["residents"] = rows(db.execute("""SELECT id, name, email, flat_no, phone, created_at FROM users
                                            WHERE role='resident' AND community_id=? ORDER BY flat_no""", (cid,)))
    return ok(c)


@bp.put("/communities/<int:cid>")
@login_required("rwa_admin")
def community_update(cid):
    require_community_access(g.user, cid, manage=True)
    data = request.get_json(silent=True) or {}
    db = get_db()
    fields = {}
    if "name" in data:
        fields["name"] = clean_str(data["name"], "Name", min_len=3, max_len=120)
    for k, label in (("address", "Address"), ("blocks", "Blocks"), ("contact_email", "Contact email")):
        if k in data:
            fields[k] = clean_str(data[k], label, required=False, max_len=300)
    if "units" in data:
        try:
            fields["units"] = max(0, int(data["units"]))
        except (TypeError, ValueError):
            raise ApiError("Units must be a number", 422)
    if not fields:
        raise ApiError("Nothing to update", 422)
    with WRITE_LOCK:
        db.execute(f"UPDATE communities SET {', '.join(k + '=?' for k in fields)} WHERE id=?", (*fields.values(), cid))
        audit.append(db, action="COMMUNITY_UPDATED", entity_type="community", entity_id=cid, community_id=cid,
                     actor=g.user, payload=fields)
        db.commit()
    return community_get(cid)


@bp.get("/notifications")
@login_required()
def notifications():
    db = get_db()
    data = rows(db.execute("""SELECT n.*, i.ref FROM notifications n LEFT JOIN incidents i ON i.id=n.incident_id
                              WHERE n.user_id=? ORDER BY n.id DESC LIMIT 100""", (g.user["id"],)))
    unread = db.execute("SELECT COUNT(*) n FROM notifications WHERE user_id=? AND is_read=0",
                        (g.user["id"],)).fetchone()["n"]
    return ok(data, unread=unread)


@bp.post("/notifications/read")
@login_required()
def notifications_read():
    data = request.get_json(silent=True) or {}
    db = get_db()
    with WRITE_LOCK:
        if data.get("ids"):
            ids = [int(x) for x in data["ids"]][:200]
            db.execute(f"UPDATE notifications SET is_read=1 WHERE user_id=? AND id IN ({','.join('?' * len(ids))})",
                       (g.user["id"], *ids))
        else:
            db.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (g.user["id"],))
        db.commit()
    return ok()
