"""Dashboard analytics – every number is computed from incident records at request time.

Definitions (also shown in the UI / report):
* SLA compliance % = incidents resolved on or before their deadline
  / (incidents resolved with a deadline + SLA-active incidents already past deadline).
* Average resolution time = mean(resolved_at - created_at) over resolved/closed incidents.
* Vendor rating (0-5) = 5 x (0.60 x SLA compliance + 0.25 x (1 - reopen rate) + 0.15 x acceptance rate).
"""
from datetime import timedelta

from .auth import analytics_scope
from .constants import (CATEGORIES, CLOSED, IN_PROGRESS, MORE_INFO, REJECTED, RESOLVED, REVIEW_STATES,
                        SLA_ACTIVE_STATES, STATUS_LABELS, ESCALATED, category_label)
from .utils import ApiError, hours_between, iso, parse_iso, utcnow


def build_filters(user, args, alias="i"):
    pred, params = analytics_scope(user, alias)
    where = [pred]
    a = alias
    if args.get("date_from"):
        where.append(f"{a}.created_at >= ?"); params.append(_date(args["date_from"]) + "T00:00:00Z")
    if args.get("date_to"):
        where.append(f"{a}.created_at <= ?"); params.append(_date(args["date_to"]) + "T23:59:59Z")
    for key, col in (("community_id", "community_id"), ("vendor_id", "assigned_vendor_id")):
        if args.get(key):
            try:
                params.append(int(args[key]))
            except ValueError:
                raise ApiError(f"Invalid {key}", 422)
            where.append(f"{a}.{col} = ?")
    for key in ("category", "severity", "status"):
        if args.get(key):
            where.append(f"{a}.{key} = ?"); params.append(args[key])
    return " AND ".join(where), params


def _date(s):
    s = s.strip()[:10]
    if len(s) != 10 or s[4] != "-" or s[7] != "-":
        raise ApiError("Dates must be YYYY-MM-DD", 422)
    return s


def _fetch(conn, user, args):
    where, params = build_filters(user, args)
    return [dict(r) for r in conn.execute(f"""SELECT i.*, c.name community_name, c.code community_code
                                              FROM incidents i JOIN communities c ON c.id=i.community_id
                                              WHERE {where}""", params)]


def sla_outcome(inc, now):
    """'met' | 'missed' | 'overdue' | None (not yet decidable)"""
    if not inc["sla_deadline"]:
        return None
    if inc["resolved_at"]:
        return "met" if inc["resolved_at"] <= inc["sla_deadline"] and not inc["sla_breached"] else "missed"
    if inc["status"] in SLA_ACTIVE_STATES and inc["sla_deadline"] < now:
        return "overdue"
    return None


def compliance(rows, now):
    outs = [sla_outcome(r, now) for r in rows]
    met = outs.count("met")
    denom = met + outs.count("missed") + outs.count("overdue")
    return (round(100 * met / denom, 1) if denom else None), met, denom


def _avg(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 1) if xs else None


def dashboard(conn, user, args):
    now = iso(utcnow())
    rows = _fetch(conn, user, args)
    week_ago = iso(utcnow() - timedelta(days=7))
    st = lambda *s: sum(1 for r in rows if r["status"] in s)
    comp, met, denom = compliance(rows, now)
    kpis = {
        "total": len(rows),
        "new_last_7_days": sum(1 for r in rows if r["created_at"] >= week_ago),
        "pending_verification": st(*REVIEW_STATES, MORE_INFO),
        "verified": st("VERIFIED"),
        "assigned": st("ASSIGNED", "ACCEPTED"),
        "in_progress": st(IN_PROGRESS),
        "resolved": st(RESOLVED, CLOSED),
        "awaiting_approval": st(RESOLVED),
        "closed": st(CLOSED),
        "rejected": st(REJECTED),
        "escalated": st(ESCALATED),
        "reopened": st("REOPENED"),
        "overdue": sum(1 for r in rows if sla_outcome(r, now) == "overdue"),
        "critical_open": sum(1 for r in rows if r["severity"] == "critical" and r["status"] not in (CLOSED, REJECTED)),
        "ai_flagged_open": sum(1 for r in rows if r["ai_flagged"] and r["status"] in REVIEW_STATES),
        "sla_compliance_pct": comp, "sla_met": met, "sla_evaluated": denom,
        "avg_resolution_hours": _avg([hours_between(r["created_at"], r["resolved_at"]) for r in rows if r["resolved_at"]]),
    }

    def group(key, label_fn=lambda k: k):
        d = {}
        for r in rows:
            d[r[key]] = d.get(r[key], 0) + 1
        return [{"key": k, "label": label_fn(k), "count": v} for k, v in sorted(d.items(), key=lambda x: -x[1])]

    sev_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    by_sev = sorted(group("severity", str.title), key=lambda x: sev_order.get(x["key"], 9))

    # monthly trends – last 6 months (or the filtered range)
    months = _months(args)
    trend = []
    for m in months:
        created = [r for r in rows if r["created_at"][:7] == m]
        resolved = [r for r in rows if r["resolved_at"] and r["resolved_at"][:7] == m]
        c, _, d = compliance(resolved, now)
        trend.append({"month": m, "reported": len(created), "resolved": len(resolved),
                      "sla_compliance_pct": c, "sla_evaluated": d})

    comm = {}
    for r in rows:
        x = comm.setdefault(r["community_id"], {"community_id": r["community_id"], "name": r["community_name"],
                                                 "code": r["community_code"], "rows": []})
        x["rows"].append(r)
    communities = []
    for x in comm.values():
        rs = x.pop("rows")
        c, m_, d = compliance(rs, now)
        x.update({"total": len(rs), "open": sum(1 for r in rs if r["status"] not in (CLOSED, REJECTED)),
                  "overdue": sum(1 for r in rs if sla_outcome(r, now) == "overdue"),
                  "escalated": sum(1 for r in rs if r["escalation_level"] > 0),
                  "critical": sum(1 for r in rs if r["severity"] == "critical"),
                  "sla_compliance_pct": c,
                  "avg_resolution_hours": _avg([hours_between(r["created_at"], r["resolved_at"]) for r in rs
                                                if r["resolved_at"]])})
        communities.append(x)
    communities.sort(key=lambda x: x["name"])

    return {
        "generated_at": now, "kpis": kpis,
        "by_category": group("category", category_label),
        "by_severity": by_sev,
        "by_status": group("status", lambda k: STATUS_LABELS.get(k, k)),
        "monthly": trend,
        "communities": communities,
        "vendors": vendor_performance(conn, user, args) if user["role"] != "resident" else [],
        "definitions": {
            "sla_compliance": "Resolved on/before deadline ÷ (resolved with deadline + active incidents past deadline)",
            "avg_resolution": "Mean of (resolved_at − created_at) for resolved/closed incidents",
            "vendor_rating": "5 × (0.60×SLA compliance + 0.25×(1 − reopen rate) + 0.15×acceptance rate)",
        },
    }


def _months(args):
    end = parse_iso(_date(args["date_to"]) + "T00:00:00Z") if args.get("date_to") else utcnow()
    start = parse_iso(_date(args["date_from"]) + "T00:00:00Z") if args.get("date_from") else None
    out = []
    y, m = end.year, end.month
    for _ in range(24):
        out.append(f"{y:04d}-{m:02d}")
        if start and (y, m) <= (start.year, start.month):
            break
        if not start and len(out) == 6:
            break
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return list(reversed(out))


def vendor_performance(conn, user, args=None, vendor_id=None):
    """Per-vendor statistics computed from vendor_assignments + incidents + sla_breaches."""
    args = args or {}
    now = iso(utcnow())
    role = user["role"]
    q = "SELECT v.* FROM vendors v WHERE 1=1"
    params = []
    if role in ("rwa_admin", "resident"):
        q += " AND v.id IN (SELECT vendor_id FROM vendor_communities WHERE community_id=?)"
        params.append(user["community_id"])
    elif role == "pmc":
        q += (" AND v.id IN (SELECT vendor_id FROM vendor_communities vc JOIN communities c ON c.id=vc.community_id"
              " WHERE c.pmc_id=?)")
        params.append(user["pmc_id"])
    elif role == "vendor":
        q += " AND v.id=?"; params.append(user["vendor_id"])
    elif role == "insurer":
        return []
    if vendor_id:
        q += " AND v.id=?"; params.append(vendor_id)
    if args.get("vendor_id"):
        q += " AND v.id=?"; params.append(int(args["vendor_id"]))
    vendors = [dict(r) for r in conn.execute(q + " ORDER BY v.name", params)]

    # restrict the incidents counted to the viewer's communities
    comm_filter, cparams = "", []
    if role in ("rwa_admin",):
        comm_filter, cparams = " AND i.community_id=?", [user["community_id"]]
    elif role == "pmc":
        comm_filter, cparams = " AND i.community_id IN (SELECT id FROM communities WHERE pmc_id=?)", [user["pmc_id"]]
    if args.get("community_id"):
        comm_filter += " AND i.community_id=?"; cparams.append(int(args["community_id"]))

    out = []
    for v in vendors:
        asg = [dict(r) for r in conn.execute(
            f"""SELECT a.*, i.sla_deadline, i.reopen_count, i.status inc_status, i.ref, i.severity, i.sla_breached,
                       i.community_id
                FROM vendor_assignments a JOIN incidents i ON i.id=a.incident_id
                WHERE a.vendor_id=? AND a.status <> 'superseded' {comm_filter}""", [v["id"], *cparams])]
        breaches = conn.execute(f"""SELECT COUNT(*) n FROM sla_breaches b JOIN incidents i ON i.id=b.incident_id
                                    WHERE b.vendor_id=? {comm_filter}""", [v["id"], *cparams]).fetchone()["n"]
        responded = [a for a in asg if a["status"] in ("accepted", "declined", "completed")]
        accepted = [a for a in asg if a["status"] in ("accepted", "completed")]
        completed = [a for a in asg if a["status"] == "completed"]
        finished = [a for a in asg if a["completed_at"] and a["status"] in ("accepted", "completed")]
        pending = [a for a in asg if a["status"] in ("pending", "accepted") and not a["completed_at"]]
        met = sum(1 for a in finished if a["sla_deadline"] and a["completed_at"] <= a["sla_deadline"])
        missed = sum(1 for a in finished if a["sla_deadline"] and a["completed_at"] > a["sla_deadline"])
        overdue_open = sum(1 for a in pending if a["sla_deadline"] and a["sla_deadline"] < now)
        denom = met + missed + overdue_open
        sla = met / denom if denom else None
        reopen_rate = (sum(1 for a in finished if a["reopen_count"] > 0) / len(finished)) if finished else 0.0
        acc_rate = len(accepted) / len(responded) if responded else None
        rating = None
        if sla is not None and acc_rate is not None:
            rating = round(5 * (0.60 * sla + 0.25 * (1 - reopen_rate) + 0.15 * acc_rate), 2)
        comms = [dict(r) for r in conn.execute("""SELECT c.id, c.name, c.code FROM communities c
                   JOIN vendor_communities vc ON vc.community_id=c.id WHERE vc.vendor_id=?""", (v["id"],))]
        out.append({
            "vendor_id": v["id"], "code": v["code"], "name": v["name"], "active": bool(v["active"]),
            "categories": v["categories"].split(","), "contact_name": v["contact_name"], "phone": v["phone"],
            "email": v["email"], "communities": comms,
            "assigned": len(asg), "accepted": len(accepted), "declined": sum(1 for a in asg if a["status"] == "declined"),
            "completed": len(completed), "resolved_awaiting_approval": sum(1 for a in finished if a["status"] == "accepted"),
            "pending": len(pending),
            "avg_resolution_hours": _avg([hours_between(a["assigned_at"], a["completed_at"]) for a in finished]),
            "sla_met": met, "sla_evaluated": denom,
            "sla_compliance_pct": round(100 * sla, 1) if sla is not None else None,
            "sla_breaches": breaches, "overdue_open": overdue_open,
            "reopen_rate_pct": round(100 * reopen_rate, 1),
            "acceptance_rate_pct": round(100 * acc_rate, 1) if acc_rate is not None else None,
            "rating": rating,
            "repeated_breaches": breaches >= 2,
        })
    return out


def recurring_issues(conn, user, days=180):
    pred, params = analytics_scope(user)
    since = iso(utcnow() - timedelta(days=days))
    rows = conn.execute(f"""SELECT c.name community, c.code, i.community_id, i.category, i.location,
                               COUNT(*) n, MAX(i.created_at) last_seen, GROUP_CONCAT(i.ref, ', ') refs
                            FROM incidents i JOIN communities c ON c.id=i.community_id
                            WHERE {pred} AND i.created_at >= ? AND i.status <> 'REJECTED'
                            GROUP BY i.community_id, i.category, lower(i.location) HAVING n >= 2
                            ORDER BY n DESC, last_seen DESC LIMIT 30""", [*params, since]).fetchall()
    hot = [dict(r) | {"category_label": category_label(r["category"])} for r in rows]
    matrix_rows = conn.execute(f"""SELECT c.code, i.category, COUNT(*) n FROM incidents i
                                   JOIN communities c ON c.id=i.community_id
                                   WHERE {pred} AND i.created_at >= ? GROUP BY c.code, i.category""",
                               [*params, since]).fetchall()
    matrix = {}
    for r in matrix_rows:
        matrix.setdefault(r["code"], {})[r["category"]] = r["n"]
    return {"since": since, "hotspots": hot, "matrix": matrix,
            "categories": [{"key": k, "label": v[0]} for k, v in CATEGORIES.items()]}
