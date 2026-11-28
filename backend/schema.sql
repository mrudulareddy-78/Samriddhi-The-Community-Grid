-- Samriddhi – The Community Grid : SQLite schema
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS roles (
    name        TEXT PRIMARY KEY,
    label       TEXT NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pmc_orgs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    contact     TEXT,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS communities (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE CHECK (length(code) BETWEEN 2 AND 6),
    name        TEXT NOT NULL,
    city        TEXT NOT NULL,
    address     TEXT,
    blocks      TEXT,              -- comma separated tower/block names
    units       INTEGER DEFAULT 0,
    pmc_id      INTEGER REFERENCES pmc_orgs(id),
    contact_email TEXT,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vendors (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    code          TEXT NOT NULL UNIQUE,
    name          TEXT NOT NULL,
    categories    TEXT NOT NULL,   -- comma separated incident category keys
    contact_name  TEXT,
    phone         TEXT,
    email         TEXT,
    active        INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vendor_communities (
    vendor_id     INTEGER NOT NULL REFERENCES vendors(id) ON DELETE CASCADE,
    community_id  INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    PRIMARY KEY (vendor_id, community_id)
);

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL REFERENCES roles(name),
    community_id  INTEGER REFERENCES communities(id),
    pmc_id        INTEGER REFERENCES pmc_orgs(id),
    vendor_id     INTEGER REFERENCES vendors(id),
    org_name      TEXT,            -- insurer / audit firm name
    flat_no       TEXT,
    phone         TEXT,
    active        INTEGER NOT NULL DEFAULT 1,
    token_version INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL,
    last_login_at TEXT,
    CHECK (role <> 'resident'  OR community_id IS NOT NULL),
    CHECK (role <> 'rwa_admin' OR community_id IS NOT NULL),
    CHECK (role <> 'pmc'       OR pmc_id IS NOT NULL),
    CHECK (role <> 'vendor'    OR vendor_id IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS sla_policies (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    community_id  INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    severity      TEXT NOT NULL CHECK (severity IN ('critical','high','medium','low')),
    hours         INTEGER NOT NULL CHECK (hours BETWEEN 1 AND 2160),
    updated_by    INTEGER REFERENCES users(id),
    updated_at    TEXT NOT NULL,
    UNIQUE (community_id, severity)
);

CREATE TABLE IF NOT EXISTS incidents (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    ref               TEXT NOT NULL UNIQUE,
    community_id      INTEGER NOT NULL REFERENCES communities(id),
    reporter_id       INTEGER NOT NULL REFERENCES users(id),
    title             TEXT NOT NULL,
    description       TEXT NOT NULL,
    category          TEXT NOT NULL,
    reported_category TEXT NOT NULL,      -- category chosen by resident (kept even if admin changes it)
    location          TEXT NOT NULL,
    severity          TEXT NOT NULL CHECK (severity IN ('critical','high','medium','low')),
    status            TEXT NOT NULL,
    ai_method         TEXT,
    ai_category       TEXT,
    ai_confidence     REAL,
    ai_flagged        INTEGER NOT NULL DEFAULT 0,
    ai_result         TEXT,               -- full JSON result
    assigned_vendor_id INTEGER REFERENCES vendors(id),
    sla_hours         INTEGER,
    sla_started_at    TEXT,
    sla_deadline      TEXT,
    sla_breached      INTEGER NOT NULL DEFAULT 0,
    escalation_level  INTEGER NOT NULL DEFAULT 0,
    verified_by       INTEGER REFERENCES users(id),
    verified_at       TEXT,
    resolved_at       TEXT,
    closed_at         TEXT,
    reopen_count      INTEGER NOT NULL DEFAULT 0,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_incidents_comm ON incidents(community_id, status);
CREATE INDEX IF NOT EXISTS idx_incidents_reporter ON incidents(reporter_id);
CREATE INDEX IF NOT EXISTS idx_incidents_vendor ON incidents(assigned_vendor_id);

CREATE TABLE IF NOT EXISTS evidence (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id   INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    uploader_id   INTEGER NOT NULL REFERENCES users(id),
    kind          TEXT NOT NULL CHECK (kind IN ('report','info','progress','resolution','compliance','claim')),
    original_name TEXT NOT NULL,
    stored_name   TEXT NOT NULL UNIQUE,
    mime          TEXT NOT NULL,
    size_bytes    INTEGER NOT NULL,
    sha256        TEXT NOT NULL,
    phash         TEXT,                 -- perceptual hash (images) for duplicate detection
    local_cid     TEXT NOT NULL,        -- CIDv1 (raw, sha2-256) computed locally from bytes
    ipfs_cid      TEXT,                 -- CID returned by Pinata when pinned
    ipfs_status   TEXT NOT NULL DEFAULT 'local-only',  -- local-only | pinning | pinned | failed
    ipfs_error    TEXT,
    created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_evidence_incident ON evidence(incident_id);

CREATE TABLE IF NOT EXISTS incident_history (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id   INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    action        TEXT NOT NULL,
    from_status   TEXT,
    to_status     TEXT,
    actor_id      INTEGER REFERENCES users(id),     -- NULL = system (AI / SLA engine)
    actor_label   TEXT NOT NULL,
    comment       TEXT,
    evidence_ids  TEXT,                              -- JSON list
    audit_id      INTEGER REFERENCES audit_log(id),
    created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_history_incident ON incident_history(incident_id);

CREATE TABLE IF NOT EXISTS vendor_assignments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id   INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    vendor_id     INTEGER NOT NULL REFERENCES vendors(id),
    assigned_by   INTEGER NOT NULL REFERENCES users(id),
    status        TEXT NOT NULL CHECK (status IN ('pending','accepted','declined','completed','superseded')),
    reason        TEXT,
    assigned_at   TEXT NOT NULL,
    responded_at  TEXT,
    completed_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_assign_vendor ON vendor_assignments(vendor_id, status);

CREATE TABLE IF NOT EXISTS sla_breaches (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id   INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    vendor_id     INTEGER REFERENCES vendors(id),
    severity      TEXT NOT NULL,
    deadline      TEXT NOT NULL,
    detected_at   TEXT NOT NULL,
    status_at_breach TEXT NOT NULL,
    UNIQUE (incident_id, deadline)
);

CREATE TABLE IF NOT EXISTS escalations (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id   INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    level         INTEGER NOT NULL,
    reason        TEXT NOT NULL,
    trigger       TEXT NOT NULL CHECK (trigger IN ('sla_engine','manual')),
    actor_id      INTEGER REFERENCES users(id),
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    seq           INTEGER NOT NULL UNIQUE,
    action        TEXT NOT NULL,
    entity_type   TEXT NOT NULL,
    entity_id     TEXT,
    incident_id   INTEGER,
    community_id  INTEGER,
    actor_id      INTEGER,
    actor_label   TEXT NOT NULL,
    payload       TEXT NOT NULL,      -- canonical JSON
    prev_hash     TEXT NOT NULL,
    hash          TEXT NOT NULL,
    created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_incident ON audit_log(incident_id);

CREATE TABLE IF NOT EXISTS chain_records (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_id       INTEGER NOT NULL REFERENCES audit_log(id),
    incident_id    INTEGER,
    event          TEXT NOT NULL,
    contract_name  TEXT NOT NULL,
    function_name  TEXT NOT NULL,
    args           TEXT NOT NULL,     -- JSON
    network        TEXT NOT NULL,     -- 'local-hash-chain' | 'polygon-amoy' | other chain label
    contract_address TEXT,
    tx_hash        TEXT,
    block_number   INTEGER,
    status         TEXT NOT NULL,     -- local-only | queued | submitted | confirmed | failed
    error          TEXT,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS compliance_records (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    community_id  INTEGER NOT NULL REFERENCES communities(id),
    incident_id   INTEGER REFERENCES incidents(id),
    record_type   TEXT NOT NULL CHECK (record_type IN ('fire_safety','electrical_safety','lift_maintenance','infrastructure','other')),
    title         TEXT NOT NULL,
    description   TEXT,
    status        TEXT NOT NULL CHECK (status IN ('open','documented','reviewed')),
    due_date      TEXT,
    created_by    INTEGER REFERENCES users(id),
    reviewed_by   INTEGER REFERENCES users(id),
    review_note   TEXT,
    reviewed_at   TEXT,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS insurance_claims (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_ref     TEXT NOT NULL UNIQUE,
    incident_id   INTEGER NOT NULL REFERENCES incidents(id),
    community_id  INTEGER NOT NULL REFERENCES communities(id),
    insurer_name  TEXT NOT NULL,
    policy_number TEXT,
    amount_claimed REAL CHECK (amount_claimed IS NULL OR amount_claimed >= 0),
    status        TEXT NOT NULL CHECK (status IN ('submitted','under_review','approved','rejected')),
    notes         TEXT,
    created_by    INTEGER NOT NULL REFERENCES users(id),
    reviewed_by   INTEGER REFERENCES users(id),
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    incident_id   INTEGER REFERENCES incidents(id) ON DELETE CASCADE,
    message       TEXT NOT NULL,
    level         TEXT NOT NULL DEFAULT 'info',
    is_read       INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notif_user ON notifications(user_id, is_read);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
