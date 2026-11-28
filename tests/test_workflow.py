"""End-to-end incident lifecycle enforced by the backend state machine."""
from conftest import act, make_image, report
from backend.utils import hours_between


def test_full_lifecycle(client, h):
    inc = report(client, h("resident"), seed=101)
    assert inc["status"] == "UNDER_REVIEW"
    assert inc["ai_result"]["method"] == "heuristic-fallback"
    assert inc["ai_result"]["suggested_category"] == "water_leakage"
    actions = [x["action"] for x in inc["history"]]
    assert actions[:3] == ["INCIDENT_REPORTED", "AI_VALIDATION_STARTED", "AI_VALIDATED"]
    iid = inc["id"]

    # resident cannot stamp; vendor cannot accept before assignment
    act(client, h("resident"), iid, "stamp", expect=403)
    act(client, h("aquafix"), iid, "accept", expect=403)

    d = act(client, h("admin"), iid, "stamp", severity="medium", category="water_leakage", comment="Verified")
    assert d["status"] == "VERIFIED"
    assert abs(hours_between(d["verified_at"], d["sla_deadline"]) - 72) < 0.01   # GM default medium = 72h
    vendor = next(v for v in d["eligible_vendors"] if v["name"].startswith("AquaFix"))

    d = act(client, h("admin"), iid, "assign", vendor_id=vendor["id"])
    assert d["status"] == "ASSIGNED" and d["vendor_name"].startswith("AquaFix")
    act(client, h("liftcare"), iid, "accept", expect=403)          # not the assigned vendor
    d = act(client, h("aquafix"), iid, "accept")
    assert d["status"] == "ACCEPTED"
    d = act(client, h("aquafix"), iid, "progress", comment="Pipe joint replaced, testing.")
    assert d["status"] == "IN_PROGRESS"
    act(client, h("aquafix"), iid, "resolve", expect=422, comment="Done without photo")     # evidence mandatory
    d = act(client, h("aquafix"), iid, "resolve", comment="Fixed and pressure tested",
            files=(make_image(seed=102), "after.jpg"))
    assert d["status"] == "RESOLVED" and any(e["kind"] == "resolution" for e in d["evidence"])
    act(client, h("admin"), iid, "reopen", expect=200, comment="Admin reopens to test")      # admin may reopen
    d = act(client, h("admin"), iid, "assign", vendor_id=vendor["id"])
    act(client, h("aquafix"), iid, "accept")
    act(client, h("aquafix"), iid, "resolve", comment="Fixed again", files=(make_image(seed=103), "after2.jpg"))
    d = act(client, h("admin"), iid, "approve", comment="Looks good")
    assert d["status"] == "CLOSED" and d["closed_at"]
    act(client, h("admin"), iid, "approve", expect=409)                                     # invalid transition
    d = act(client, h("resident"), iid, "reopen", comment="Leak is back again")
    assert d["status"] == "REOPENED" and d["reopen_count"] == 2

    # every transition has a history row linked to an audit hash
    assert all(x["audit_hash"] and len(x["audit_hash"]) == 64 for x in d["history"])
    chain_rows = [x["chain"] for x in d["history"] if x["chain"]]
    assert chain_rows and all(c["network"] == "local-hash-chain" and c["tx_hash"] is None
                              and c["status"] == "local-only" for c in chain_rows)
    v = client.get("/api/audit/verify", headers=h("auditor")).get_json()["data"]
    assert v["valid"] is True


def test_reject_and_more_info(client, h):
    inc = report(client, h("resident"), title="Garbage near gate", category="waste",
                 description="Garbage bins overflowing near the gate for two days.", seed=110)
    act(client, h("admin"), inc["id"], "reject", expect=422, comment="")                   # reason required
    d = act(client, h("admin"), inc["id"], "request_info", comment="Please add exact bin location")
    assert d["status"] == "MORE_INFO_REQUIRED"
    d = act(client, h("resident"), inc["id"], "provide_info", comment="Rear side bin near C-block",
            files=(make_image(seed=111, color=(120, 90, 40)), "bin.jpg"))
    assert d["status"] == "UNDER_REVIEW"
    d = act(client, h("admin"), inc["id"], "reject", comment="Already handled under another complaint")
    assert d["status"] == "REJECTED"
    act(client, h("resident"), inc["id"], "reopen", expect=409, comment="trying to reopen rejected")


def test_vendor_decline_returns_to_verified(client, h):
    inc = report(client, h("resident"), seed=120)
    d = act(client, h("admin"), inc["id"], "stamp", severity="high")
    aqua = next(v for v in d["eligible_vendors"] if v["name"].startswith("AquaFix"))
    lift = next(v for v in d["eligible_vendors"] if v["name"].startswith("LiftCare"))
    act(client, h("admin"), inc["id"], "assign", expect=422, vendor_id=lift["id"])          # wrong category
    act(client, h("admin"), inc["id"], "assign", vendor_id=aqua["id"])
    act(client, h("aquafix"), inc["id"], "decline", expect=422, comment="")
    d = act(client, h("aquafix"), inc["id"], "decline", comment="No crew available today")
    assert d["status"] == "VERIFIED" and d["assigned_vendor_id"] is None
    assert d["assignments"][-1]["status"] == "declined"


def test_upload_validation(client, h):
    import io
    data = {"title": "Bad upload test", "description": "Testing an invalid upload file", "category": "other",
            "location": "Somewhere", "files": (io.BytesIO(b"MZ\x90\x00not-an-image"), "virus.exe")}
    r = client.post("/api/incidents", data=data, headers=h("resident"), content_type="multipart/form-data")
    assert r.status_code == 422
    data["files"] = (io.BytesIO(b"this is text pretending to be a jpeg"), "fake.jpg")
    r = client.post("/api/incidents", data=data, headers=h("resident"), content_type="multipart/form-data")
    assert r.status_code == 422
    r = client.post("/api/incidents", data={"title": "x", "description": "short", "category": "nope", "location": ""},
                    headers=h("resident"), content_type="multipart/form-data")
    assert r.status_code == 422


def test_evidence_access_and_integrity(client, h):
    inc = report(client, h("resident"), seed=130)
    ev = inc["evidence"][0]
    assert ev["local_cid"].startswith("bafkrei") and ev["ipfs_status"] == "local-only"
    assert client.get(ev["url"]).status_code == 200                   # signed link works
    assert client.get(ev["url"].split("?")[0] + "?t=forged").status_code == 403
    v = client.get(f"/api/evidence/{ev['id']}/verify", headers=h("admin")).get_json()["data"]
    assert v["intact"] and v["cid_matches"]
    assert client.get(f"/api/evidence/{ev['id']}/verify", headers=h("admin_lv")).status_code == 404
