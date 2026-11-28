"""Incident lifecycle – the backend-enforced state machine.

Every action is validated against (role, current status, ownership) here; the
frontend merely renders the actions returned by `available_actions`.
Each transition writes: incident row update, incident_history entry, a hash-chained
audit entry, an optional blockchain record, and notifications.
"""
import json
import logging

from . import audit, evidence as ev_mod
from .ai import classifier
from .blockchain import chain
from .constants import (ACCEPTED, AI_PENDING, ASSIGNED, CATEGORIES, CLOSED, DEFAULT_SLA_HOURS, ESCALATED,
                        IN_PROGRESS, MORE_INFO, REJECTED, REOPENED, REPORTED, RESOLVED, REVIEW_STATES,
                        SEVERITIES, SLA_ACTIVE_STATES, STATUS_LABELS, UNDER_REVIEW, VERIFIED, category_label)
from .utils import ApiError, add_hours, clean_str, iso, parse_iso, utcnow

log = logging.getLogger("samriddhi.workflow")


# ------------------------------------------------------------- helpers --
def _now(now):
    return now or iso(utcnow())


def epoch(s):
    d = parse_iso(s)
    return int(d.timestamp()) if d else 0


def get_incident(conn, incident_id):
    r = conn.execute("SELECT * FROM incidents WHERE id=?", (incident_id,)).fetchone()
    if not r:
        raise ApiError("Incident not found", 404)
    return dict(r)


def community(conn, cid):
    return dict(conn.execute("SELECT * FROM communities WHERE id=?", (cid,)).fetchone())


def sla_hours_for(conn, community_id, severity):
    r = conn.execute("SELECT hours FROM sla_policies WHERE community_id=? AND severity=?",
                     (community_id, severity)).fetchone()
    return r["hours"] if r else DEFAULT_SLA_HOURS[severity]


def notify(conn, user_ids, incident_id, message, level="info", now=None):
    for uid in {u for u in user_ids if u}:
        conn.execute("INSERT INTO notifications (user_id, incident_id, message, level, created_at) VALUES (?,?,?,?,?)",
                     (uid, incident_id, message, level, _now(now)))


def admins_of(conn, community_id):
    return [r["id"] for r in conn.execute("SELECT id FROM users WHERE role='rwa_admin' AND active=1 AND community_id=?",
                                          (community_id,))]


def vendor_users(conn, vendor_id):
    return [r["id"] for r in conn.execute("SELECT id FROM users WHERE role='vendor' AND active=1 AND vendor_id=?",
                                          (vendor_id,))]


def pmc_users(conn, community_id):
    return [r["id"] for r in conn.execute(
        "SELECT u.id FROM users u JOIN communities c ON c.pmc_id=u.pmc_id WHERE u.role='pmc' AND c.id=?",
        (community_id,))]


def actor_label(actor):
    return f'{actor["name"]} ({actor["role"]})' if actor else "System"


def record_step(conn, inc, *, actor, action, to_status=None, comment=None, evidence_ids=None, payload=None,
                chain_spec=None, now=None, updates=None):
    """Apply a status change (or a non-status event) with history + audit + chain record."""
    now = _now(now)
    from_status = inc["status"]
    fields = dict(updates or {})
    if to_status:
        fields["status"] = to_status
    fields["updated_at"] = now
    sets = ", ".join(f"{k}=?" for k in fields)
    conn.execute(f"UPDATE incidents SET {sets} WHERE id=?", (*fields.values(), inc["id"]))
    inc.update(fields)
    body = {"ref": inc["ref"], "from_status": from_status, "to_status": to_status or from_status,
            "comment": comment, "evidence_ids": evidence_ids or []}
    body.update(payload or {})
    entry = audit.append(conn, action=action, entity_type="incident", entity_id=inc["id"], incident_id=inc["id"],
                         community_id=inc["community_id"], actor=actor, payload=body, now=now)
    conn.execute(
        """INSERT INTO incident_history (incident_id, action, from_status, to_status, actor_id, actor_label, comment,
               evidence_ids, audit_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (inc["id"], action, from_status, to_status or from_status, actor["id"] if actor else None,
         actor_label(actor), comment, json.dumps(evidence_ids or []), entry["id"], now))
    if chain_spec:
        contract, fn, args = chain_spec
        chain.record(conn, audit_entry=entry, event=action, contract=contract, function=fn,
                     args=[entry["hash"] if a == "__AUDIT_HASH__" else a for a in args],
                     incident_id=inc["id"], now=now)
    return entry


def store_files(conn, inc, actor, kind, prepared, now=None):
    ids = []
    for p in prepared:
        e = ev_mod.store(conn, incident_id=inc["id"], uploader_id=actor["id"], kind=kind, prepared=p, now=now)
        ids.append(e["id"])
    return ids


# --------------------------------------------------------------- create --
def validate_incident_fields(data):
    title = clean_str(data.get("title"), "Title", min_len=5, max_len=120)
    description = clean_str(data.get("description"), "Description", min_len=10, max_len=3000)
    location = clean_str(data.get("location"), "Location", min_len=2, max_len=150)
    category = (data.get("category") or "").strip()
    if category not in CATEGORIES:
        raise ApiError("Please choose a valid incident category", 422, {"field": "category"})
    severity = (data.get("severity") or "").strip().lower() or None
    if severity and severity not in SEVERITIES:
        raise ApiError("Invalid severity", 422, {"field": "severity"})
    return title, description, location, category, severity


def next_ref(conn, comm):
    n = conn.execute("SELECT COUNT(*) n FROM incidents WHERE community_id=?", (comm["id"],)).fetchone()["n"] + 1
    while True:
        ref = f"SAM-{comm['code']}-{n:04d}"
        if not conn.execute("SELECT 1 FROM incidents WHERE ref=?", (ref,)).fetchone():
            return ref
        n += 1


def duplicate_lookup_factory(conn, exclude_incident_id=None):
    rows = conn.execute("""SELECT e.sha256, e.phash, i.ref, i.id FROM evidence e JOIN incidents i ON i.id=e.incident_id
                           WHERE e.mime LIKE 'image/%'""").fetchall()

    def lookup(phash, sha):
        hits = []
        for r in rows:
            if r["id"] == exclude_incident_id:
                continue
            if r["sha256"] == sha or (phash and r["phash"] and ev_mod.hamming(phash, r["phash"]) <= 5):
                hits.append(r["ref"])
        return sorted(set(hits))
    return lookup


def run_ai(conn, inc, image_items, now=None):
    """Run AI validation for an incident; returns result dict (or raises)."""
    return classifier.analyze(title=inc["title"], description=inc["description"],
                              selected_category=inc["reported_category"], images=image_items,
                              duplicate_lookup=duplicate_lookup_factory(conn, inc["id"]))


def image_items_for(conn, incident_id):
    from PIL import Image
    items = []
    for e in conn.execute("SELECT * FROM evidence WHERE incident_id=? AND kind IN ('report','info') AND mime LIKE 'image/%' "
                          "ORDER BY id LIMIT 3", (incident_id,)):
        try:
            img = Image.open(ev_mod.file_path(e))
            img.load()
            items.append((e["original_name"], img, e["phash"], e["sha256"]))
        except Exception:
            continue
    return items


def apply_ai(conn, inc, now=None):
    """Move an incident through AI validation into the review queue."""
    items = image_items_for(conn, inc["id"])
    if not items:
        record_step(conn, inc, actor=None, action="AI_SKIPPED", to_status=UNDER_REVIEW,
                    comment="No image evidence attached – AI image validation skipped. Queued for RWA review.", now=now)
        return None
    try:
        res = run_ai(conn, inc, items, now)
    except Exception as e:  # keep incident in AI pending; admin can re-run
        log.exception("AI failed")
        record_step(conn, inc, actor=None, action="AI_FAILED", comment=f"AI validation error: {e}", now=now)
        return None
    summary = (f"{res['method_label']}: suggests '{res['suggested_label']}' "
               f"(confidence {res['confidence']:.0%}), severity '{res['severity_suggestion']}'.")
    if res["flags"]:
        summary += " Flags: " + "; ".join(f["code"] for f in res["flags"])
    record_step(conn, inc, actor=None, action="AI_VALIDATED", to_status=UNDER_REVIEW, comment=summary,
                payload={"ai_method": res["method"], "suggested": res["suggested_category"],
                         "confidence": res["confidence"], "flags": [f["code"] for f in res["flags"]]},
                updates={"ai_method": res["method"], "ai_category": res["suggested_category"],
                         "ai_confidence": res["confidence"], "ai_flagged": 1 if res["needs_admin_attention"] else 0,
                         "ai_result": json.dumps(res)}, now=now)
    return res


def create_incident(conn, user, data, prepared_files, now=None):
    if user["role"] != "resident":
        raise ApiError("Only residents can report incidents", 403)
    now = _now(now)
    title, description, location, category, severity = validate_incident_fields(data)
    comm = community(conn, user["community_id"])
    ref = next_ref(conn, comm)
    sev = severity or CATEGORIES[category][1]
    cur = conn.execute(
        """INSERT INTO incidents (ref, community_id, reporter_id, title, description, category, reported_category,
               location, severity, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (ref, comm["id"], user["id"], title, description, category, category, location, sev, REPORTED, now, now))
    inc = get_incident(conn, cur.lastrowid)
    ev_ids = store_files(conn, inc, user, "report", prepared_files, now)
    entry = audit.append(conn, action="INCIDENT_REPORTED", entity_type="incident", entity_id=inc["id"],
                         incident_id=inc["id"], community_id=comm["id"], actor=user, now=now,
                         payload={"ref": ref, "category": category, "severity": sev, "location": location,
                                  "evidence_sha256": [r["sha256"] for r in conn.execute(
                                      "SELECT sha256 FROM evidence WHERE incident_id=?", (inc["id"],))]})
    conn.execute("""INSERT INTO incident_history (incident_id, action, from_status, to_status, actor_id, actor_label,
                    comment, evidence_ids, audit_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                 (inc["id"], "INCIDENT_REPORTED", None, REPORTED, user["id"], actor_label(user),
                  "Incident reported by resident", json.dumps(ev_ids), entry["id"], now))
    if any(p["image"] is not None for p in prepared_files):
        record_step(conn, inc, actor=None, action="AI_VALIDATION_STARTED", to_status=AI_PENDING,
                    comment="Image evidence received – AI validation started", now=now)
    apply_ai(conn, inc, now)
    notify(conn, admins_of(conn, comm["id"]), inc["id"],
           f"New incident {ref}: {title}" + (" – AI flagged for attention" if inc.get("ai_flagged") else ""),
           "warning" if inc.get("ai_flagged") else "info", now)
    notify(conn, [user["id"]], inc["id"], f"Your incident {ref} was submitted and is under review.", now=now)
    return inc


# -------------------------------------------------------------- actions --
def _is_reporter(user, inc):
    return user["role"] == "resident" and inc["reporter_id"] == user["id"]


def _is_admin(user, inc):
    return user["role"] == "rwa_admin" and user["community_id"] == inc["community_id"]


def _current_assignment(conn, inc):
    r = conn.execute("""SELECT * FROM vendor_assignments WHERE incident_id=? AND status IN ('pending','accepted')
                        ORDER BY id DESC LIMIT 1""", (inc["id"],)).fetchone()
    return dict(r) if r else None


def _is_assigned_vendor(conn, user, inc, statuses=("pending", "accepted")):
    if user["role"] != "vendor":
        return False
    a = _current_assignment(conn, inc)
    return bool(a and a["vendor_id"] == user["vendor_id"] and a["status"] in statuses)


ACTIONS = {
    # name: (label, allowed from statuses, permission check)
    "stamp": ("Verify & Stamp", REVIEW_STATES, lambda c, u, i: _is_admin(u, i)),
    "request_info": ("Request More Info", REVIEW_STATES, lambda c, u, i: _is_admin(u, i)),
    "reject": ("Reject", REVIEW_STATES | {MORE_INFO}, lambda c, u, i: _is_admin(u, i)),
    "rerun_ai": ("Re-run AI Validation", REVIEW_STATES, lambda c, u, i: _is_admin(u, i)),
    "provide_info": ("Provide Information", {MORE_INFO}, lambda c, u, i: _is_reporter(u, i)),
    "assign": ("Assign Vendor", {VERIFIED, REOPENED, ESCALATED, ASSIGNED}, lambda c, u, i: _is_admin(u, i)),
    "accept": ("Accept Assignment", {ASSIGNED, ESCALATED}, lambda c, u, i: _is_assigned_vendor(c, u, i, ("pending",))),
    "decline": ("Decline Assignment", {ASSIGNED, ESCALATED}, lambda c, u, i: _is_assigned_vendor(c, u, i, ("pending",))),
    "progress": ("Post Progress Update", {ACCEPTED, IN_PROGRESS, ESCALATED},
                 lambda c, u, i: _is_assigned_vendor(c, u, i, ("accepted",))),
    "resolve": ("Submit Resolution", {ACCEPTED, IN_PROGRESS, ESCALATED},
                lambda c, u, i: _is_assigned_vendor(c, u, i, ("accepted",))),
    "approve": ("Approve Resolution & Close", {RESOLVED}, lambda c, u, i: _is_admin(u, i)),
    "reject_resolution": ("Return to Vendor", {RESOLVED}, lambda c, u, i: _is_admin(u, i)),
    "reopen": ("Reopen Incident", {RESOLVED, CLOSED}, lambda c, u, i: _is_reporter(u, i) or _is_admin(u, i)),
    "escalate": ("Escalate", SLA_ACTIVE_STATES, lambda c, u, i: _is_admin(u, i)),
    "set_severity": ("Change Severity", SLA_ACTIVE_STATES, lambda c, u, i: _is_admin(u, i)),
    "comment": ("Add Comment", None, lambda c, u, i: u["role"] in ("resident", "rwa_admin", "vendor", "pmc")),
}


def available_actions(conn, user, inc):
    out = []
    for name, (label, states, check) in ACTIONS.items():
        if states is not None and inc["status"] not in states:
            continue
        if name == "comment" and inc["status"] in (CLOSED, REJECTED):
            continue
        try:
            if check(conn, user, inc):
                out.append({"action": name, "label": label})
        except Exception:
            continue
    return out


def perform_action(conn, user, incident_id, action, form, prepared_files, now=None):
    now = _now(now)
    inc = get_incident(conn, incident_id)
    if action not in ACTIONS:
        raise ApiError(f"Unknown action '{action}'", 400)
    label, states, check = ACTIONS[action]
    if not check(conn, user, inc):
        raise ApiError(f"You are not permitted to '{label}' on this incident", 403)
    if states is not None and inc["status"] not in states:
        raise ApiError(f"Cannot '{label}' while incident is {STATUS_LABELS.get(inc['status'], inc['status'])}", 409,
                       {"current_status": inc["status"]})
    handler = globals()[f"_do_{action}"]
    handler(conn, user, inc, form, prepared_files, now)
    return get_incident(conn, incident_id)


def _comment(form, required=False, min_len=3, field="Comment"):
    return clean_str(form.get("comment"), field, required=required, min_len=min_len if required else 1, max_len=2000)


def _do_stamp(conn, user, inc, form, files, now):
    severity = (form.get("severity") or inc["severity"]).lower()
    if severity not in SEVERITIES:
        raise ApiError("Invalid severity", 422)
    category = form.get("category") or inc["category"]
    if category not in CATEGORIES:
        raise ApiError("Invalid category", 422)
    hours = form.get("sla_hours")
    hours = int(hours) if hours not in (None, "") else sla_hours_for(conn, inc["community_id"], severity)
    if not 1 <= hours <= 2160:
        raise ApiError("SLA hours must be between 1 and 2160", 422)
    comment = _comment(form) or "Evidence reviewed and incident verified"
    ev_ids = store_files(conn, inc, user, "info", files, now)
    deadline = add_hours(now, hours)
    comm = community(conn, inc["community_id"])
    ev_hash = ev_mod.evidence_set_hash(conn, inc["id"])
    record_step(conn, inc, actor=user, action="INCIDENT_STAMPED", to_status=VERIFIED, comment=comment,
                evidence_ids=ev_ids, now=now,
                payload={"severity": severity, "category": category, "sla_hours": hours, "sla_deadline": deadline,
                         "evidence_set_sha256": ev_hash,
                         "ai_suggested": inc.get("ai_category"), "ai_override": bool(inc.get("ai_category")
                                                                                     and inc["ai_category"] != category)},
                updates={"severity": severity, "category": category, "sla_hours": hours, "sla_started_at": now,
                         "sla_deadline": deadline, "verified_by": user["id"], "verified_at": now, "sla_breached": 0},
                chain_spec=("IncidentRegistry", "stampIncident",
                            [inc["ref"], comm["code"], severity, ev_hash, "__AUDIT_HASH__"]))
    notify(conn, [inc["reporter_id"]], inc["id"],
           f"{inc['ref']} verified by RWA. Severity {severity}, SLA deadline set ({hours}h).", now=now)


def _do_request_info(conn, user, inc, form, files, now):
    comment = _comment(form, required=True, min_len=5)
    record_step(conn, inc, actor=user, action="INFO_REQUESTED", to_status=MORE_INFO, comment=comment, now=now)
    notify(conn, [inc["reporter_id"]], inc["id"], f"RWA needs more information on {inc['ref']}: {comment}",
           "warning", now)


def _do_provide_info(conn, user, inc, form, files, now):
    comment = _comment(form, required=True, min_len=5)
    ev_ids = store_files(conn, inc, user, "info", files, now)
    record_step(conn, inc, actor=user, action="INFO_PROVIDED", to_status=UNDER_REVIEW, comment=comment,
                evidence_ids=ev_ids, now=now)
    if any(p["image"] is not None for p in files):
        apply_ai_refresh(conn, inc, now)
    notify(conn, admins_of(conn, inc["community_id"]), inc["id"],
           f"Resident responded on {inc['ref']} – back in review queue", now=now)


def apply_ai_refresh(conn, inc, now):
    items = image_items_for(conn, inc["id"])
    if not items:
        return
    res = run_ai(conn, inc, items, now)
    record_step(conn, inc, actor=None, action="AI_REVALIDATED",
                comment=f"{res['method_label']}: suggests '{res['suggested_label']}' ({res['confidence']:.0%})",
                updates={"ai_method": res["method"], "ai_category": res["suggested_category"],
                         "ai_confidence": res["confidence"], "ai_flagged": 1 if res["needs_admin_attention"] else 0,
                         "ai_result": json.dumps(res)}, now=now)


def _do_rerun_ai(conn, user, inc, form, files, now):
    items = image_items_for(conn, inc["id"])
    if not items:
        raise ApiError("No image evidence to analyse", 409)
    res = run_ai(conn, inc, items, now)
    record_step(conn, inc, actor=user, action="AI_REVALIDATED",
                to_status=UNDER_REVIEW if inc["status"] == AI_PENDING else None,
                comment=f"{res['method_label']}: suggests '{res['suggested_label']}' ({res['confidence']:.0%})",
                updates={"ai_method": res["method"], "ai_category": res["suggested_category"],
                         "ai_confidence": res["confidence"], "ai_flagged": 1 if res["needs_admin_attention"] else 0,
                         "ai_result": json.dumps(res)}, now=now)


def _do_reject(conn, user, inc, form, files, now):
    reason = _comment(form, required=True, min_len=5, field="Rejection reason")
    record_step(conn, inc, actor=user, action="INCIDENT_REJECTED", to_status=REJECTED, comment=reason, now=now,
                updates={"closed_at": now})
    notify(conn, [inc["reporter_id"]], inc["id"], f"{inc['ref']} was rejected: {reason}", "warning", now)


def _do_assign(conn, user, inc, form, files, now):
    try:
        vendor_id = int(form.get("vendor_id") or 0)
    except ValueError:
        vendor_id = 0
    v = conn.execute("""SELECT v.* FROM vendors v JOIN vendor_communities vc ON vc.vendor_id=v.id
                        WHERE v.id=? AND vc.community_id=? AND v.active=1""", (vendor_id, inc["community_id"])).fetchone()
    if not v:
        raise ApiError("Select an active vendor registered with this community", 422, {"field": "vendor_id"})
    v = dict(v)
    serves = inc["category"] in v["categories"].split(",")
    override = str(form.get("override_category", "")).lower() in ("1", "true", "yes", "on")
    if not serves and not override:
        raise ApiError(f"{v['name']} is not registered for '{category_label(inc['category'])}'. "
                       "Tick 'assign anyway' to override.", 422, {"field": "vendor_id"})
    prev = _current_assignment(conn, inc)
    if prev:
        conn.execute("UPDATE vendor_assignments SET status='superseded', responded_at=COALESCE(responded_at, ?) "
                     "WHERE id=?", (now, prev["id"]))
    comment = _comment(form) or f"Assigned to {v['name']}"
    updates = {"assigned_vendor_id": v["id"]}
    if inc["status"] == REOPENED or not inc.get("sla_deadline"):
        hours = inc.get("sla_hours") or sla_hours_for(conn, inc["community_id"], inc["severity"])
        updates.update({"sla_hours": hours, "sla_started_at": now, "sla_deadline": add_hours(now, hours),
                        "sla_breached": 0})
    conn.execute("""INSERT INTO vendor_assignments (incident_id, vendor_id, assigned_by, status, assigned_at, reason)
                    VALUES (?,?,?,?,?,?)""", (inc["id"], v["id"], user["id"], "pending", now,
                                               None if serves else "category override"))
    deadline = updates.get("sla_deadline") or inc["sla_deadline"]
    record_step(conn, inc, actor=user, action="VENDOR_ASSIGNED", to_status=ASSIGNED, comment=comment, now=now,
                payload={"vendor_id": v["id"], "vendor_code": v["code"], "vendor_name": v["name"],
                         "reassignment": bool(prev), "sla_deadline": deadline, "category_override": not serves},
                updates=updates,
                chain_spec=("VendorRegistry", "recordAssignment", [inc["ref"], v["code"], epoch(deadline),
                                                                    "__AUDIT_HASH__"]))
    notify(conn, vendor_users(conn, v["id"]), inc["id"],
           f"New assignment {inc['ref']} ({inc['severity']}): {inc['title']}", "warning", now)
    notify(conn, [inc["reporter_id"]], inc["id"], f"{inc['ref']} assigned to {v['name']}", now=now)


def _do_accept(conn, user, inc, form, files, now):
    a = _current_assignment(conn, inc)
    conn.execute("UPDATE vendor_assignments SET status='accepted', responded_at=? WHERE id=?", (now, a["id"]))
    record_step(conn, inc, actor=user, action="ASSIGNMENT_ACCEPTED", to_status=ACCEPTED,
                comment=_comment(form) or "Vendor accepted the assignment", now=now)
    notify(conn, admins_of(conn, inc["community_id"]) + [inc["reporter_id"]], inc["id"],
           f"Vendor accepted {inc['ref']}", now=now)


def _do_decline(conn, user, inc, form, files, now):
    reason = _comment(form, required=True, min_len=5, field="Reason for declining")
    a = _current_assignment(conn, inc)
    conn.execute("UPDATE vendor_assignments SET status='declined', reason=?, responded_at=? WHERE id=?",
                 (reason, now, a["id"]))
    record_step(conn, inc, actor=user, action="ASSIGNMENT_DECLINED", to_status=VERIFIED, comment=reason, now=now,
                updates={"assigned_vendor_id": None})
    notify(conn, admins_of(conn, inc["community_id"]), inc["id"],
           f"Vendor declined {inc['ref']}: {reason} – please reassign", "warning", now)


def _do_progress(conn, user, inc, form, files, now):
    comment = _comment(form, required=True, min_len=5, field="Progress update")
    ev_ids = store_files(conn, inc, user, "progress", files, now)
    record_step(conn, inc, actor=user, action="PROGRESS_UPDATE",
                to_status=IN_PROGRESS if inc["status"] != IN_PROGRESS else None,
                comment=comment, evidence_ids=ev_ids, now=now)
    notify(conn, [inc["reporter_id"]], inc["id"], f"Progress on {inc['ref']}: {comment[:120]}", now=now)


def _do_resolve(conn, user, inc, form, files, now):
    comment = _comment(form, required=True, min_len=5, field="Resolution summary")
    if not files:
        raise ApiError("Upload at least one resolution photo/document as evidence", 422, {"field": "files"})
    ev_ids = store_files(conn, inc, user, "resolution", files, now)
    a = _current_assignment(conn, inc)
    conn.execute("UPDATE vendor_assignments SET completed_at=? WHERE id=?", (now, a["id"]))
    ev_hash = ev_mod.evidence_set_hash(conn, inc["id"])
    record_step(conn, inc, actor=user, action="RESOLUTION_SUBMITTED", to_status=RESOLVED, comment=comment,
                evidence_ids=ev_ids, now=now, updates={"resolved_at": now},
                payload={"evidence_set_sha256": ev_hash, "within_sla": bool(inc["sla_deadline"]) and now <= inc["sla_deadline"]},
                chain_spec=("IncidentRegistry", "recordLifecycleEvent",
                            [inc["ref"], "RESOLUTION_SUBMITTED", ev_hash, "__AUDIT_HASH__"]))
    notify(conn, admins_of(conn, inc["community_id"]) + [inc["reporter_id"]], inc["id"],
           f"Resolution submitted for {inc['ref']} – awaiting RWA approval", now=now)


def _do_approve(conn, user, inc, form, files, now):
    comment = _comment(form) or "Resolution evidence verified; incident closed"
    a = conn.execute("""SELECT * FROM vendor_assignments WHERE incident_id=? AND status='accepted'
                        ORDER BY id DESC LIMIT 1""", (inc["id"],)).fetchone()
    if a:
        conn.execute("UPDATE vendor_assignments SET status='completed', completed_at=COALESCE(completed_at, ?) "
                     "WHERE id=?", (now, a["id"]))
    ev_hash = ev_mod.evidence_set_hash(conn, inc["id"])
    record_step(conn, inc, actor=user, action="RESOLUTION_APPROVED", to_status=CLOSED, comment=comment, now=now,
                updates={"closed_at": now}, payload={"evidence_set_sha256": ev_hash},
                chain_spec=("IncidentRegistry", "recordLifecycleEvent",
                            [inc["ref"], "RESOLUTION_APPROVED", ev_hash, "__AUDIT_HASH__"]))
    from .records import auto_compliance_for_incident  # local import avoids a cycle
    auto_compliance_for_incident(conn, inc, user, now)
    notify(conn, [inc["reporter_id"]] + (vendor_users(conn, inc["assigned_vendor_id"]) if inc["assigned_vendor_id"] else []),
           inc["id"], f"{inc['ref']} closed – resolution approved by RWA. You can reopen it if unsatisfied.", now=now)


def _do_reject_resolution(conn, user, inc, form, files, now):
    comment = _comment(form, required=True, min_len=5, field="Reason")
    a = conn.execute("""SELECT * FROM vendor_assignments WHERE incident_id=? AND status='accepted'
                        ORDER BY id DESC LIMIT 1""", (inc["id"],)).fetchone()
    if a:
        conn.execute("UPDATE vendor_assignments SET completed_at=NULL WHERE id=?", (a["id"],))
    record_step(conn, inc, actor=user, action="RESOLUTION_RETURNED", to_status=IN_PROGRESS, comment=comment, now=now,
                updates={"resolved_at": None})
    if inc["assigned_vendor_id"]:
        notify(conn, vendor_users(conn, inc["assigned_vendor_id"]), inc["id"],
               f"RWA returned {inc['ref']}: {comment}", "warning", now)


def _do_reopen(conn, user, inc, form, files, now):
    reason = _comment(form, required=True, min_len=5, field="Reason for reopening")
    ev_ids = store_files(conn, inc, user, "info", files, now)
    for a in conn.execute("SELECT id FROM vendor_assignments WHERE incident_id=? AND status IN ('accepted','pending')",
                          (inc["id"],)):
        conn.execute("UPDATE vendor_assignments SET status='completed' WHERE id=?", (a["id"],))
    record_step(conn, inc, actor=user, action="INCIDENT_REOPENED", to_status=REOPENED, comment=reason,
                evidence_ids=ev_ids, now=now,
                updates={"reopen_count": inc["reopen_count"] + 1, "closed_at": None, "resolved_at": None,
                         "sla_started_at": now, "sla_deadline": add_hours(now, inc["sla_hours"] or
                                                                          sla_hours_for(conn, inc["community_id"], inc["severity"])),
                         "sla_breached": 0, "escalation_level": 0},
                chain_spec=("IncidentRegistry", "recordLifecycleEvent",
                            [inc["ref"], "REOPENED", ev_mod.evidence_set_hash(conn, inc["id"]), "__AUDIT_HASH__"]))
    notify(conn, admins_of(conn, inc["community_id"]), inc["id"], f"{inc['ref']} was reopened: {reason}", "warning", now)


def escalate(conn, inc, *, level, reason, trigger, actor=None, now=None):
    now = _now(now)
    conn.execute("INSERT INTO escalations (incident_id, level, reason, trigger, actor_id, created_at) VALUES (?,?,?,?,?,?)",
                 (inc["id"], level, reason, trigger, actor["id"] if actor else None, now))
    from .utils import sha256_hex
    record_step(conn, inc, actor=actor, action="ESCALATED", to_status=ESCALATED, comment=f"Level {level}: {reason}",
                now=now, updates={"escalation_level": level},
                payload={"level": level, "trigger": trigger, "reason": reason},
                chain_spec=("EscalationLog", "logEscalation",
                            [inc["ref"], level, trigger, sha256_hex(reason), "__AUDIT_HASH__"]))
    targets = admins_of(conn, inc["community_id"])
    if level >= 2 or trigger == "manual":
        targets += pmc_users(conn, inc["community_id"])
    if inc["assigned_vendor_id"]:
        targets += vendor_users(conn, inc["assigned_vendor_id"])
    notify(conn, targets, inc["id"], f"ESCALATION L{level} on {inc['ref']}: {reason}", "danger", now)


def _do_escalate(conn, user, inc, form, files, now):
    reason = _comment(form, required=True, min_len=5, field="Escalation reason")
    escalate(conn, inc, level=min(inc["escalation_level"] + 1, 3), reason=reason, trigger="manual", actor=user, now=now)


def _do_set_severity(conn, user, inc, form, files, now):
    severity = (form.get("severity") or "").lower()
    if severity not in SEVERITIES:
        raise ApiError("Invalid severity", 422)
    hours = sla_hours_for(conn, inc["community_id"], severity)
    start = inc["sla_started_at"] or now
    record_step(conn, inc, actor=user, action="SEVERITY_CHANGED", comment=_comment(form) or f"Severity set to {severity}",
                now=now, payload={"old": inc["severity"], "new": severity, "sla_hours": hours},
                updates={"severity": severity, "sla_hours": hours, "sla_deadline": add_hours(start, hours)})


def _do_comment(conn, user, inc, form, files, now):
    comment = _comment(form, required=True, min_len=2)
    ev_ids = store_files(conn, inc, user, "progress" if user["role"] == "vendor" else "info", files, now)
    record_step(conn, inc, actor=user, action="COMMENT", comment=comment, evidence_ids=ev_ids, now=now)
