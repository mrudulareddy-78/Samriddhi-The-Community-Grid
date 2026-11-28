"""Smart contracts executed on an in-memory EVM (py-evm via eth-tester).

This verifies the Solidity contracts and the backend's chain integration code path
(queue -> sign/send -> receipt -> stored tx hash). It does NOT contact Polygon Amoy.
Skipped automatically when `web3[tester]` is not installed.
"""
import json

import pytest

web3 = pytest.importorskip("web3")
pytest.importorskip("eth_tester")

from web3 import EthereumTesterProvider, Web3  # noqa: E402

from conftest import act, report  # noqa: E402
from backend.blockchain import ChainClient, chain, deploy_all, to_bytes32  # noqa: E402
from backend.db import connect  # noqa: E402


@pytest.fixture(scope="module")
def evm():
    w3 = Web3(EthereumTesterProvider())
    acct = w3.eth.accounts[0]
    addrs = deploy_all(w3, acct, None, w3.eth.chain_id, log_fn=lambda *_: None)
    client = ChainClient(w3, acct, None, addrs, "local-evm-test", w3.eth.chain_id)
    chain.use_client(client)
    yield client
    chain.use_client(None)


def test_contracts_deploy_and_governed_access(evm):
    assert len(evm.addresses) == 7
    assert evm.call("IncidentRegistry", "owner", []) == evm.address
    other = evm.w3.eth.accounts[1]
    c = evm.contracts["AuditVault"]
    with pytest.raises(Exception):
        c.functions.anchorCheckpoint(1, b"\x01" * 32).transact({"from": other})   # not a writer


def test_workflow_events_are_mined(client, h, evm):
    inc = report(client, h("resident"), seed=901)
    d = act(client, h("admin"), inc["id"], "stamp", severity="high")
    vendor = next(v for v in d["eligible_vendors"] if v["name"].startswith("AquaFix"))
    act(client, h("admin"), inc["id"], "assign", vendor_id=vendor["id"])
    assert chain.process_queue(connect()) >= 2
    c = connect()
    recs = [dict(r) for r in c.execute("SELECT * FROM chain_records WHERE incident_id=? ORDER BY id", (inc["id"],))]
    assert [r["contract_name"] for r in recs] == ["IncidentRegistry", "VendorRegistry"]
    for r in recs:
        assert r["status"] == "confirmed" and r["tx_hash"].startswith("0x") and len(r["tx_hash"]) == 66
        assert r["network"] == "local-evm-test"
        rc = evm.w3.eth.get_transaction_receipt(r["tx_hash"])
        assert rc["status"] == 1
    assert evm.call("IncidentRegistry", "isStamped", [inc["ref"]]) is True
    onchain = evm.call("IncidentRegistry", "getIncident", [inc["ref"]])
    audit_hash = c.execute("SELECT hash FROM audit_log WHERE id=?", (recs[0]["audit_id"],)).fetchone()[0]
    assert onchain[4] == to_bytes32(audit_hash)          # lastAuditHash links chain record to local audit entry


def test_double_stamp_reverts_and_is_marked_failed(client, h, evm):
    c = connect()
    rec = c.execute("SELECT * FROM chain_records WHERE function_name='stampIncident' AND status='confirmed' "
                    "ORDER BY id DESC LIMIT 1").fetchone()
    c.execute("""INSERT INTO chain_records (audit_id, incident_id, event, contract_name, function_name, args, network,
                 status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
              (rec["audit_id"], rec["incident_id"], "TEST", "IncidentRegistry", "stampIncident", rec["args"],
               "local-evm-test", "queued", rec["created_at"], rec["created_at"]))
    c.commit()
    chain.process_queue(c)
    last = c.execute("SELECT status, error FROM chain_records ORDER BY id DESC LIMIT 1").fetchone()
    assert last["status"] == "failed" and "already stamped" in last["error"]


def test_audit_checkpoint_anchored_and_verified(client, h, evm):
    r = client.post("/api/audit/anchor", headers=h("auditor"))
    assert r.status_code == 200
    chain.process_queue(connect())
    v = client.get("/api/audit/verify", headers=h("auditor")).get_json()["data"]
    assert v["valid"] and v["last_checkpoint"]["status"] == "confirmed"
    assert v["last_checkpoint"]["onchain_verified"] is True
