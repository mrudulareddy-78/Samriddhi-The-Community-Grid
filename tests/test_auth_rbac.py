"""Authentication, password storage and role-based access control."""
from conftest import PW, login


def test_all_demo_accounts_login(client):
    accts = client.get("/api/auth/demo-accounts").get_json()["data"]
    assert len(accts) >= 10
    for a in accts:
        login(client, a["email"], a["password"])


def test_wrong_password_rejected(client):
    r = client.post("/api/auth/login", json={"email": "auditor@samriddhi.demo", "password": "wrong-pass1"})
    assert r.status_code == 401


def test_protected_routes_need_token(client):
    for url in ("/api/incidents", "/api/analytics/dashboard", "/api/audit/log", "/api/auth/me"):
        assert client.get(url).status_code == 401
    assert client.get("/api/incidents", headers={"Authorization": "Bearer forged.token"}).status_code == 401


def test_passwords_are_hashed(app):
    from backend.db import connect
    c = connect()
    for r in c.execute("SELECT password_hash FROM users"):
        assert r["password_hash"].startswith("pbkdf2:sha256:") and PW not in r["password_hash"]


def test_register_validation_and_success(client):
    comm = client.get("/api/communities/public").get_json()["data"][0]["id"]
    weak = client.post("/api/auth/register", json={"name": "Test User", "email": "t1@example.com", "password": "short",
                                                   "flat_no": "Z-1", "community_id": comm})
    assert weak.status_code == 422
    bad_email = client.post("/api/auth/register", json={"name": "Test User", "email": "nope", "password": "Passw0rd!",
                                                        "flat_no": "Z-1", "community_id": comm})
    assert bad_email.status_code == 422
    ok = client.post("/api/auth/register", json={"name": "Test User", "email": "t1@example.com", "password": "Passw0rd!",
                                                 "flat_no": "Z-1", "community_id": comm})
    assert ok.status_code == 201 and ok.get_json()["data"]["user"]["role"] == "resident"
    dup = client.post("/api/auth/register", json={"name": "Test User", "email": "T1@example.com", "password": "Passw0rd!",
                                                  "flat_no": "Z-1", "community_id": comm})
    assert dup.status_code == 409


def _incidents(client, headers):
    return client.get("/api/incidents?page_size=100", headers=headers).get_json()


def test_resident_sees_only_own(client, h):
    me = client.get("/api/auth/me", headers=h("resident")).get_json()["data"]
    data = _incidents(client, h("resident"))["data"]
    assert data and all(i["reporter_id"] == me["id"] for i in data)


def test_admin_scoped_to_own_community(client, h):
    me = client.get("/api/auth/me", headers=h("admin")).get_json()["data"]
    data = _incidents(client, h("admin"))
    assert all(i["community_id"] == me["community_id"] for i in data["data"])
    lv = _incidents(client, h("admin_lv"))["data"][0]
    assert client.get(f"/api/incidents/{lv['id']}", headers=h("admin")).status_code == 403
    assert client.post(f"/api/incidents/{lv['id']}/actions/comment", data={"comment": "hi"},
                       headers=h("admin")).status_code == 403


def test_pmc_federation_scope(client, h):
    codes = {i["community_code"] for i in _incidents(client, h("pmc"))["data"]}
    total = _incidents(client, h("pmc"))["total"]
    assert codes <= {"GM", "LV", "SE"} and total > 0
    codes2 = {i["community_code"] for i in _incidents(client, h("pmc2"))["data"]}
    assert codes2 == {"PG"}


def test_vendor_sees_only_assigned(client, h):
    me = client.get("/api/auth/me", headers=h("aquafix")).get_json()["data"]
    data = _incidents(client, h("aquafix"))["data"]
    assert data
    for i in data:
        d = client.get(f"/api/incidents/{i['id']}", headers=h("aquafix")).get_json()["data"]
        assert any(a["vendor_id"] == me["vendor_id"] for a in d["assignments"])
        assert "reporter_name" not in i


def test_insurer_sees_only_eligible(client, h):
    for i in _incidents(client, h("insurer"))["data"]:
        assert i["status"] in ("RESOLVED", "CLOSED") or i["category"]


def test_auditor_read_only(client, h):
    a = h("auditor")
    assert _incidents(client, a)["total"] >= 100
    iid = _incidents(client, a)["data"][0]["id"]
    r = client.post(f"/api/incidents/{iid}/actions/comment", data={"comment": "auditor note"}, headers=a)
    assert r.status_code == 403
    assert client.post("/api/incidents", data={}, headers=a).status_code == 403
    assert client.post("/api/vendors", json={}, headers=a).status_code == 403


def test_role_restricted_endpoints(client, h):
    assert client.get("/api/audit/log", headers=h("resident")).status_code == 403
    assert client.get("/api/vendors", headers=h("insurer")).status_code == 403
    assert client.put("/api/sla/policies", json={"policies": {"low": 100}}, headers=h("pmc")).status_code == 403
    assert client.post("/api/insurance/claims/1/status", json={"status": "approved"}, headers=h("admin")).status_code == 403
