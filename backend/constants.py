"""Domain constants: categories, statuses, severities, roles."""

ROLES = {
    "resident": ("Resident", "Reports and tracks incidents in their own community."),
    "rwa_admin": ("RWA Admin / Stamper", "Verifies (stamps), assigns, monitors and closes incidents for one community."),
    "pmc": ("PMC / Portfolio Manager", "Oversees multiple communities managed by the same PMC organisation."),
    "vendor": ("Vendor / Resolver", "Accepts assignments, updates progress and submits resolution evidence."),
    "auditor": ("Auditor", "Read-only access to records, histories, evidence and audit-chain integrity."),
    "insurer": ("Insurance Company", "Read-only access to eligible, resolved incidents and claim references."),
}

# key -> (label, default severity, compliance record type or None, insurable)
CATEGORIES = {
    "water_leakage":        ("Water Leakage & Plumbing",        "medium",   "infrastructure",     True),
    "waterlogging":         ("Waterlogging & Drainage",          "high",     "infrastructure",     True),
    "sewage":               ("Sewage Leak & Sanitation",         "high",     "infrastructure",     True),
    "lift":                 ("Lift Breakdown",                   "high",     "lift_maintenance",   True),
    "electrical":           ("Electrical Failure / Power Outage", "high",    "electrical_safety",  True),
    "fire_safety":          ("Fire Safety Concern",              "critical", "fire_safety",        True),
    "waste":                ("Waste Management",                 "medium",   None,                 False),
    "stray_animals":        ("Stray Animal Intrusion",           "medium",   None,                 False),
    "illegal_construction": ("Illegal Construction",             "medium",   "infrastructure",     False),
    "parking":              ("Parking Dispute",                  "low",      None,                 False),
    "noise":                ("Noise Complaint",                  "low",      None,                 False),
    "road_damage":          ("Road & Infrastructure Damage",     "medium",   "infrastructure",     True),
    "other":                ("Other Maintenance Issue",          "low",      None,                 False),
}

SEVERITIES = ["critical", "high", "medium", "low"]
DEFAULT_SLA_HOURS = {"critical": 4, "high": 24, "medium": 72, "low": 168}

# Status codes
REPORTED = "REPORTED"
AI_PENDING = "AI_VALIDATION_PENDING"
UNDER_REVIEW = "UNDER_REVIEW"
MORE_INFO = "MORE_INFO_REQUIRED"
VERIFIED = "VERIFIED"
REJECTED = "REJECTED"
ASSIGNED = "ASSIGNED"
ACCEPTED = "ACCEPTED"
IN_PROGRESS = "IN_PROGRESS"
RESOLVED = "RESOLVED"
CLOSED = "CLOSED"
ESCALATED = "ESCALATED"
REOPENED = "REOPENED"

STATUS_LABELS = {
    REPORTED: "Reported",
    AI_PENDING: "AI Validation Pending",
    UNDER_REVIEW: "Under Review",
    MORE_INFO: "More Information Required",
    VERIFIED: "Verified",
    REJECTED: "Rejected",
    ASSIGNED: "Assigned",
    ACCEPTED: "Accepted",
    IN_PROGRESS: "In Progress",
    RESOLVED: "Resolved",
    CLOSED: "Closed",
    ESCALATED: "Escalated",
    REOPENED: "Reopened",
}

REVIEW_STATES = {REPORTED, AI_PENDING, UNDER_REVIEW}
# States in which the SLA clock is running and the incident can breach
SLA_ACTIVE_STATES = {VERIFIED, ASSIGNED, ACCEPTED, IN_PROGRESS, REOPENED, ESCALATED}
OPEN_STATES = REVIEW_STATES | {MORE_INFO} | SLA_ACTIVE_STATES | {RESOLVED}
TERMINAL_STATES = {CLOSED, REJECTED}

ALLOWED_UPLOAD_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".pdf"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def category_label(key):
    return CATEGORIES.get(key, (key,))[0]
