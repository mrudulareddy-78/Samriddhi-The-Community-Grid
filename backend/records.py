"""Compliance records, insurance claim references, vendor registration and audit anchoring."""
from . import audit, evidence as ev_mod
from .auth import hash_password, validate_password, EMAIL_RE
from .blockchain import chain
from .constants import CATEGORIES, CLOSED, RESOLVED
from .utils import ApiError, canonical_json, clean_str, iso, sha256_hex, utcnow
from .workflow import community, get_incident, notify

RECORD_TYPES = {"fire_safety": "Fire Safety", "electrical_safety": "Electrical Safety",
                "lift_maintenance": "Lift Maintenance", "infrastructure": "Infrastructure Maintenance",
                "other": "Other"}
CLAIM_STATUSES = ("submitted", "under_review", "approved", "rejected")


def _doc_hash(rec: dict) -> str:
    keys = ("id", "community_id", "incident_id", "record_type", "title", "description", "status", "due_date",
            "review_note")
    return sha256_hex(canonical_json({k: rec.get(k) for k in keys}))


def _chain_compliance(conn, rec, entry, now):
    code = community(conn, rec["community_id"])["code"]
    chain.record(conn, audit_entry=entry, event="COMPLIANCE_" + rec["status"].upper(), contract="ComplianceTracker",
                 function="recordCompliance",
                 args=[rec["id"], code, rec["record_type"], rec["status"], _doc_hash(rec), entry["hash"]],
                 incident_id=rec.get("incident_id"), now=now)


def create_compliance(conn, user, data, now=None):
    now = now or iso(utcnow())
    if user["role"] != "rwa_admin":
        raise ApiError("Only RWA admins create compliance records", 403)
    rtype = data.get("record_type")
    if rtype not in RECORD_TYPES:
        raise ApiError("Invalid record type", 422, {"field": "record_type"})
    title = clean_str(data.get("title"), "Title", min_len=4, max_len=150)
    desc = clean_str(data.get("description"), "Description", required=False, max_len=3000)
    status = data.get("status") or "open"
    if status not in ("open", "documented"):
        raise ApiError("Status must be open or documented", 422)
    due = (data.get("due_date") or "").strip()[:10] or None
    inc_id = data.get("incident_id") or None
    if inc_id:
        inc = get_incident(conn, int(inc_id))
        if inc["community_id"] != user["community_id"]:
            raise ApiError("Incident belongs to another community", 403)
        inc_id = inc["id"]
    cur = conn.execute("""INSERT INTO compliance_records (community_id, incident_id, record_type, title, description,
                          status, due_date, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?)""",
                       (user["community_id"], inc_id, rtype, title, desc, status, due, user["id"], now))
    rec = dict(conn.execute("SELECT * FROM compliance_records WHERE id=?", (cur.lastrowid,)).fetchone())
    entry = audit.append(conn, action="COMPLIANCE_RECORDED", entity_type="compliance", entity_id=rec["id"],
                         incident_id=inc_id, community_id=rec["community_id"], actor=user, now=now,
                         payload={"record_type": rtype, "title": title, "status": status, "doc_hash": _doc_hash(rec)})
    _chain_compliance(conn, rec, entry, now)
    return rec


def auto_compliance_for_incident(conn, inc, user, now):
    """When a safety-relevant incident is closed, file a 'documented' compliance record automatically."""
    rtype = CATEGORIES.get(inc["category"], (None, None, None))[2]
    if not rtype or rtype == "infrastructure" and inc["severity"] == "low":
        return None
    exists = conn.execute("SELECT 1 FROM compliance_records WHERE incident_id=? AND record_type=?",
                          (inc["id"], rtype)).fetchone()
    if exists:
        return None
    cur = conn.execute("""INSERT INTO compliance_records (community_id, incident_id, record_type, title, description,
                          status, created_by, created_at) VALUES (?,?,?,?,?,?,?,?)""",
                       (inc["community_id"], inc["id"], rtype, f"Resolution record: {inc['ref']} – {inc['title']}",
                        "Auto-filed on closure. Resolution evidence and SLA outcome are linked to the incident record.",
                        "documented", user["id"], now))
    rec = dict(conn.execute("SELECT * FROM compliance_records WHERE id=?", (cur.lastrowid,)).fetchone())
    entry = audit.append(conn, action="COMPLIANCE_RECORDED", entity_type="compliance", entity_id=rec["id"],
                         incident_id=inc["id"], community_id=inc["community_id"], actor=user, now=now,
                         payload={"record_type": rtype, "auto": True, "doc_hash": _doc_hash(rec)})
    _chain_compliance(conn, rec, entry, now)
    return rec


def update_compliance(conn, user, rec_id, data, now=None):
    now = now or iso(utcnow())
    rec = conn.execute("SELECT * FROM compliance_records WHERE id=?", (rec_id,)).fetchone()
    if not rec:
        raise ApiError("Compliance record not found", 404)
    rec = dict(rec)
    new_status = data.get("status")
    note = clean_str(data.get("note"), "Note", required=False, max_len=1000)
    if new_status == "documented":
        if not (user["role"] == "rwa_admin" and user["community_id"] == rec["community_id"]):
            raise ApiError("Only this community's RWA admin can mark records documented", 403)
    elif new_status == "reviewed":
        allowed = user["role"] == "auditor" or (user["role"] == "pmc" and conn.execute(
            "SELECT 1 FROM communities WHERE id=? AND pmc_id=?", (rec["community_id"], user["pmc_id"])).fetchone())
        if not allowed:
            raise ApiError("Only auditors or the PMC can mark a record reviewed", 403)
        if rec["status"] != "documented":
            raise ApiError("Only documented records can be reviewed", 409)
    else:
        raise ApiError("Status must be 'documented' or 'reviewed'", 422)
    conn.execute("""UPDATE compliance_records SET status=?, review_note=COALESCE(?, review_note),
                    reviewed_by=CASE WHEN ?='reviewed' THEN ? ELSE reviewed_by END,
                    reviewed_at=CASE WHEN ?='reviewed' THEN ? ELSE reviewed_at END WHERE id=?""",
                 (new_status, note, new_status, user["id"], new_status, now, rec_id))
    rec = dict(conn.execute("SELECT * FROM compliance_records WHERE id=?", (rec_id,)).fetchone())
    entry = audit.append(conn, action="COMPLIANCE_" + new_status.upper(), entity_type="compliance", entity_id=rec_id,
                         incident_id=rec["incident_id"], community_id=rec["community_id"], actor=user, now=now,
                         payload={"status": new_status, "note": note, "doc_hash": _doc_hash(rec)})
    _chain_compliance(conn, rec, entry, now)
    return rec


def create_claim(conn, user, data, now=None):
    now = now or iso(utcnow())
    if user["role"] != "rwa_admin":
        raise ApiError("Only RWA admins can register claim references", 403)
    inc = get_incident(conn, int(data.get("incident_id") or 0))
    if inc["community_id"] != user["community_id"]:
        raise ApiError("Incident belongs to another community", 403)
    if inc["status"] not in (RESOLVED, CLOSED) or not CATEGORIES[inc["category"]][3]:
        raise ApiError("Only resolved/closed incidents in insurable categories are eligible", 409)
    insurer = clean_str(data.get("insurer_name"), "Insurer", min_len=2, max_len=120)
    policy = clean_str(data.get("policy_number"), "Policy number", required=False, max_len=60)
    amount = data.get("amount_claimed")
    try:
        amount = float(amount) if amount not in (None, "") else None
    except ValueError:
        raise ApiError("Amount must be a number", 422)
    if amount is not None and amount < 0:
        raise ApiError("Amount cannot be negative", 422)
    notes = clean_str(data.get("notes"), "Notes", required=False, max_len=2000)
    n = conn.execute("SELECT COUNT(*) n FROM insurance_claims").fetchone()["n"] + 1
    claim_ref = f"CLM-{utcnow().year}-{n:04d}"
    cur = conn.execute("""INSERT INTO insurance_claims (claim_ref, incident_id, community_id, insurer_name, policy_number,
                          amount_claimed, status, notes, created_by, created_at, updated_at)
                          VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                       (claim_ref, inc["id"], inc["community_id"], insurer, policy, amount, "submitted", notes,
                        user["id"], now, now))
    ev_hash = ev_mod.evidence_set_hash(conn, inc["id"])
    entry = audit.append(conn, action="CLAIM_REGISTERED", entity_type="insurance_claim", entity_id=claim_ref,
                         incident_id=inc["id"], community_id=inc["community_id"], actor=user, now=now,
                         payload={"claim_ref": claim_ref, "incident_ref": inc["ref"], "insurer": insurer,
                                  "evidence_set_sha256": ev_hash, "amount": amount})
    chain.record(conn, audit_entry=entry, event="CLAIM_REGISTERED", contract="InsuranceClaims", function="registerClaim",
                 args=[claim_ref, inc["ref"], ev_hash, entry["hash"]], incident_id=inc["id"], now=now)
    for u in conn.execute("SELECT id FROM users WHERE role='insurer' AND org_name=?", (insurer,)):
        notify(conn, [u["id"]], inc["id"], f"New claim reference {claim_ref} for incident {inc['ref']}", now=now)
    return dict(conn.execute("SELECT * FROM insurance_claims WHERE id=?", (cur.lastrowid,)).fetchone())


def update_claim(conn, user, claim_id, data, now=None):
    now = now or iso(utcnow())
    c = conn.execute("SELECT * FROM insurance_claims WHERE id=?", (claim_id,)).fetchone()
    if not c:
        raise ApiError("Claim not found", 404)
    c = dict(c)
    if user["role"] != "insurer" or (user.get("org_name") and user["org_name"] != c["insurer_name"]):
        raise ApiError("Only the named insurer can update this claim", 403)
    status = data.get("status")
    if status not in CLAIM_STATUSES[1:]:
        raise ApiError("Status must be under_review, approved or rejected", 422)
    notes = clean_str(data.get("notes"), "Notes", required=False, max_len=2000)
    conn.execute("""UPDATE insurance_claims SET status=?, notes=COALESCE(?, notes), reviewed_by=?, updated_at=?
                    WHERE id=?""", (status, notes, user["id"], now, claim_id))
    entry = audit.append(conn, action="CLAIM_STATUS_UPDATED", entity_type="insurance_claim", entity_id=c["claim_ref"],
                         incident_id=c["incident_id"], community_id=c["community_id"], actor=user, now=now,
                         payload={"claim_ref": c["claim_ref"], "status": status, "notes": notes})
    chain.record(conn, audit_entry=entry, event="CLAIM_STATUS_UPDATED", contract="InsuranceClaims",
                 function="updateClaimStatus", args=[c["claim_ref"], status, entry["hash"]],
                 incident_id=c["incident_id"], now=now)
    notify(conn, [r["id"] for r in conn.execute("SELECT id FROM users WHERE role='rwa_admin' AND community_id=?",
                                                (c["community_id"],))],
           c["incident_id"], f"Claim {c['claim_ref']} status: {status.replace('_', ' ')}", now=now)
    return dict(conn.execute("SELECT * FROM insurance_claims WHERE id=?", (claim_id,)).fetchone())


def create_vendor(conn, user, data, now=None):
    now = now or iso(utcnow())
    if user["role"] != "rwa_admin":
        raise ApiError("Only RWA admins can add vendors", 403)
    name = clean_str(data.get("name"), "Vendor name", min_len=3, max_len=120)
    cats = data.get("categories") or []
    if isinstance(cats, str):
        cats = [c.strip() for c in cats.split(",") if c.strip()]
    cats = [c for c in cats if c in CATEGORIES]
    if not cats:
        raise ApiError("Select at least one service category", 422, {"field": "categories"})
    contact = clean_str(data.get("contact_name"), "Contact person", required=False, max_len=100)
    phone = clean_str(data.get("phone"), "Phone", required=False, max_len=20)
    email = clean_str(data.get("email"), "Email", required=False, max_len=120)
    if email and not EMAIL_RE.match(email):
        raise ApiError("Invalid email", 422, {"field": "email"})
    n = conn.execute("SELECT COUNT(*) n FROM vendors").fetchone()["n"] + 1
    code = f"VND-{n:03d}"
    while conn.execute("SELECT 1 FROM vendors WHERE code=?", (code,)).fetchone():
        n += 1; code = f"VND-{n:03d}"
    cur = conn.execute("""INSERT INTO vendors (code, name, categories, contact_name, phone, email, active, created_at)
                          VALUES (?,?,?,?,?,?,1,?)""", (code, name, ",".join(cats), contact, phone, email, now))
    vid = cur.lastrowid
    conn.execute("INSERT INTO vendor_communities (vendor_id, community_id) VALUES (?,?)", (vid, user["community_id"]))
    login_pw = data.get("login_password")
    if login_pw:
        if not email:
            raise ApiError("Email is required to create a vendor login", 422, {"field": "email"})
        validate_password(login_pw)
        if conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise ApiError("A user with this email already exists", 409, {"field": "email"})
        conn.execute("""INSERT INTO users (name, email, password_hash, role, vendor_id, phone, created_at)
                        VALUES (?,?,?,?,?,?,?)""", (contact or name, email, hash_password(login_pw), "vendor", vid,
                                                    phone, now))
    entry = audit.append(conn, action="VENDOR_REGISTERED", entity_type="vendor", entity_id=code,
                         community_id=user["community_id"], actor=user, now=now,
                         payload={"code": code, "name": name, "categories": cats})
    chain.record(conn, audit_entry=entry, event="VENDOR_REGISTERED", contract="VendorRegistry", function="registerVendor",
                 args=[code, ",".join(cats)], now=now)
    return dict(conn.execute("SELECT * FROM vendors WHERE id=?", (vid,)).fetchone())


def update_vendor(conn, user, vendor_id, data, now=None):
    now = now or iso(utcnow())
    if user["role"] != "rwa_admin" or not conn.execute(
            "SELECT 1 FROM vendor_communities WHERE vendor_id=? AND community_id=?",
            (vendor_id, user["community_id"])).fetchone():
        raise ApiError("You can only edit vendors serving your community", 403)
    v = dict(conn.execute("SELECT * FROM vendors WHERE id=?", (vendor_id,)).fetchone())
    fields = {}
    if "categories" in data:
        cats = data["categories"]
        if isinstance(cats, str):
            cats = [c.strip() for c in cats.split(",") if c.strip()]
        cats = [c for c in cats if c in CATEGORIES]
        if not cats:
            raise ApiError("Select at least one service category", 422)
        fields["categories"] = ",".join(cats)
    for k, label in (("contact_name", "Contact"), ("phone", "Phone"), ("email", "Email"), ("name", "Name")):
        if k in data:
            fields[k] = clean_str(data[k], label, required=(k == "name"), max_len=120)
    if "active" in data:
        fields["active"] = 1 if str(data["active"]).lower() in ("1", "true", "yes", "on") else 0
    if not fields:
        return v
    conn.execute(f"UPDATE vendors SET {', '.join(f'{k}=?' for k in fields)} WHERE id=?", (*fields.values(), vendor_id))
    entry = audit.append(conn, action="VENDOR_UPDATED", entity_type="vendor", entity_id=v["code"],
                         community_id=user["community_id"], actor=user, now=now, payload=fields)
    if "categories" in fields or "active" in fields:
        nv = dict(conn.execute("SELECT * FROM vendors WHERE id=?", (vendor_id,)).fetchone())
        if "active" in fields:
            chain.record(conn, audit_entry=entry, event="VENDOR_STATUS", contract="VendorRegistry",
                         function="setVendorActive", args=[v["code"], bool(nv["active"])], now=now)
        else:
            chain.record(conn, audit_entry=entry, event="VENDOR_REGISTERED", contract="VendorRegistry",
                         function="registerVendor", args=[v["code"], nv["categories"]], now=now)
    return dict(conn.execute("SELECT * FROM vendors WHERE id=?", (vendor_id,)).fetchone())


def anchor_checkpoint(conn, user, now=None):
    now = now or iso(utcnow())
    report = audit.verify_chain(conn)
    if not report["valid"]:
        raise ApiError("Audit chain is broken; refusing to anchor a corrupted head", 409, report)
    last = conn.execute("SELECT seq, hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
    if not last:
        raise ApiError("Audit log is empty", 409)
    seq, head = last["seq"], last["hash"]
    entry = audit.append(conn, action="AUDIT_CHECKPOINT", entity_type="audit", entity_id=str(seq), actor=user, now=now,
                         payload={"anchored_seq": seq, "anchored_head_hash": head,
                                  "entries_verified": report["entries_checked"]})
    chain.record(conn, audit_entry=entry, event="AUDIT_CHECKPOINT", contract="AuditVault", function="anchorCheckpoint",
                 args=[seq, head], now=now)
    return {"anchored_seq": seq, "head_hash": head, "checkpoint_entry": entry["seq"],
            "network": chain.status()["network"]}
