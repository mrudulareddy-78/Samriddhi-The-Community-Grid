"""Demonstrate tamper detection of the local audit hash chain (for viva / demo).

    python scripts/tamper_demo.py tamper     # silently edits one stored audit entry (backup kept)
    python scripts/tamper_demo.py restore    # puts the original entry back

After "tamper", open Audit Trail -> "Verify entire chain" as the auditor: verification fails at the
edited entry. After "restore", it passes again. Works while the server is running.
"""
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend.config import Config  # noqa: E402

BACKUP = Config.DATA_DIR / "tamper_backup.json"


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ("tamper", "restore"):
        sys.exit(__doc__)
    conn = sqlite3.connect(Config.DB_PATH)
    conn.row_factory = sqlite3.Row
    if sys.argv[1] == "tamper":
        if BACKUP.exists():
            sys.exit("Already tampered – run 'restore' first.")
        row = conn.execute("""SELECT id, seq, action, payload FROM audit_log WHERE action='INCIDENT_STAMPED'
                              ORDER BY seq LIMIT 1 OFFSET 3""").fetchone()
        BACKUP.write_text(json.dumps(dict(row)), encoding="utf-8")
        p = json.loads(row["payload"])
        p["severity"] = "low"   # e.g. someone quietly downgrades a stamped severity
        conn.execute("UPDATE audit_log SET payload=? WHERE id=?",
                     (json.dumps(p, sort_keys=True, separators=(",", ":"), ensure_ascii=False), row["id"]))
        conn.commit()
        print(f"Tampered audit entry #{row['seq']} ({row['action']}): severity changed to 'low'.")
        print("Now run 'Verify entire chain' in the Audit Trail page.")
    else:
        if not BACKUP.exists():
            sys.exit("Nothing to restore.")
        row = json.loads(BACKUP.read_text(encoding="utf-8"))
        conn.execute("UPDATE audit_log SET payload=? WHERE id=?", (row["payload"], row["id"]))
        conn.commit()
        BACKUP.unlink()
        print(f"Restored audit entry #{row['seq']}. Verification will pass again.")


if __name__ == "__main__":
    main()
