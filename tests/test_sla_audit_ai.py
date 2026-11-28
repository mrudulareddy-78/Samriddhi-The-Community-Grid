"""SLA engine, audit hash chain tamper detection, AI module and analytics."""
import io
from datetime import timedelta

from PIL import Image

from conftest import act, make_image, report
from backend import audit
from backend.ai import classifier
from backend.db import WRITE_LOCK, connect
from backend.evidence import cid_v1_raw
from backend.sla import check_sla
from backend.utils import iso, parse_iso


def test_sla_breach_and_escalation_levels(client, h):
    inc = report(client, h("resident"), seed=201)
    d = act(client, h("admin"), inc["id"], "stamp", severity="high", sla_hours="2")
    deadline = parse_iso(d["sla_deadline"])
    c = connect()
    with WRITE_LOCK:
        check_sla(c, iso(deadline - timedelta(minutes=5)))
        c.commit()
        assert c.execute("SELECT sla_breached FROM incidents WHERE id=?", (inc["id"],)).fetchone()[0] == 0
        r = check_sla(c, iso(deadline + timedelta(minutes=30)))
        c.commit()
    row = dict(c.execute("SELECT * FROM incidents WHERE id=?", (inc["id"],)).fetchone())
    assert row["sla_breached"] == 1 and row["status"] == "ESCALATED" and row["escalation_level"] == 1
    assert c.execute("SELECT COUNT(*) FROM sla_breaches WHERE incident_id=?", (inc["id"],)).fetchone()[0] == 1
    with WRITE_LOCK:
        check_sla(c, iso(deadline + timedelta(hours=2, minutes=10)))   # one more full SLA period
        check_sla(c, iso(deadline + timedelta(hours=50)))              # capped at level 3
        c.commit()
    row = dict(c.execute("SELECT * FROM incidents WHERE id=?", (inc["id"],)).fetchone())
    assert row["escalation_level"] == 3
    assert c.execute("SELECT COUNT(*) FROM escalations WHERE incident_id=?", (inc["id"],)).fetchone()[0] == 3
    assert c.execute("SELECT COUNT(*) FROM sla_breaches WHERE incident_id=?", (inc["id"],)).fetchone()[0] == 1
    # escalated incident can still be assigned and worked
    vendor = next(v for v in client.get(f"/api/incidents/{inc['id']}", headers=h("admin")).get_json()["data"]
                  ["eligible_vendors"] if v["name"].startswith("AquaFix"))
    d = act(client, h("admin"), inc["id"], "assign", vendor_id=vendor["id"])
    assert d["status"] == "ASSIGNED"


def test_sla_policy_update_and_permissions(client, h):
    r = client.put("/api/sla/policies", json={"policies": {"low": 150, "critical": 3}}, headers=h("admin"))
    assert r.status_code == 200 and len(r.get_json()["data"]["changed"]) == 2
    pol = {p["severity"]: p["hours"] for p in client.get("/api/sla/policies", headers=h("admin")).get_json()["data"]}
    assert pol["low"] == 150 and pol["critical"] == 3
    assert client.put("/api/sla/policies", json={"policies": {"low": 0}}, headers=h("admin")).status_code == 422
    inc = report(client, h("resident"), seed=210)
    d = act(client, h("admin"), inc["id"], "stamp", severity="critical")
    assert d["sla_hours"] == 3
    client.put("/api/sla/policies", json={"policies": {"low": 168, "critical": 4}}, headers=h("admin"))


def test_audit_chain_detects_tampering(app):
    c = connect()
    assert audit.verify_chain(c)["valid"]
    victim = c.execute("SELECT id, seq, payload FROM audit_log ORDER BY seq LIMIT 1 OFFSET 20").fetchone()
    with WRITE_LOCK:
        c.execute("UPDATE audit_log SET payload=? WHERE id=?", (victim["payload"].replace("}", ',"x":1}', 1), victim["id"]))
        c.commit()
    rep = audit.verify_chain(c)
    assert not rep["valid"] and rep["broken_at_seq"] == victim["seq"] and "modified" in rep["problem"]
    with WRITE_LOCK:
        c.execute("UPDATE audit_log SET payload=? WHERE id=?", (victim["payload"], victim["id"]))
        c.commit()
    assert audit.verify_chain(c)["valid"]


def test_audit_chain_detects_deletion(app):
    c = connect()
    row = dict(c.execute("SELECT * FROM audit_log ORDER BY seq LIMIT 1 OFFSET 30").fetchone())
    with WRITE_LOCK:
        c.execute("PRAGMA foreign_keys=OFF")
        c.execute("DELETE FROM audit_log WHERE id=?", (row["id"],))
        c.commit()
    rep = audit.verify_chain(c)
    assert not rep["valid"] and rep["broken_at_seq"] == row["seq"] + 1
    with WRITE_LOCK:
        cols = ",".join(row)
        c.execute(f"INSERT INTO audit_log ({cols}) VALUES ({','.join('?' * len(row))})", tuple(row.values()))
        c.commit()
    assert audit.verify_chain(c)["valid"]


def test_cid_matches_known_ipfs_vector():
    # `echo -n "hello world" | ipfs add --cid-version 1 --raw-leaves` -> this CID (published IPFS docs example)
    assert cid_v1_raw(b"hello world") == "bafkreifzjut3te2nhyekklss27nh3k72ysco7y32koao5eei66wof36n5e"


def _img(color, size=(400, 300)):
    return Image.new("RGB", size, color)


def test_ai_fallback_text_classification_and_flags():
    r = classifier.analyze(title="Lift stuck", description="The lift is stuck between floors and the elevator door "
                           "does not open", selected_category="lift", images=[])
    assert r["method"] == "heuristic-fallback" and r["suggested_category"] == "lift"
    assert "NO_IMAGE" in [f["code"] for f in r["flags"]] and r["confidence"] <= 0.65
    r = classifier.analyze(title="Garbage everywhere", description="Garbage bins overflowing, trash and waste dumped",
                           selected_category="electrical", images=[("x.jpg", _img((10, 10, 10)), None, "a")])
    codes = [f["code"] for f in r["flags"]]
    assert r["suggested_category"] == "waste" and "TEXT_CATEGORY_MISMATCH" in codes and "BLANK_IMAGE" in codes
    assert r["needs_admin_attention"]
    r = classifier.analyze(title="Sparks from panel", description="sparking and burning smell, risk of fire",
                           selected_category="electrical", images=[])
    assert r["severity_suggestion"] == "critical"
    r = classifier.analyze(title="Location words", description="water seeping from ceiling near the lift lobby",
                           selected_category="water_leakage", images=[])
    assert r["suggested_category"] == "water_leakage"


def test_ai_preview_endpoint_and_duplicate_detection(client, h):
    first = report(client, h("resident"), seed=301)
    buf = make_image(seed=301)  # identical bytes to the image just reported
    r = client.post("/api/ai/analyze", data={"title": "Pipe leak", "description": "water leaking from pipe",
                                              "category": "water_leakage", "files": (buf, "same.jpg")},
                    headers=h("resident"), content_type="multipart/form-data")
    res = r.get_json()["data"]
    assert r.status_code == 200 and res["method"] == "heuristic-fallback"
    assert any(f["code"] == "DUPLICATE_IMAGE" and first["ref"] in f["message"] for f in res["flags"])
    st = client.get("/api/ai/status", headers=h("admin")).get_json()["data"]
    assert st["configured_mode"] == "heuristic"


def test_dashboard_numbers_are_computed(client, h):
    d = client.get("/api/analytics/dashboard", headers=h("admin")).get_json()["data"]
    total = client.get("/api/incidents?page_size=1", headers=h("admin")).get_json()["total"]
    assert d["kpis"]["total"] == total
    assert sum(x["count"] for x in d["by_status"]) == total
    assert sum(x["count"] for x in d["by_category"]) == total
    f = client.get("/api/analytics/dashboard?severity=critical", headers=h("admin")).get_json()["data"]
    assert all(x["key"] == "critical" for x in f["by_severity"])
    pmc = client.get("/api/analytics/dashboard", headers=h("pmc")).get_json()["data"]
    assert {c["code"] for c in pmc["communities"]} == {"GM", "LV", "SE"}
    for v in pmc["vendors"]:
        if v["rating"] is not None:
            assert 0 <= v["rating"] <= 5
        assert v["completed"] <= v["assigned"]


def test_vendor_stats_match_assignments(client, h):
    v = client.get("/api/vendor/me", headers=h("liftcare")).get_json()["data"]
    c = connect()
    n = c.execute("SELECT COUNT(*) FROM vendor_assignments WHERE vendor_id=? AND status<>'superseded'",
                  (v["vendor_id"],)).fetchone()[0]
    assert v["assigned"] == n
    b = c.execute("SELECT COUNT(*) FROM sla_breaches WHERE vendor_id=?", (v["vendor_id"],)).fetchone()[0]
    assert v["sla_breaches"] == b


def test_csv_exports(client, h):
    for name, who in (("incidents", "admin"), ("vendors", "pmc"), ("sla", "admin"), ("compliance", "auditor"),
                      ("audit", "auditor")):
        r = client.get(f"/api/reports/{name}.csv", headers=h(who))
        assert r.status_code == 200 and r.mimetype == "text/csv" and len(r.data.decode().splitlines()) > 1
    assert client.get("/api/reports/audit.csv", headers=h("resident")).status_code == 403


def test_compliance_and_claims(client, h):
    recs = client.get("/api/compliance", headers=h("auditor")).get_json()
    assert recs["data"] and "does not certify" in recs["disclaimer"]
    doc = next(r for r in recs["data"] if r["status"] == "documented")
    r = client.post(f"/api/compliance/{doc['id']}/status", json={"status": "reviewed", "note": "ok"}, headers=h("auditor"))
    assert r.status_code == 200
    assert client.post(f"/api/compliance/{doc['id']}/status", json={"status": "reviewed"},
                       headers=h("resident")).status_code == 403
    eligible = client.get("/api/insurance/eligible", headers=h("admin")).get_json()["data"]
    target = next(e for e in eligible if not e["claim_ref"])
    r = client.post("/api/insurance/claims", json={"incident_id": target["id"], "insurer_name": "Shield General Insurance",
                                                   "amount_claimed": 1000}, headers=h("admin"))
    assert r.status_code == 201
    cid = r.get_json()["data"]["id"]
    assert client.post(f"/api/insurance/claims/{cid}/status", json={"status": "approved"},
                       headers=h("insurer")).status_code == 200
    claims = client.get("/api/insurance/claims", headers=h("insurer")).get_json()["data"]
    assert all(c["insurer_name"] == "Shield General Insurance" for c in claims)
