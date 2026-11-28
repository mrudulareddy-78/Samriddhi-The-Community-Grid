"""Local tamper-evident audit trail (SHA-256 hash chain).

Every governance action appends an entry whose hash covers the previous
entry's hash and the entry's own canonical content:

    hash_n = SHA256( prev_hash || canonical_json({seq, action, entity, ..., payload, created_at}) )

Editing, deleting or reordering any stored entry breaks the chain from that
point on, which `verify_chain` detects. This is a *local* mechanism. It is not
a blockchain, and the UI labels it as such. Selected entries can additionally
be anchored on Polygon Amoy (see blockchain.py) when it is configured.
"""
import json

from .utils import canonical_json, iso, sha256_hex, utcnow

GENESIS = "0" * 64


def _entry_material(e: dict) -> str:
    return canonical_json({
        "seq": e["seq"],
        "action": e["action"],
        "entity_type": e["entity_type"],
        "entity_id": e["entity_id"],
        "incident_id": e["incident_id"],
        "community_id": e["community_id"],
        "actor_id": e["actor_id"],
        "actor_label": e["actor_label"],
        "payload": e["payload"],
        "created_at": e["created_at"],
    })


def compute_hash(prev_hash: str, e: dict) -> str:
    return sha256_hex(prev_hash + _entry_material(e))


def append(conn, *, action, entity_type, entity_id=None, incident_id=None, community_id=None,
           actor=None, payload=None, now=None) -> dict:
    """Append an audit entry. Caller must hold db.WRITE_LOCK and commit."""
    last = conn.execute("SELECT seq, hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
    seq = (last["seq"] + 1) if last else 1
    prev_hash = last["hash"] if last else GENESIS
    entry = {
        "seq": seq,
        "action": action,
        "entity_type": entity_type,
        "entity_id": None if entity_id is None else str(entity_id),
        "incident_id": incident_id,
        "community_id": community_id,
        "actor_id": actor["id"] if actor else None,
        "actor_label": f'{actor["name"]} ({actor["role"]})' if actor else "System",
        "payload": canonical_json(payload or {}),
        "created_at": now or iso(utcnow()),
    }
    entry["prev_hash"] = prev_hash
    entry["hash"] = compute_hash(prev_hash, entry)
    cur = conn.execute(
        """INSERT INTO audit_log (seq, action, entity_type, entity_id, incident_id, community_id, actor_id,
               actor_label, payload, prev_hash, hash, created_at)
           VALUES (:seq,:action,:entity_type,:entity_id,:incident_id,:community_id,:actor_id,
               :actor_label,:payload,:prev_hash,:hash,:created_at)""", entry)
    entry["id"] = cur.lastrowid
    return entry


def verify_chain(conn) -> dict:
    """Recompute the whole chain. Returns a verification report."""
    prev = GENESIS
    count = 0
    expected_seq = 1
    for r in conn.execute("SELECT * FROM audit_log ORDER BY seq ASC"):
        e = dict(r)
        count += 1
        problem = None
        if e["seq"] != expected_seq:
            problem = f"sequence gap: expected #{expected_seq}, found #{e['seq']} (entry deleted or reordered)"
        elif e["prev_hash"] != prev:
            problem = "prev_hash does not match the previous entry's hash (chain link broken)"
        elif compute_hash(prev, e) != e["hash"]:
            problem = "stored hash does not match recomputed hash (entry content was modified)"
        if problem:
            return {"valid": False, "entries_checked": count, "broken_at_seq": e["seq"],
                    "broken_entry_id": e["id"], "problem": problem, "head_hash": None}
        prev = e["hash"]
        expected_seq += 1
    return {"valid": True, "entries_checked": count, "broken_at_seq": None, "problem": None,
            "head_hash": prev if count else GENESIS}


def verify_entry(conn, audit_id: int) -> dict:
    e = conn.execute("SELECT * FROM audit_log WHERE id=?", (audit_id,)).fetchone()
    if not e:
        return {"found": False}
    e = dict(e)
    prev = conn.execute("SELECT hash FROM audit_log WHERE seq=?", (e["seq"] - 1,)).fetchone()
    prev_hash = prev["hash"] if prev else GENESIS
    recomputed = compute_hash(e["prev_hash"], e)
    return {
        "found": True, "seq": e["seq"], "stored_hash": e["hash"], "recomputed_hash": recomputed,
        "content_intact": recomputed == e["hash"], "link_intact": prev_hash == e["prev_hash"],
        "payload": json.loads(e["payload"]),
    }
