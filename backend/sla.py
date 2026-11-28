"""SLA engine: deadline monitoring, breach detection and automated escalation.

Rules (all computed from stored timestamps):
* SLA clock starts when the RWA stamps (verifies) the incident, or on reopen / first assignment
  if no deadline exists. deadline = start + policy_hours(community, severity).
* An incident in an SLA-active state whose deadline has passed is BREACHED once:
  an sla_breaches row is written and the incident is escalated to level 1.
* Every further full SLA period overdue raises the escalation level (max 3).
  Level >= 2 notifies the PMC.
"""
import math

from . import audit
from .blockchain import chain
from .constants import SEVERITIES, SLA_ACTIVE_STATES
from .utils import ApiError, hours_between, iso, utcnow
from .workflow import epoch, escalate, record_step, community


def check_sla(conn, now=None) -> dict:
    now = now or iso(utcnow())
    ph = ",".join("?" * len(SLA_ACTIVE_STATES))
    rows = conn.execute(f"""SELECT * FROM incidents WHERE status IN ({ph}) AND sla_deadline IS NOT NULL
                            AND sla_deadline < ? ORDER BY sla_deadline""", (*SLA_ACTIVE_STATES, now)).fetchall()
    breaches = escalations = 0
    for r in rows:
        inc = dict(r)
        overdue_h = hours_between(inc["sla_deadline"], now) or 0
        if not inc["sla_breached"]:
            conn.execute("""INSERT OR IGNORE INTO sla_breaches (incident_id, vendor_id, severity, deadline, detected_at,
                            status_at_breach) VALUES (?,?,?,?,?,?)""",
                         (inc["id"], inc["assigned_vendor_id"], inc["severity"], inc["sla_deadline"], now, inc["status"]))
            code = community(conn, inc["community_id"])["code"]
            record_step(conn, inc, actor=None, action="SLA_BREACHED",
                        comment=f"SLA deadline {inc['sla_deadline']} passed ({overdue_h:.1f}h overdue) "
                                f"while status was {inc['status']}",
                        payload={"deadline": inc["sla_deadline"], "severity": inc["severity"],
                                 "vendor_id": inc["assigned_vendor_id"], "overdue_hours": round(overdue_h, 2)},
                        updates={"sla_breached": 1}, now=now,
                        chain_spec=("SLAPolicy", "recordBreach", [inc["ref"], code, inc["severity"],
                                                                  epoch(inc["sla_deadline"]), "__AUDIT_HASH__"]))
            breaches += 1
        sla_h = inc["sla_hours"] or 24
        level = min(3, 1 + int(math.floor(overdue_h / sla_h)))
        if level > inc["escalation_level"]:
            escalate(conn, inc, level=level, trigger="sla_engine", now=now,
                     reason=f"SLA breached – {overdue_h:.1f}h past deadline ({inc['severity']} severity, {sla_h}h SLA)")
            escalations += 1
    return {"checked_at": now, "overdue_incidents": len(rows), "new_breaches": breaches,
            "new_escalations": escalations}


def update_policies(conn, user, community_id, policies: dict, now=None):
    now = now or iso(utcnow())
    if user["role"] != "rwa_admin" or user["community_id"] != community_id:
        raise ApiError("Only this community's RWA admin can change its SLA policy", 403)
    code = community(conn, community_id)["code"]
    changed = []
    for sev, hours in policies.items():
        if sev not in SEVERITIES:
            raise ApiError(f"Unknown severity '{sev}'", 422)
        try:
            hours = int(hours)
        except (TypeError, ValueError):
            raise ApiError(f"Hours for {sev} must be a whole number", 422)
        if not 1 <= hours <= 2160:
            raise ApiError(f"Hours for {sev} must be between 1 and 2160", 422)
        old = conn.execute("SELECT hours FROM sla_policies WHERE community_id=? AND severity=?",
                           (community_id, sev)).fetchone()
        if old and old["hours"] == hours:
            continue
        conn.execute("""INSERT INTO sla_policies (community_id, severity, hours, updated_by, updated_at) VALUES (?,?,?,?,?)
                        ON CONFLICT(community_id, severity) DO UPDATE SET hours=excluded.hours,
                        updated_by=excluded.updated_by, updated_at=excluded.updated_at""",
                     (community_id, sev, hours, user["id"], now))
        entry = audit.append(conn, action="SLA_POLICY_UPDATED", entity_type="sla_policy", entity_id=f"{code}:{sev}",
                             community_id=community_id, actor=user, now=now,
                             payload={"community": code, "severity": sev, "old_hours": old["hours"] if old else None,
                                      "new_hours": hours})
        chain.record(conn, audit_entry=entry, event="SLA_POLICY_UPDATED", contract="SLAPolicy", function="setPolicy",
                     args=[code, sev, hours, entry["hash"]], now=now)
        changed.append({"severity": sev, "hours": hours})
    return changed


def sla_state(inc, now=None, warn_fraction=0.25):
    """Derived SLA indicator for one incident: on_track | at_risk | overdue | met | missed | none."""
    if not inc.get("sla_deadline"):
        return {"state": "none", "remaining_hours": None}
    now = now or iso(utcnow())
    if inc.get("resolved_at") and inc["status"] in ("RESOLVED", "CLOSED"):
        return {"state": "met" if inc["resolved_at"] <= inc["sla_deadline"] else "missed", "remaining_hours": None}
    if inc["status"] in ("REJECTED",):
        return {"state": "none", "remaining_hours": None}
    rem = hours_between(now, inc["sla_deadline"])
    if rem < 0:
        return {"state": "overdue", "remaining_hours": round(rem, 2)}
    total = inc.get("sla_hours") or 24
    return {"state": "at_risk" if rem < total * warn_fraction else "on_track", "remaining_hours": round(rem, 2)}
