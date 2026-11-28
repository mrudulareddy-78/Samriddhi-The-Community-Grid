"""Vendors, SLA, analytics, compliance, insurance, audit/blockchain and report exports."""
import csv
import io
import json

from flask import Blueprint, Response, g, request

from .. import analytics, audit, records
from ..auth import community_ids_for, incident_scope, INSURABLE, login_required, require_community_access
from ..blockchain import chain
from ..constants import CATEGORIES, CLOSED, DEFAULT_SLA_HOURS, RESOLVED, SEVERITIES, SLA_ACTIVE_STATES, STATUS_LABELS, category_label
from ..db import WRITE_LOCK, get_db, row, rows
from ..sla import check_sla, update_policies
from ..utils import ApiError, iso, ok, utcnow

bp = Blueprint("governance", __name__)


def _tx(fn, *a, **kw):
    db = get_db()
    with WRITE_LOCK:
        try:
            out = fn(db, *a, **kw)
            db.commit()
            return out
        except Exception:
            db.rollback()
            raise


def _comm_clause(user, col):
    ids = community_ids_for(user)
    if ids is None:
        return "1=1", []
    if not ids:
        return "0=1", []
    return f"{col} IN ({','.join('?' * len(ids))})", ids


# ------------------------------------------------------------------ vendors
@bp.get("/vendors")
@login_required("rwa_admin", "pmc", "auditor", "vendor")
def vendors():
    return ok(analytics.vendor_performance(get_db(), g.user, request.args))


@bp.get("/vendors/<int:vid>")
@login_required("rwa_admin", "pmc", "auditor", "vendor")
def vendor_get(vid):
    perf = analytics.vendor_performance(get_db(), g.user, vendor_id=vid)
    if not perf:
        raise ApiError("Vendor not found or not visible to you", 404)
    db = get_db()
    pred, params = incident_scope(g.user)
    perf[0]["assignments"] = rows(db.execute(f"""
        SELECT a.*, i.ref, i.title, i.status inc_status, i.severity, i.sla_deadline, c.code community_code
        FROM vendor_assignments a JOIN incidents i ON i.id=a.incident_id JOIN communities c ON c.id=i.community_id
        WHERE a.vendor_id=? AND {pred} ORDER BY a.id DESC LIMIT 100""", [vid, *params]))
    perf[0]["breaches"] = rows(db.execute(f"""
        SELECT b.*, i.ref, i.title FROM sla_breaches b JOIN incidents i ON i.id=b.incident_id
        WHERE b.vendor_id=? AND {pred} ORDER BY b.id DESC""", [vid, *params]))
    return ok(perf[0])


@bp.post("/vendors")
@login_required("rwa_admin")
def vendor_create():
    v = _tx(records.create_vendor, g.user, request.get_json(silent=True) or {})
    return ok(v, 201)


@bp.put("/vendors/<int:vid>")
@login_required("rwa_admin")
def vendor_update(vid):
    return ok(_tx(records.update_vendor, g.user, vid, request.get_json(silent=True) or {}))


@bp.get("/vendor/me")
@login_required("vendor")
def vendor_me():
    return vendor_get(g.user["vendor_id"])


# ---------------------------------------------------------------------- SLA
@bp.get("/sla/policies")
@login_required()
def sla_policies():
    cid = int(request.args.get("community_id") or g.user.get("community_id") or 0)
    if not cid:
        raise ApiError("community_id is required", 422)
    require_community_access(g.user, cid)
    db = get_db()
    stored = {r["severity"]: dict(r) for r in db.execute(
        """SELECT p.*, u.name updated_by_name FROM sla_policies p LEFT JOIN users u ON u.id=p.updated_by
           WHERE p.community_id=?""", (cid,))}
    return ok([{"severity": s, "hours": stored.get(s, {}).get("hours", DEFAULT_SLA_HOURS[s]),
                "default_hours": DEFAULT_SLA_HOURS[s], "updated_at": stored.get(s, {}).get("updated_at"),
                "updated_by_name": stored.get(s, {}).get("updated_by_name")} for s in SEVERITIES])


@bp.put("/sla/policies")
@login_required("rwa_admin")
def sla_policies_update():
    data = request.get_json(silent=True) or {}
    changed = _tx(update_policies, g.user, g.user["community_id"], data.get("policies") or {})
    return ok({"changed": changed})


@bp.post("/sla/check")
@login_required("rwa_admin", "pmc", "auditor")
def sla_check():
    return ok(_tx(check_sla))


@bp.get("/sla/overview")
@login_required("rwa_admin", "pmc", "auditor", "vendor")
def sla_overview():
    db = get_db()
    pred, params = incident_scope(g.user)
    now = iso(utcnow())
    ph = ",".join("?" * len(SLA_ACTIVE_STATES))
    active = rows(db.execute(f"""SELECT i.id, i.ref, i.title, i.status, i.severity, i.sla_deadline, i.sla_hours,
                    i.escalation_level, i.sla_breached, c.code community_code, v.name vendor_name
                 FROM incidents i JOIN communities c ON c.id=i.community_id LEFT JOIN vendors v ON v.id=i.assigned_vendor_id
                 WHERE {pred} AND i.status IN ({ph}) AND i.sla_deadline IS NOT NULL
                 ORDER BY i.sla_deadline""", [*params, *SLA_ACTIVE_STATES]))
    from ..sla import sla_state
    for a in active:
        a["sla"] = sla_state(a, now)
        a["status_label"] = STATUS_LABELS[a["status"]]
    breaches = rows(db.execute(f"""SELECT b.*, i.ref, i.title, i.status, c.code community_code, v.name vendor_name
                 FROM sla_breaches b JOIN incidents i ON i.id=b.incident_id JOIN communities c ON c.id=i.community_id
                 LEFT JOIN vendors v ON v.id=b.vendor_id WHERE {pred} ORDER BY b.detected_at DESC LIMIT 200""", params))
    escal = rows(db.execute(f"""SELECT e.*, i.ref, i.title, i.status, c.code community_code, u.name actor_name
                 FROM escalations e JOIN incidents i ON i.id=e.incident_id JOIN communities c ON c.id=i.community_id
                 LEFT JOIN users u ON u.id=e.actor_id WHERE {pred} ORDER BY e.created_at DESC LIMIT 200""", params))
    return ok({"generated_at": now, "active": active, "breaches": breaches, "escalations": escal,
               "summary": {"active": len(active), "overdue": sum(1 for a in active if a["sla"]["state"] == "overdue"),
                           "at_risk": sum(1 for a in active if a["sla"]["state"] == "at_risk"),
                           "on_track": sum(1 for a in active if a["sla"]["state"] == "on_track"),
                           "breaches_total": len(breaches), "escalations_total": len(escal)}})


# ---------------------------------------------------------------- analytics
@bp.get("/analytics/dashboard")
@login_required()
def analytics_dashboard():
    return ok(analytics.dashboard(get_db(), g.user, request.args))


@bp.get("/analytics/recurring")
@login_required("rwa_admin", "pmc", "auditor")
def analytics_recurring():
    return ok(analytics.recurring_issues(get_db(), g.user, int(request.args.get("days", 180))))


# --------------------------------------------------------------- compliance
@bp.get("/compliance")
@login_required("rwa_admin", "pmc", "auditor", "insurer")
def compliance_list():
    db = get_db()
    clause, params = _comm_clause(g.user, "r.community_id")
    if request.args.get("record_type"):
        clause += " AND r.record_type=?"; params.append(request.args["record_type"])
    if request.args.get("status"):
        clause += " AND r.status=?"; params.append(request.args["status"])
    data = rows(db.execute(f"""SELECT r.*, c.name community_name, c.code community_code, i.ref incident_ref,
                    i.status incident_status, i.sla_deadline, i.resolved_at, cu.name created_by_name, ru.name reviewed_by_name,
                    (SELECT COUNT(*) FROM evidence e WHERE e.incident_id=r.incident_id) evidence_count
                 FROM compliance_records r JOIN communities c ON c.id=r.community_id
                 LEFT JOIN incidents i ON i.id=r.incident_id LEFT JOIN users cu ON cu.id=r.created_by
                 LEFT JOIN users ru ON ru.id=r.reviewed_by WHERE {clause} ORDER BY r.created_at DESC""", params))
    for d in data:
        d["record_type_label"] = records.RECORD_TYPES.get(d["record_type"], d["record_type"])
    # safety incident counts per type for the summary panel
    ipred, iparams = incident_scope(g.user)
    cats = {"fire_safety": "fire_safety", "electrical_safety": "electrical", "lift_maintenance": "lift"}
    summary = []
    for rtype, cat in cats.items():
        r = db.execute(f"""SELECT COUNT(*) total, SUM(CASE WHEN i.status IN ('{CLOSED}','{RESOLVED}') THEN 1 ELSE 0 END) resolved,
                              SUM(CASE WHEN i.resolved_at IS NOT NULL AND i.resolved_at <= i.sla_deadline THEN 1 ELSE 0 END) within_sla
                           FROM incidents i WHERE {ipred} AND i.category=?""", [*iparams, cat]).fetchone()
        summary.append({"record_type": rtype, "label": records.RECORD_TYPES[rtype], "incidents": r["total"] or 0,
                        "resolved": r["resolved"] or 0, "within_sla": r["within_sla"] or 0,
                        "records": sum(1 for d in data if d["record_type"] == rtype),
                        "reviewed": sum(1 for d in data if d["record_type"] == rtype and d["status"] == "reviewed")})
    return ok(data, summary=summary, disclaimer="Samriddhi organises and tracks compliance evidence. It does not "
                                                "certify legal or regulatory compliance.")


@bp.post("/compliance")
@login_required("rwa_admin")
def compliance_create():
    return ok(_tx(records.create_compliance, g.user, request.get_json(silent=True) or {}), 201)


@bp.post("/compliance/<int:rid>/status")
@login_required("rwa_admin", "pmc", "auditor")
def compliance_status(rid):
    db = get_db()
    r = db.execute("SELECT community_id FROM compliance_records WHERE id=?", (rid,)).fetchone()
    if not r:
        raise ApiError("Not found", 404)
    require_community_access(g.user, r["community_id"])
    return ok(_tx(records.update_compliance, g.user, rid, request.get_json(silent=True) or {}))


# ---------------------------------------------------------------- insurance
@bp.get("/insurance/eligible")
@login_required("rwa_admin", "insurer", "auditor", "pmc")
def insurance_eligible():
    db = get_db()
    pred, params = incident_scope(g.user)
    ph = ",".join("?" * len(INSURABLE))
    data = rows(db.execute(f"""SELECT i.id, i.ref, i.title, i.category, i.severity, i.status, i.created_at, i.resolved_at,
                    i.closed_at, i.sla_deadline, c.name community_name, c.code community_code, v.name vendor_name,
                    (SELECT COUNT(*) FROM evidence e WHERE e.incident_id=i.id) evidence_count,
                    (SELECT COUNT(*) FROM evidence e WHERE e.incident_id=i.id AND e.kind='resolution') resolution_evidence,
                    (SELECT claim_ref FROM insurance_claims ic WHERE ic.incident_id=i.id LIMIT 1) claim_ref
                 FROM incidents i JOIN communities c ON c.id=i.community_id LEFT JOIN vendors v ON v.id=i.assigned_vendor_id
                 WHERE {pred} AND i.status IN ('{RESOLVED}','{CLOSED}') AND i.category IN ({ph})
                 ORDER BY i.resolved_at DESC""", [*params, *INSURABLE]))
    for d in data:
        d["category_label"] = category_label(d["category"])
    return ok(data)


@bp.get("/insurance/claims")
@login_required("rwa_admin", "insurer", "auditor", "pmc")
def claims_list():
    db = get_db()
    u = g.user
    if u["role"] == "insurer":
        clause, params = "ic.insurer_name = ?", [u["org_name"] or ""]
    else:
        clause, params = _comm_clause(u, "ic.community_id")
    return ok(rows(db.execute(f"""SELECT ic.*, i.ref incident_ref, i.title incident_title, i.category, i.status incident_status,
                    c.name community_name, cu.name created_by_name, ru.name reviewed_by_name
                 FROM insurance_claims ic JOIN incidents i ON i.id=ic.incident_id JOIN communities c ON c.id=ic.community_id
                 LEFT JOIN users cu ON cu.id=ic.created_by LEFT JOIN users ru ON ru.id=ic.reviewed_by
                 WHERE {clause} ORDER BY ic.created_at DESC""", params)))


@bp.post("/insurance/claims")
@login_required("rwa_admin")
def claims_create():
    return ok(_tx(records.create_claim, g.user, request.get_json(silent=True) or {}), 201)


@bp.post("/insurance/claims/<int:cid>/status")
@login_required("insurer")
def claims_status(cid):
    return ok(_tx(records.update_claim, g.user, cid, request.get_json(silent=True) or {}))


# ------------------------------------------------------- audit & blockchain
def _audit_scope(user):
    if user["role"] == "auditor":
        return "1=1", []
    if user["role"] in ("rwa_admin", "pmc"):
        return _comm_clause(user, "a.community_id")
    raise ApiError("Not permitted", 403)


@bp.get("/audit/log")
@login_required("auditor", "rwa_admin", "pmc")
def audit_log():
    db = get_db()
    clause, params = _audit_scope(g.user)
    if request.args.get("incident_id", "").isdigit():
        clause += " AND a.incident_id=?"; params.append(int(request.args["incident_id"]))
    if request.args.get("action"):
        clause += " AND a.action=?"; params.append(request.args["action"])
    if request.args.get("q"):
        clause += " AND (a.payload LIKE ? OR a.action LIKE ? OR a.actor_label LIKE ?)"
        params += [f"%{request.args['q']}%"] * 3
    page = max(1, int(request.args.get("page", 1)))
    size = min(200, int(request.args.get("page_size", 50)))
    total = db.execute(f"SELECT COUNT(*) n FROM audit_log a WHERE {clause}", params).fetchone()["n"]
    data = rows(db.execute(f"""SELECT a.*, i.ref incident_ref, cr.network, cr.status chain_status, cr.tx_hash,
                                  cr.contract_name, cr.contract_address
                               FROM audit_log a LEFT JOIN incidents i ON i.id=a.incident_id
                               LEFT JOIN chain_records cr ON cr.audit_id=a.id
                               WHERE {clause} ORDER BY a.seq DESC LIMIT ? OFFSET ?""", [*params, size, (page - 1) * size]))
    for d in data:
        d["payload"] = json.loads(d["payload"])
    actions = [r["action"] for r in db.execute("SELECT DISTINCT action FROM audit_log ORDER BY action")]
    return ok(data, total=total, page=page, page_size=size, actions=actions)


@bp.get("/audit/verify")
@login_required("auditor", "rwa_admin", "pmc")
def audit_verify():
    db = get_db()
    rep = audit.verify_chain(db)
    rep["verified_at"] = iso(utcnow())
    last_cp = row(db.execute("""SELECT a.payload, a.created_at, cr.network, cr.status, cr.tx_hash FROM audit_log a
                                LEFT JOIN chain_records cr ON cr.audit_id=a.id WHERE a.action='AUDIT_CHECKPOINT'
                                ORDER BY a.seq DESC LIMIT 1""").fetchone())
    if last_cp:
        p = json.loads(last_cp["payload"])
        anchored = db.execute("SELECT hash FROM audit_log WHERE seq=?", (p["anchored_seq"],)).fetchone()
        last_cp["anchored_seq"] = p["anchored_seq"]
        last_cp["anchored_head_hash"] = p["anchored_head_hash"]
        last_cp["matches_current_db"] = bool(anchored and anchored["hash"] == p["anchored_head_hash"])
        last_cp.pop("payload")
        if chain.enabled and last_cp.get("status") == "confirmed":
            try:
                from ..blockchain import to_bytes32
                last_cp["onchain_verified"] = chain.client.call("AuditVault", "verifyCheckpoint",
                                                                [p["anchored_seq"], to_bytes32(p["anchored_head_hash"])])
            except Exception as e:
                last_cp["onchain_error"] = str(e)[:200]
    rep["last_checkpoint"] = last_cp
    return ok(rep)


@bp.get("/audit/entries/<int:aid>/verify")
@login_required("auditor", "rwa_admin", "pmc")
def audit_entry_verify(aid):
    return ok(audit.verify_entry(get_db(), aid))


@bp.post("/audit/anchor")
@login_required("auditor", "rwa_admin")
def audit_anchor():
    return ok(_tx(records.anchor_checkpoint, g.user))


@bp.get("/chain/status")
@login_required()
def chain_status():
    return ok(chain.status(get_db()))


@bp.get("/chain/records")
@login_required("auditor", "rwa_admin", "pmc")
def chain_records():
    db = get_db()
    u = g.user
    if u["role"] == "auditor":
        clause, params = "1=1", []
    else:
        clause, params = _comm_clause(u, "a.community_id")
    if request.args.get("status"):
        clause += " AND cr.status=?"; params.append(request.args["status"])
    data = rows(db.execute(f"""SELECT cr.*, a.seq audit_seq, a.hash audit_hash, a.actor_label, i.ref incident_ref
                               FROM chain_records cr JOIN audit_log a ON a.id=cr.audit_id
                               LEFT JOIN incidents i ON i.id=cr.incident_id WHERE {clause}
                               ORDER BY cr.id DESC LIMIT 500""", params))
    for d in data:
        d["args"] = json.loads(d["args"])
    return ok(data, chain=chain.status())


@bp.post("/chain/retry")
@login_required("auditor", "rwa_admin")
def chain_retry():
    if not chain.enabled:
        raise ApiError("Blockchain mode is not enabled; records are local-only", 409)
    _tx(lambda db: chain.retry_failed(db))
    return ok()


# ------------------------------------------------------------------ reports
def _csv(filename, header, data):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in data:
        w.writerow([("" if v is None else v) for v in r])
    return Response("﻿" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


@bp.get("/reports/<name>.csv")
@login_required("rwa_admin", "pmc", "auditor", "insurer", "vendor", "resident")
def report_csv(name):
    db = get_db()
    u = g.user
    stamp = utcnow().strftime("%Y%m%d")
    if name == "incidents":
        where, params = analytics.build_filters(u, request.args)
        if u["role"] == "resident":  # residents export only their own incidents
            where += " AND i.reporter_id=?"; params.append(u["id"])
        rs = db.execute(f"""SELECT i.ref, c.name, i.title, i.category, i.severity, i.status, i.location, i.created_at,
                               i.verified_at, i.sla_deadline, i.resolved_at, i.closed_at, v.name, i.escalation_level,
                               i.sla_breached, i.reopen_count, i.ai_method, i.ai_category, i.ai_confidence
                            FROM incidents i JOIN communities c ON c.id=i.community_id
                            LEFT JOIN vendors v ON v.id=i.assigned_vendor_id WHERE {where} ORDER BY i.created_at""", params)
        return _csv(f"samriddhi_incidents_{stamp}.csv",
                    ["Ref", "Community", "Title", "Category", "Severity", "Status", "Location", "Reported", "Verified",
                     "SLA deadline", "Resolved", "Closed", "Vendor", "Escalation level", "SLA breached", "Reopens",
                     "AI method", "AI category", "AI confidence"], [tuple(r) for r in rs])
    if u["role"] in ("resident",):
        raise ApiError("Not permitted", 403)
    if name == "vendors":
        data = analytics.vendor_performance(db, u, request.args)
        return _csv(f"samriddhi_vendor_performance_{stamp}.csv",
                    ["Code", "Vendor", "Categories", "Assigned", "Completed", "Pending", "Declined", "Avg resolution (h)",
                     "SLA compliance %", "SLA breaches", "Reopen rate %", "Acceptance %", "Rating"],
                    [(v["code"], v["name"], " ".join(v["categories"]), v["assigned"], v["completed"], v["pending"],
                      v["declined"], v["avg_resolution_hours"], v["sla_compliance_pct"], v["sla_breaches"],
                      v["reopen_rate_pct"], v["acceptance_rate_pct"], v["rating"]) for v in data])
    pred, params = incident_scope(u)
    if name == "sla":
        rs = db.execute(f"""SELECT i.ref, c.name, i.severity, b.deadline, b.detected_at, b.status_at_breach, v.name,
                               i.escalation_level, i.status FROM sla_breaches b JOIN incidents i ON i.id=b.incident_id
                            JOIN communities c ON c.id=i.community_id LEFT JOIN vendors v ON v.id=b.vendor_id
                            WHERE {pred} ORDER BY b.detected_at""", params)
        return _csv(f"samriddhi_sla_breaches_{stamp}.csv", ["Ref", "Community", "Severity", "Deadline", "Detected",
                    "Status at breach", "Vendor", "Escalation level", "Current status"], [tuple(r) for r in rs])
    if name == "compliance" and u["role"] in ("rwa_admin", "pmc", "auditor", "insurer"):
        clause, cparams = _comm_clause(u, "r.community_id")
        rs = db.execute(f"""SELECT r.id, c.name, r.record_type, r.title, r.status, i.ref, r.due_date, r.created_at,
                               r.reviewed_at, ru.name, r.review_note FROM compliance_records r
                            JOIN communities c ON c.id=r.community_id LEFT JOIN incidents i ON i.id=r.incident_id
                            LEFT JOIN users ru ON ru.id=r.reviewed_by WHERE {clause} ORDER BY r.created_at""", cparams)
        return _csv(f"samriddhi_compliance_{stamp}.csv", ["ID", "Community", "Type", "Title", "Status", "Incident",
                    "Due", "Created", "Reviewed at", "Reviewed by", "Review note"], [tuple(r) for r in rs])
    if name == "audit" and u["role"] in ("auditor", "rwa_admin", "pmc"):
        clause, aparams = _audit_scope(u)
        rs = db.execute(f"""SELECT a.seq, a.created_at, a.action, a.entity_type, a.entity_id, a.actor_label, a.prev_hash,
                               a.hash, cr.network, cr.status, cr.tx_hash, cr.contract_name
                            FROM audit_log a LEFT JOIN chain_records cr ON cr.audit_id=a.id WHERE {clause}
                            ORDER BY a.seq""", aparams)
        return _csv(f"samriddhi_audit_trail_{stamp}.csv", ["Seq", "Timestamp", "Action", "Entity", "Entity ID", "Actor",
                    "Prev hash", "Hash", "Network", "Chain status", "Tx hash", "Contract"], [tuple(r) for r in rs])
    raise ApiError("Unknown or unauthorised report", 404)
