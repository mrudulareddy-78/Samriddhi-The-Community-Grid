"""Incident, evidence and AI endpoints."""
import json

from flask import Blueprint, g, request, send_file

from .. import evidence as ev_mod
from ..ai import classifier
from ..auth import (can_read_incident, incident_scope, login_required, read_file_token, sign_file_token)
from ..blockchain import chain
from ..config import Config
from ..constants import CATEGORIES, REVIEW_STATES, SLA_ACTIVE_STATES, STATUS_LABELS, category_label
from ..db import WRITE_LOCK, get_db, rows
from ..sla import sla_state
from ..utils import ApiError, iso, ok, utcnow
from ..workflow import available_actions, create_incident, duplicate_lookup_factory, perform_action

bp = Blueprint("incidents", __name__)


def _evidence_out(e, user):
    e = dict(e)
    tok = sign_file_token(e["id"], user["id"])
    e["url"] = f"/api/evidence/{e['id']}/file?t={tok}"
    e["is_image"] = e["mime"].startswith("image/")
    e["ipfs_url"] = f"{Config.IPFS_GATEWAY}/{e['ipfs_cid']}" if e.get("ipfs_cid") else None
    e.pop("stored_name", None)
    return e


def incident_summary(r, now):
    d = dict(r)
    d["status_label"] = STATUS_LABELS.get(d["status"], d["status"])
    d["category_label"] = category_label(d["category"])
    d["sla"] = sla_state(d, now, Config.SLA_WARNING_FRACTION)
    d.pop("ai_result", None)
    return d


@bp.get("/incidents")
@login_required()
def list_incidents():
    user, db, a = g.user, get_db(), request.args
    pred, params = incident_scope(user)
    where = [pred]
    if a.get("q"):
        where.append("(i.ref LIKE ? OR i.title LIKE ? OR i.description LIKE ? OR i.location LIKE ?)")
        params += [f"%{a['q'].strip()}%"] * 4
    if a.get("status"):
        sts = [s for s in a["status"].split(",") if s in STATUS_LABELS]
        if sts:
            where.append(f"i.status IN ({','.join('?' * len(sts))})"); params += sts
    for k in ("category", "severity"):
        if a.get(k):
            where.append(f"i.{k} = ?"); params.append(a[k])
    for k, col in (("community_id", "community_id"), ("vendor_id", "assigned_vendor_id")):
        if a.get(k, "").isdigit():
            where.append(f"i.{col} = ?"); params.append(int(a[k]))
    if a.get("date_from"):
        where.append("i.created_at >= ?"); params.append(a["date_from"][:10] + "T00:00:00Z")
    if a.get("date_to"):
        where.append("i.created_at <= ?"); params.append(a["date_to"][:10] + "T23:59:59Z")
    if a.get("flagged") == "1":
        where.append("i.ai_flagged = 1")
    if a.get("queue") == "verification":
        where.append(f"i.status IN ({','.join('?' * len(REVIEW_STATES))})"); params += list(REVIEW_STATES)
    if a.get("escalated") == "1":
        where.append("i.escalation_level > 0")
    now = iso(utcnow())
    if a.get("sla") == "overdue":
        where.append(f"i.status IN ({','.join('?' * len(SLA_ACTIVE_STATES))}) AND i.sla_deadline < ?")
        params += [*SLA_ACTIVE_STATES, now]
    sort = {"newest": "i.created_at DESC", "oldest": "i.created_at ASC", "deadline": "i.sla_deadline IS NULL, i.sla_deadline ASC",
            "severity": "CASE i.severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, i.created_at DESC",
            "updated": "i.updated_at DESC"}.get(a.get("sort", "newest"), "i.created_at DESC")
    page = max(1, int(a.get("page", 1) or 1))
    size = min(100, max(1, int(a.get("page_size", 20) or 20)))
    w = " AND ".join(where)
    total = db.execute(f"SELECT COUNT(*) n FROM incidents i WHERE {w}", params).fetchone()["n"]
    rs = db.execute(f"""SELECT i.*, c.name community_name, c.code community_code, v.name vendor_name,
                           u.name reporter_name, (SELECT COUNT(*) FROM evidence e WHERE e.incident_id=i.id) evidence_count,
                           (SELECT e.id FROM evidence e WHERE e.incident_id=i.id AND e.mime LIKE 'image/%' ORDER BY e.id LIMIT 1) thumb_id
                        FROM incidents i JOIN communities c ON c.id=i.community_id
                        LEFT JOIN vendors v ON v.id=i.assigned_vendor_id JOIN users u ON u.id=i.reporter_id
                        WHERE {w} ORDER BY {sort} LIMIT ? OFFSET ?""", [*params, size, (page - 1) * size]).fetchall()
    items = []
    for r in rs:
        d = incident_summary(r, now)
        d["thumb_url"] = (f"/api/evidence/{d['thumb_id']}/file?t={sign_file_token(d['thumb_id'], user['id'])}"
                          if d.get("thumb_id") else None)
        if user["role"] in ("insurer", "vendor"):
            d.pop("reporter_name", None)
        items.append(d)
    return ok(items, total=total, page=page, page_size=size)


@bp.post("/incidents")
@login_required("resident")
def report_incident():
    prepared = ev_mod.read_files(request.files.getlist("files"))
    db = get_db()
    with WRITE_LOCK:
        try:
            inc = create_incident(db, g.user, request.form, prepared)
            db.commit()
        except Exception:
            db.rollback()
            raise
    return ok(incident_detail(db, g.user, inc["id"]), 201)


def incident_detail(db, user, incident_id):
    now = iso(utcnow())
    r = db.execute("""SELECT i.*, c.name community_name, c.code community_code, v.name vendor_name, v.code vendor_code,
                         v.phone vendor_phone, u.name reporter_name, u.flat_no reporter_flat, u.phone reporter_phone,
                         vb.name verified_by_name
                      FROM incidents i JOIN communities c ON c.id=i.community_id
                      LEFT JOIN vendors v ON v.id=i.assigned_vendor_id JOIN users u ON u.id=i.reporter_id
                      LEFT JOIN users vb ON vb.id=i.verified_by WHERE i.id=?""", (incident_id,)).fetchone()
    d = incident_summary(r, now)
    d["ai_result"] = json.loads(r["ai_result"]) if r["ai_result"] else None
    if user["role"] in ("insurer", "auditor"):
        d.pop("reporter_phone", None)
    if user["role"] == "insurer":
        d["reporter_name"] = "(withheld)"
    hist = rows(db.execute("""SELECT h.*, a.hash audit_hash, a.seq audit_seq FROM incident_history h
                              LEFT JOIN audit_log a ON a.id=h.audit_id WHERE h.incident_id=? ORDER BY h.id""",
                           (incident_id,)))
    chain_by_audit = {c["audit_id"]: c for c in rows(db.execute(
        "SELECT * FROM chain_records WHERE incident_id=? ORDER BY id", (incident_id,)))}
    for h in hist:
        h["evidence_ids"] = json.loads(h["evidence_ids"] or "[]")
        h["from_label"] = STATUS_LABELS.get(h["from_status"], h["from_status"])
        h["to_label"] = STATUS_LABELS.get(h["to_status"], h["to_status"])
        c = chain_by_audit.get(h["audit_id"])
        h["chain"] = {k: c[k] for k in ("network", "status", "tx_hash", "contract_name", "contract_address",
                                         "function_name", "block_number")} if c else None
    d["history"] = hist
    d["evidence"] = [_evidence_out(e, user) | {"uploader_name": e["uploader_name"], "uploader_role": e["uploader_role"]}
                     for e in db.execute("""SELECT e.*, u.name uploader_name, u.role uploader_role FROM evidence e
                                            JOIN users u ON u.id=e.uploader_id WHERE e.incident_id=? ORDER BY e.id""",
                                         (incident_id,))]
    d["assignments"] = rows(db.execute("""SELECT a.*, v.name vendor_name, v.code vendor_code, u.name assigned_by_name
                                          FROM vendor_assignments a JOIN vendors v ON v.id=a.vendor_id
                                          JOIN users u ON u.id=a.assigned_by WHERE a.incident_id=? ORDER BY a.id""",
                                       (incident_id,)))
    d["escalations"] = rows(db.execute("SELECT * FROM escalations WHERE incident_id=? ORDER BY id", (incident_id,)))
    d["breaches"] = rows(db.execute("SELECT * FROM sla_breaches WHERE incident_id=? ORDER BY id", (incident_id,)))
    d["claims"] = rows(db.execute("SELECT * FROM insurance_claims WHERE incident_id=?", (incident_id,))) \
        if user["role"] in ("rwa_admin", "pmc", "auditor", "insurer") else []
    d["actions"] = available_actions(db, user, dict(r))
    if any(x["action"] == "assign" for x in d["actions"]):
        d["eligible_vendors"] = [dict(v) | {"serves_category": d["category"] in v["categories"].split(",")}
                                 for v in db.execute("""SELECT v.id, v.name, v.code, v.categories FROM vendors v
                                     JOIN vendor_communities vc ON vc.vendor_id=v.id WHERE vc.community_id=? AND v.active=1
                                     ORDER BY v.name""", (d["community_id"],))]
    return d


@bp.get("/incidents/<int:incident_id>")
@login_required()
def get_incident_route(incident_id):
    db = get_db()
    if not db.execute("SELECT 1 FROM incidents WHERE id=?", (incident_id,)).fetchone():
        raise ApiError("Incident not found", 404)
    if not can_read_incident(g.user, incident_id):
        raise ApiError("You are not authorised to view this incident", 403)
    return ok(incident_detail(db, g.user, incident_id))


@bp.post("/incidents/<int:incident_id>/actions/<action>")
@login_required()
def incident_action(incident_id, action):
    db = get_db()
    if not db.execute("SELECT 1 FROM incidents WHERE id=?", (incident_id,)).fetchone():
        raise ApiError("Incident not found", 404)
    if not can_read_incident(g.user, incident_id):
        raise ApiError("You are not authorised to act on this incident", 403)
    form = request.form if request.form else (request.get_json(silent=True) or {})
    prepared = ev_mod.read_files(request.files.getlist("files"))
    with WRITE_LOCK:
        try:
            perform_action(db, g.user, incident_id, action, form, prepared)
            db.commit()
        except Exception:
            db.rollback()
            raise
    return ok(incident_detail(db, g.user, incident_id))


@bp.get("/evidence/<int:evidence_id>/file")
def evidence_file(evidence_id):
    data = read_file_token(request.args.get("t", ""))
    if not data or data.get("e") != evidence_id:
        raise ApiError("Invalid or expired file link", 403)
    db = get_db()
    e = db.execute("SELECT * FROM evidence WHERE id=?", (evidence_id,)).fetchone()
    u = db.execute("SELECT * FROM users WHERE id=? AND active=1", (data["u"],)).fetchone()
    if not e or not u or not can_read_incident(dict(u), e["incident_id"]):
        raise ApiError("Not authorised", 403)
    p = ev_mod.file_path(e)
    if not p.exists():
        raise ApiError("File missing from storage", 410)
    resp = send_file(p, mimetype=e["mime"], download_name=e["original_name"],
                     as_attachment=not e["mime"].startswith("image/"), max_age=300)
    resp.headers["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'"
    return resp


@bp.get("/evidence/<int:evidence_id>/verify")
@login_required()
def evidence_verify(evidence_id):
    db = get_db()
    e = db.execute("SELECT * FROM evidence WHERE id=?", (evidence_id,)).fetchone()
    if not e or not can_read_incident(g.user, e["incident_id"]):
        raise ApiError("Evidence not found", 404)
    res = ev_mod.verify_file(e)
    res.update({"evidence_id": evidence_id, "local_cid": e["local_cid"], "ipfs_cid": e["ipfs_cid"],
                "ipfs_status": e["ipfs_status"],
                "referenced_in_audit": [r["seq"] for r in db.execute(
                    "SELECT seq FROM audit_log WHERE incident_id=? AND payload LIKE ?",
                    (e["incident_id"], f'%{e["sha256"]}%'))]})
    return ok(res)


@bp.post("/ai/analyze")
@login_required("resident", "rwa_admin")
def ai_preview():
    """Run the AI on a draft submission (nothing is stored) so residents see the result before submitting."""
    prepared = ev_mod.read_files(request.files.getlist("files"))
    db = get_db()
    images = []
    for p in prepared:
        if p["image"] is not None:
            from ..utils import sha256_hex
            images.append((p["name"], p["image"], ev_mod.dhash(p["image"]), sha256_hex(p["data"])))
    res = classifier.analyze(title=request.form.get("title", ""), description=request.form.get("description", ""),
                             selected_category=request.form.get("category", "other"), images=images,
                             duplicate_lookup=duplicate_lookup_factory(db))
    return ok(res)


@bp.get("/ai/status")
@login_required()
def ai_status_route():
    return ok(classifier.ai_status())


@bp.post("/ai/warmup")
@login_required("rwa_admin", "auditor")
def ai_warmup():
    classifier.clip_engine.error = None  # allow retry
    loaded = classifier.clip_engine.available()
    return ok(classifier.ai_status() | {"loaded_now": loaded})


@bp.get("/meta")
def meta():
    from ..constants import ROLES, SEVERITIES, DEFAULT_SLA_HOURS
    return ok({"categories": [{"key": k, "label": v[0], "default_severity": v[1], "insurable": v[3]}
                              for k, v in CATEGORIES.items()],
               "statuses": [{"key": k, "label": v} for k, v in STATUS_LABELS.items()],
               "severities": SEVERITIES, "default_sla_hours": DEFAULT_SLA_HOURS,
               "roles": [{"key": k, "label": v[0], "description": v[1]} for k, v in ROLES.items()],
               "max_upload_mb": Config.MAX_UPLOAD_MB, "chain_mode": chain.status()["mode"]})
