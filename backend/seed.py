"""Demonstration data.

The seed does NOT insert finished records directly. It replays scripted user actions
through the real workflow engine in chronological order with a simulated clock, and
runs the real SLA engine every 2 simulated hours. Histories, audit hash chain, SLA
breaches, escalations, vendor statistics and notifications are therefore produced by
the same code paths that a live user exercises.

All images are synthetic drawings generated with Pillow and labelled "SYNTHETIC DEMO IMAGE".
"""
import heapq
import io
import logging
import random
from datetime import timedelta

from PIL import Image, ImageDraw, ImageFilter

from . import audit, records
from .ai import classifier
from .auth import hash_password
from .blockchain import chain
from .config import Config
from .constants import CATEGORIES, ROLES
from .sla import check_sla, update_policies
from .utils import iso, utcnow
from .workflow import create_incident, perform_action

log = logging.getLogger("samriddhi.seed")
PASSWORD = "Demo@123"


# ------------------------------------------------------------ images --
def synth_image(category, rng, label, after=False):
    W, H = 640, 480
    img = Image.new("RGB", (W, H), (200, 200, 195))
    d = ImageDraw.Draw(img)
    j = lambda a, b: rng.randint(a, b)
    if after:
        base = {"road_damage": (120, 120, 118), "waste": (190, 190, 180)}.get(category, (226, 224, 216))
        img.paste(base, (0, 0, W, H))
        for _ in range(j(4, 9)):
            x, y = j(0, W), j(0, H)
            d.rectangle([x, y, x + j(40, 160), y + j(20, 90)], outline=(base[0] - 30,) * 3, width=2)
        d.text((20, 20), "AFTER REPAIR", fill=(20, 110, 40))
    elif category in ("water_leakage", "waterlogging"):
        img.paste((150, 155, 160), (0, 0, W, H))
        for _ in range(j(25, 60)):
            x, y = j(0, W), j(0, H)
            r = j(6, 40)
            d.ellipse([x, y, x + r * 2, y + r], fill=(j(40, 80), j(90, 140), j(170, 230)))
        for _ in range(j(5, 15)):
            x = j(0, W)
            d.line([x, 0, x + j(-30, 30), j(150, H)], fill=(60, 110, 200), width=j(2, 6))
    elif category == "sewage":
        img.paste((95, 85, 70), (0, 0, W, H))
        for _ in range(j(20, 50)):
            x, y = j(0, W), j(0, H)
            d.ellipse([x, y, x + j(20, 120), y + j(10, 60)], fill=(j(100, 140), j(75, 95), j(30, 50)))
        d.ellipse([W // 2 - 90, H // 2 - 40, W // 2 + 90, H // 2 + 40], outline=(40, 40, 40), width=8)
    elif category == "lift":
        img.paste((170, 172, 178), (0, 0, W, H))
        d.rectangle([150, 40, 318, 460], fill=(185, 188, 195), outline=(90, 90, 95), width=4)
        d.rectangle([322, 40, 490, 460], fill=(180, 183, 190), outline=(90, 90, 95), width=4)
        d.rectangle([230, 200, 410, 260], fill=(255, 230, 0))
        d.text((245, 222), "OUT OF ORDER", fill=(0, 0, 0))
    elif category in ("electrical", "fire_safety"):
        img.paste((35, 35, 40), (0, 0, W, H))
        d.rectangle([120, 60, 520, 420], fill=(70, 70, 75), outline=(140, 140, 140), width=5)
        for _ in range(j(10, 25)):
            d.line([j(130, 510), j(70, 410), j(130, 510), j(70, 410)],
                   fill=rng.choice([(200, 30, 30), (230, 200, 20), (20, 20, 20), (30, 90, 200)]), width=j(3, 7))
        for _ in range(j(3, 9)):
            x, y = j(140, 500), j(80, 400)
            col = (255, j(90, 170), 0) if category == "fire_safety" else (255, 240, 120)
            d.ellipse([x, y, x + j(15, 60), y + j(15, 60)], fill=col)
    elif category == "waste":
        img.paste((120, 125, 100), (0, 0, W, H))
        for _ in range(j(60, 120)):
            x, y = j(0, W), j(150, H)
            d.rectangle([x, y, x + j(10, 50), y + j(10, 40)],
                        fill=(j(30, 250), j(30, 250), j(30, 250)))
    elif category == "road_damage":
        img.paste((105, 105, 108), (0, 0, W, H))
        for _ in range(j(8, 18)):
            d.line([j(0, W), j(0, H), j(0, W), j(0, H)], fill=(60, 60, 60), width=j(1, 4))
        x, y = j(150, 350), j(150, 300)
        d.ellipse([x, y, x + j(120, 220), y + j(60, 120)], fill=(40, 38, 35))
    else:
        img.paste((j(150, 210), j(150, 210), j(150, 210)), (0, 0, W, H))
        for _ in range(j(10, 30)):
            x, y = j(0, W), j(0, H)
            d.rectangle([x, y, x + j(20, 120), y + j(20, 120)], fill=(j(0, 255), j(0, 255), j(0, 255)))
    # random clutter so that unrelated synthetic photos do not look like near-duplicates
    for _ in range(j(6, 14)):
        x, y = j(0, W), j(0, H - 40)
        s = j(30, 160)
        shade = j(0, 255)
        d.rectangle([x, y, x + s, y + j(20, 140)], fill=(shade, j(0, 255), 255 - shade))
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    d = ImageDraw.Draw(img)
    d.rectangle([0, H - 28, W, H], fill=(0, 0, 0))
    d.text((10, H - 22), f"SYNTHETIC DEMO IMAGE - {label}", fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    data = buf.getvalue()
    out = Image.open(io.BytesIO(data))
    out.load()
    return {"name": f"{label.lower().replace(' ', '_')}.jpg", "ext": ".jpg", "mime": "image/jpeg", "data": data,
            "image": out}


def clone_file(p):
    out = Image.open(io.BytesIO(p["data"]))
    out.load()
    return {**p, "image": out}


# ------------------------------------------------------------- master data
COMMUNITIES = [
    # code, name, city, address, blocks, units, pmc idx
    ("GM", "Green Meadows Residency", "Bengaluru", "Sarjapur Road, Bengaluru 560035", "A,B,C", 420, 0),
    ("LV", "Lakeview Heights", "Bengaluru", "Hebbal Ring Road, Bengaluru 560024", "T1,T2,T3", 610, 0),
    ("SE", "Sunrise Enclave", "Pune", "Baner–Pashan Link Road, Pune 411045", "East,West", 260, 0),
    ("PG", "Palm Grove Apartments", "Hyderabad", "Gachibowli, Hyderabad 500032", "P,Q", 180, 1),
]
PMCS = ["Samriddhi Estate Services Pvt. Ltd.", "UrbanNest Facility Management"]
SLA_OVERRIDES = {"LV": {"critical": 6, "high": 24, "medium": 48, "low": 120},
                 "PG": {"critical": 4, "high": 12, "medium": 72, "low": 168}}

# code, name, categories, communities, login email, contact, phone, quality (0 good .. 1 poor)
VENDORS = [
    ("VND-001", "AquaFix Plumbing Services", "water_leakage,waterlogging,sewage", "GM,LV,SE", "aquafix@samriddhi.demo",
     "Ramesh Gowda", "+91 98450 11001", 0.15),
    ("VND-002", "LiftCare Elevators", "lift", "GM,LV,SE,PG", "liftcare@samriddhi.demo", "Imran Sheikh",
     "+91 98450 11002", 0.55),
    ("VND-003", "VoltSafe Electricals", "electrical,fire_safety", "GM,LV", "voltsafe@samriddhi.demo", "Anil Kumar",
     "+91 98450 11003", 0.2),
    ("VND-004", "GreenBin Waste Solutions", "waste,stray_animals", "GM,LV,SE", "greenbin@samriddhi.demo",
     "Shalini Reddy", "+91 98450 11004", 0.35),
    ("VND-005", "BuildRight Civil Works", "road_damage,illegal_construction,other,waterlogging", "GM,SE,PG",
     "buildright@samriddhi.demo", "Mahesh Patil", "+91 98450 11005", 0.45),
    ("VND-006", "SecureNest Facility & Security", "parking,noise,stray_animals,other", "GM,LV,SE,PG",
     "securenest@samriddhi.demo", "Joseph D'Souza", "+91 98450 11006", 0.25),
    ("VND-007", "Deccan Fire & Safety", "fire_safety,electrical", "SE,PG", "deccanfire@samriddhi.demo",
     "Sameer Joshi", "+91 98450 11007", 0.3),
    ("VND-008", "HydroCare Hyderabad", "water_leakage,sewage,waterlogging", "PG", "hydrocare@samriddhi.demo",
     "Venkat Rao", "+91 98450 11008", 0.4),
    ("VND-009", "Spark Power Services", "electrical", "LV", "sparkpower@samriddhi.demo", "Deepak Nair",
     "+91 98450 11009", 0.6),
]

ADMINS = {"GM": ("Suresh Iyer", "admin.greenmeadows@samriddhi.demo"),
          "LV": ("Kavita Shah", "admin.lakeview@samriddhi.demo"),
          "SE": ("Prakash Deshpande", "admin.sunrise@samriddhi.demo"),
          "PG": ("Farah Khan", "admin.palmgrove@samriddhi.demo")}
RESIDENTS = {"GM": [("Ananya Rao", "ananya.resident@samriddhi.demo", "A-302"),
                    ("Vikram Singh", "vikram.resident@samriddhi.demo", "B-101"),
                    ("Lakshmi Narayan", "lakshmi.resident@samriddhi.demo", "C-504")],
             "LV": [("Rahul Menon", "rahul.resident@samriddhi.demo", "T2-1104"),
                    ("Neha Kapoor", "neha.resident@samriddhi.demo", "T1-803")],
             "SE": [("Omkar Kulkarni", "omkar.resident@samriddhi.demo", "W-12"),
                    ("Priya Patwardhan", "priya.resident@samriddhi.demo", "E-7")],
             "PG": [("Sana Ahmed", "sana.resident@samriddhi.demo", "P-401")]}

TEMPLATES = {
    "water_leakage": [("Water leakage from overhead pipe", "Water is dripping continuously from the overhead pipe near the {loc}. The floor is wet and slippery."),
                      ("Seepage in ceiling", "Damp patch and water seepage on the ceiling of {loc}, getting worse after the tank refill.")],
    "waterlogging": [("Waterlogging in basement parking", "After yesterday's rain the basement near {loc} is waterlogged; storm drain seems blocked."),
                     ("Stagnant rainwater near gate", "Rainwater stagnant at {loc} for two days, mosquitoes breeding.")],
    "sewage": [("Sewage overflow near manhole", "Foul smell and sewage overflowing from the manhole at {loc}."),
               ("Sewer line choked", "Sewer line choked near {loc}; dirty water backing up.")],
    "lift": [("Lift not working", "Lift in {loc} is not working since morning. Elderly residents cannot use stairs."),
             ("Lift door malfunction", "Lift door in {loc} opens and closes repeatedly, lift stops between floors.")],
    "electrical": [("Power outage in block", "No power in {loc} since 7 am; DG set did not switch on."),
                   ("Street light not working", "Street lights near {loc} are not working, area is dark at night.")],
    "fire_safety": [("Fire extinguisher expired", "Fire extinguisher at {loc} shows expiry date passed, pressure gauge in red."),
                    ("Fire exit blocked", "Fire exit door at {loc} is blocked by stored furniture.")],
    "waste": [("Garbage not collected", "Garbage bins at {loc} overflowing, waste not collected for two days."),
              ("Waste segregation not followed", "Mixed waste dumped near {loc}; dry and wet waste not segregated.")],
    "stray_animals": [("Stray dogs near play area", "Pack of stray dogs near {loc} chasing children in the evening."),
                      ("Monkeys entering flats", "Monkeys entering through balconies at {loc}.")],
    "illegal_construction": [("Unauthorised balcony extension", "Flat near {loc} is doing construction for a balcony extension without permission.")],
    "parking": [("Car parked in my slot", "Visitor car parked in allotted slot at {loc} for the whole day."),
                ("Vehicles blocking driveway", "Vehicles parked blocking the driveway at {loc}.")],
    "noise": [("Loud music late night", "Loud music and party noise from {loc} after 11 pm."),
              ("Drilling noise on Sunday", "Continuous drilling noise from renovation at {loc} on Sunday morning.")],
    "road_damage": [("Pothole on internal road", "Large pothole on the internal road near {loc}; two-wheelers skidding."),
                    ("Broken paver blocks", "Paver blocks broken near {loc}, tripping hazard.")],
    "other": [("Gym equipment broken", "Treadmill in the clubhouse gym near {loc} is broken."),
              ("Intercom not working", "Intercom from {loc} to security gate not working.")],
}
LOCS = {"GM": ["A-block lobby", "B-block basement", "C-block meter room", "main gate", "children's play area", "clubhouse",
               "A-block 3rd floor corridor", "STP area"],
        "LV": ["T1 lobby", "T2 basement parking", "T3 terrace", "swimming pool deck", "main gate", "T2 12th floor corridor"],
        "SE": ["East wing lobby", "West wing parking", "garden", "main gate", "clubhouse"],
        "PG": ["P-block lobby", "Q-block parking", "terrace garden", "main gate"]}
CAT_WEIGHTS = {"water_leakage": 14, "waterlogging": 7, "sewage": 6, "lift": 9, "electrical": 10, "fire_safety": 4,
               "waste": 9, "stray_animals": 4, "illegal_construction": 2, "parking": 6, "noise": 4,
               "road_damage": 6, "other": 3}


# --------------------------------------------------------------- engine --
class Sim:
    def __init__(self, conn, rng):
        self.conn, self.rng = conn, rng
        self.q = []
        self.n = 0
        self.ids = {}      # incident key -> id
        self.failed = set()

    def at(self, t, key, fn):
        heapq.heappush(self.q, (t, self.n, key, fn))
        self.n += 1

    def run(self, until, sla_every_hours=2, start=None):
        next_sla = start
        while self.q:
            t, _, key, fn = heapq.heappop(self.q)
            if t > until:
                continue
            while next_sla is not None and next_sla <= t:
                check_sla(self.conn, iso(next_sla))
                next_sla += timedelta(hours=sla_every_hours)
            if key in self.failed:
                continue
            try:
                fn(iso(t))
            except Exception as e:
                log.warning("seed step for %s skipped: %s", key, e)
                self.failed.add(key)
        while next_sla is not None and next_sla <= until:
            check_sla(self.conn, iso(next_sla))
            next_sla += timedelta(hours=sla_every_hours)


def seed(conn, now=None):
    rng = random.Random(2026)
    now_dt = (now or utcnow()).replace(second=0)
    t_origin = now_dt - timedelta(days=200)
    T = iso(t_origin)
    saved_mode = Config.AI_MODE
    Config.AI_MODE = "heuristic"  # fast, deterministic seeding; labelled heuristic-fallback in data
    try:
        _seed(conn, rng, now_dt, t_origin, T)
        conn.commit()
    finally:
        Config.AI_MODE = saved_mode
        classifier.clip_engine.status = "not loaded"


def _seed(conn, rng, now_dt, t_origin, T):
    for k, (label, desc) in ROLES.items():
        conn.execute("INSERT OR IGNORE INTO roles (name, label, description) VALUES (?,?,?)", (k, label, desc))
    pmc_ids = []
    for name in PMCS:
        pmc_ids.append(conn.execute("INSERT INTO pmc_orgs (name, contact, created_at) VALUES (?,?,?)",
                                    (name, "portfolio@" + name.split()[0].lower() + ".demo", T)).lastrowid)
    comm = {}
    for code, name, city, addr, blocks, units, p in COMMUNITIES:
        comm[code] = conn.execute("""INSERT INTO communities (code, name, city, address, blocks, units, pmc_id, contact_email,
                                     created_at) VALUES (?,?,?,?,?,?,?,?,?)""",
                                  (code, name, city, addr, blocks, units, pmc_ids[p], f"rwa.{code.lower()}@samriddhi.demo",
                                   T)).lastrowid
    pw = hash_password(PASSWORD)

    def add_user(name, email, role, **kw):
        cols = ["name", "email", "password_hash", "role", "created_at"] + list(kw)
        uid = conn.execute(f"INSERT INTO users ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                           (name, email, pw, role, T, *kw.values())).lastrowid
        return dict(conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone())

    admins = {c: add_user(n, e, "rwa_admin", community_id=comm[c], phone="+91 90000 0000" + str(i))
              for i, (c, (n, e)) in enumerate(ADMINS.items())}
    residents = {c: [add_user(n, e, "resident", community_id=comm[c], flat_no=f, phone=f"+91 9{rng.randint(100000000, 999999999)}")
                     for n, e, f in lst] for c, lst in RESIDENTS.items()}
    pmc_user = add_user("Arjun Malhotra", "pmc@samriddhi.demo", "pmc", pmc_id=pmc_ids[0])
    add_user("Rohini Varma", "pmc.urbannest@samriddhi.demo", "pmc", pmc_id=pmc_ids[1])
    auditor = add_user("Meera Krishnan", "auditor@samriddhi.demo", "auditor", org_name="Krishnan & Associates (Auditors)")
    insurer = add_user("Shield General Insurance – Claims Desk", "insurer@samriddhi.demo", "insurer",
                       org_name="Shield General Insurance")

    # SLA policies (audited + chain-recorded through the real service)
    for code, cid in comm.items():
        from .constants import DEFAULT_SLA_HOURS
        update_policies(conn, admins[code], cid, SLA_OVERRIDES.get(code, DEFAULT_SLA_HOURS), now=T)

    vendors = {}
    for code, name, cats, comms, email, contact, phone, quality in VENDORS:
        vid = conn.execute("""INSERT INTO vendors (code, name, categories, contact_name, phone, email, active, created_at)
                              VALUES (?,?,?,?,?,?,1,?)""", (code, name, cats, contact, phone, email, T)).lastrowid
        for c in comms.split(","):
            conn.execute("INSERT INTO vendor_communities (vendor_id, community_id) VALUES (?,?)", (vid, comm[c]))
        u = add_user(contact, email, "vendor", vendor_id=vid, phone=phone)
        e = audit.append(conn, action="VENDOR_REGISTERED", entity_type="vendor", entity_id=code, actor=None, now=T,
                         payload={"code": code, "name": name, "categories": cats.split(","), "communities": comms.split(",")})
        chain.record(conn, audit_entry=e, event="VENDOR_REGISTERED", contract="VendorRegistry",
                     function="registerVendor", args=[code, cats], now=T)
        vendors[code] = {"id": vid, "user": u, "cats": cats.split(","), "comms": comms.split(","), "q": quality}

    def vendor_for(ccode, cat, exclude=()):
        opts = [v for v in vendors.values() if ccode in v["comms"] and cat in v["cats"] and v["id"] not in exclude]
        if not opts:
            opts = [v for v in vendors.values() if ccode in v["comms"] and "other" in v["cats"] and v["id"] not in exclude]
        return rng.choice(opts) if opts else None

    sim = Sim(conn, rng)
    H = lambda h: timedelta(hours=h)
    cats, weights = zip(*CAT_WEIGHTS.items())

    def act(key, user, action, form=None, files=None):
        return lambda now: perform_action(conn, user, sim.ids[key], action, form or {}, files or [], now)

    def create(key, user, data, files):
        def fn(now):
            inc = create_incident(conn, user, data, files, now)
            sim.ids[key] = inc["id"]
        return fn

    # ---------------- bulk history (last ~180 days) -------------------
    per_comm = {"GM": 34, "LV": 28, "SE": 22, "PG": 16}
    for ccode, count in per_comm.items():
        for k in range(count):
            key = f"{ccode}-bulk-{k}"
            cat = rng.choices(cats, weights)[0]
            t0 = now_dt - timedelta(days=rng.uniform(8, 182), hours=rng.uniform(0, 12))
            res = rng.choice(residents[ccode])
            title, desc = rng.choice(TEMPLATES[cat])
            loc = rng.choice(LOCS[ccode])
            files = [synth_image(cat, rng, f"{ccode} {cat} {k}")] if rng.random() < 0.85 else []
            sim.at(t0, key, create(key, res, {"title": title, "description": desc.format(loc=loc), "location": loc,
                                              "category": cat}, files))
            adm = admins[ccode]
            t = t0 + H(rng.uniform(0.5, 10))
            r = rng.random()
            if r < 0.07:
                sim.at(t, key, act(key, adm, "reject", {"comment": rng.choice([
                    "Duplicate of an existing complaint already being handled.",
                    "This is a private flat matter outside RWA scope.",
                    "Photo does not show the reported problem; please re-submit with clear evidence."])}))
                continue
            if r < 0.13:
                sim.at(t, key, act(key, adm, "request_info", {"comment": "Please share a clear photo and exact location."}))
                t += H(rng.uniform(2, 20))
                sim.at(t, key, act(key, res, "provide_info", {"comment": f"Exact location: {loc}. Photo attached."},
                                   [synth_image(cat, rng, f"{ccode} {cat} {k} info")]))
                t += H(rng.uniform(0.5, 6))
            sev = CATEGORIES[cat][1]
            if rng.random() < 0.2:
                sev = rng.choice(["critical", "high", "medium", "low"])
            sim.at(t, key, act(key, adm, "stamp", {"severity": sev, "category": cat}))
            from .workflow import sla_hours_for
            sla_h = sla_hours_for(conn, comm[ccode], sev)
            t += H(rng.uniform(0.3, max(0.5, min(6, sla_h * 0.2))))
            v = vendor_for(ccode, cat)
            if not v:
                continue
            sim.at(t, key, act(key, adm, "assign", {"vendor_id": v["id"], "override_category": "1"}))
            if rng.random() < 0.08:
                t += H(rng.uniform(0.5, 3))
                sim.at(t, key, act(key, v["user"], "decline", {"comment": "Team unavailable this week due to another site emergency."}))
                v2 = vendor_for(ccode, cat, exclude=(v["id"],)) or v
                t += H(rng.uniform(0.5, 3))
                sim.at(t, key, act(key, adm, "assign", {"vendor_id": v2["id"], "override_category": "1"}))
                v = v2
            t_assign = t
            t += H(rng.uniform(0.2, 2))
            sim.at(t, key, act(key, v["user"], "accept"))
            late = rng.random() < (0.12 + 0.5 * v["q"])
            frac = rng.uniform(1.05, 2.6) if late else rng.uniform(0.15, 0.9)
            t_res = max(t_assign + H(sla_h * frac), t + H(0.4))
            t_prog = t + (t_res - t) * rng.uniform(0.2, 0.7)
            sim.at(t_prog, key, act(key, v["user"], "progress", {"comment": rng.choice([
                "Inspected the site, materials arranged.", "Work started; expected to finish shortly.",
                "Spare part ordered, temporary fix applied."])}))
            sim.at(t_res, key, act(key, v["user"], "resolve", {"comment": "Work completed and area cleaned up."},
                                   [synth_image(cat, rng, f"{ccode} {cat} {k} after", after=True)]))
            t_app = t_res + H(rng.uniform(1, 30))
            sim.at(t_app, key, act(key, adm, "approve"))
            if rng.random() < 0.06 + 0.1 * v["q"]:
                t_re = t_app + H(rng.uniform(12, 72))
                sim.at(t_re, key, act(key, res, "reopen", {"comment": "Problem has come back again, please re-check."}))
                t_re += H(rng.uniform(1, 6))
                sim.at(t_re, key, act(key, adm, "assign", {"vendor_id": v["id"], "override_category": "1"}))
                t_re += H(rng.uniform(0.5, 3))
                sim.at(t_re, key, act(key, v["user"], "accept"))
                t_re += H(sla_h * rng.uniform(0.2, 0.8))
                sim.at(t_re, key, act(key, v["user"], "resolve", {"comment": "Root cause fixed this time."},
                                      [synth_image(cat, rng, f"{ccode} {cat} {k} after2", after=True)]))
                sim.at(t_re + H(rng.uniform(2, 20)), key, act(key, adm, "approve"))

    # ---------------- story incidents for the live demo ----------------
    gm_adm, (ananya, vikram, lakshmi) = admins["GM"], residents["GM"]
    aqua, lift, volt = vendors["VND-001"], vendors["VND-002"], vendors["VND-003"]
    leak_img = synth_image("water_leakage", rng, "GM water leakage story")

    # S1 – complete lifecycle (closed) + claim + compliance review
    t = now_dt - timedelta(days=12, hours=3)
    sim.at(t, "S1", create("S1", ananya, {"title": "Water leakage from overhead pipe in A-block lobby",
                                          "description": "Water is dripping continuously from the overhead water pipe near "
                                                         "the A-block lift lobby. The floor is wet and slippery and the "
                                                         "false ceiling is getting damaged.",
                                          "location": "A-block lift lobby, ground floor", "category": "water_leakage"},
                               [leak_img]))
    sim.at(t + H(3), "S1", act("S1", gm_adm, "stamp", {"severity": "medium", "category": "water_leakage",
                                                         "comment": "Photo matches the description; verified on site by security."}))
    sim.at(t + H(4), "S1", act("S1", gm_adm, "assign", {"vendor_id": aqua["id"], "comment": "AquaFix is our plumbing AMC vendor."}))
    sim.at(t + H(5), "S1", act("S1", aqua["user"], "accept", {"comment": "Plumber will visit by 4 pm."}))
    sim.at(t + H(9), "S1", act("S1", aqua["user"], "progress", {"comment": "Corroded joint found on the 1.5\" GI line; "
                                                                           "line isolated, replacement started."},
                               [synth_image("water_leakage", rng, "GM S1 progress")]))
    sim.at(t + H(31), "S1", act("S1", aqua["user"], "resolve", {"comment": "Replaced 2 m of GI pipe with CPVC and new "
                                                                           "joint; pressure tested for 30 min, no leak."},
                                [synth_image("water_leakage", rng, "GM S1 after", after=True)]))
    sim.at(t + H(35), "S1", act("S1", gm_adm, "approve", {"comment": "Checked on site – dry. Closing."}))

    def s1_claim(now):
        c = records.create_claim(conn, gm_adm, {"incident_id": sim.ids["S1"], "insurer_name": "Shield General Insurance",
                                                "policy_number": "SGI-RWA-2026-00417", "amount_claimed": 18500,
                                                "notes": "False ceiling damage in lobby due to pipe leakage."}, now)
        sim.ids["S1-claim"] = c["id"]
    sim.at(t + H(60), "S1-claim", s1_claim)
    sim.at(t + H(80), "S1-claim", lambda now: records.update_claim(conn, insurer, sim.ids["S1-claim"],
                                                                   {"status": "under_review",
                                                                    "notes": "Surveyor assigned; evidence hashes verified."}, now))

    # S2 – fresh incident waiting in the verification queue (live stamping demo)
    sim.at(now_dt - H(1.5), "S2", create("S2", ananya, {
        "title": "Water seeping from ceiling near B-block lift lobby",
        "description": "Since this morning water is seeping through the ceiling near the B-block lift lobby on the "
                       "2nd floor. There is a puddle on the floor and the wall paint is peeling. Looks like a pipe leak.",
        "location": "B-block, 2nd floor lift lobby", "category": "water_leakage"},
        [synth_image("water_leakage", rng, "GM B-block seepage")]))

    # S3 – overdue + auto-escalated lift breakdown
    t = now_dt - H(52)
    sim.at(t, "S3", create("S3", vikram, {"title": "Lift in B-block stops between floors",
                                          "description": "The B-block lift stops between floors and the door opens and closes "
                                                         "repeatedly. Elderly residents are stuck using stairs.",
                                          "location": "B-block lift no. 2", "category": "lift"},
                           [synth_image("lift", rng, "GM B-block lift")]))
    sim.at(t + H(2), "S3", act("S3", gm_adm, "stamp", {"severity": "high", "category": "lift"}))
    sim.at(t + H(3), "S3", act("S3", gm_adm, "assign", {"vendor_id": lift["id"]}))
    sim.at(t + H(6), "S3", act("S3", lift["user"], "accept"))
    sim.at(t + H(14), "S3", act("S3", lift["user"], "progress", {"comment": "Door operator board faulty; spare part "
                                                                            "ordered from OEM, ETA 3 days."}))

    # S4 – critical electrical, assigned, vendor yet to respond, SLA at risk
    t = now_dt - H(3)
    sim.at(t, "S4", create("S4", lakshmi, {"title": "Sparking from main switchboard in C-block meter room",
                                           "description": "Sparks and burning smell from the main switchboard in the C-block "
                                                          "meter room. MCB keeps tripping. Risk of fire.",
                                           "location": "C-block meter room", "category": "electrical"},
                           [synth_image("electrical", rng, "GM C-block panel")]))
    sim.at(t + H(0.2), "S4", act("S4", gm_adm, "stamp", {"severity": "critical", "category": "electrical",
                                                           "comment": "Safety-critical: area cordoned off by security."}))
    sim.at(t + H(0.4), "S4", act("S4", gm_adm, "assign", {"vendor_id": volt["id"]}))

    # S5 – rejected
    t = now_dt - timedelta(days=5)
    sim.at(t, "S5", create("S5", vikram, {"title": "Neighbour's car parked in my slot",
                                          "description": "A car is parked in my allotted slot B-101 every night.",
                                          "location": "B-block basement slot B-101", "category": "parking"},
                           [synth_image("other", rng, "GM parking photo")]))
    sim.at(t + H(6), "S5", act("S5", gm_adm, "reject", {"comment": "Parking slot disputes between residents are handled by "
                                                                  "the parking committee, not as a maintenance incident. "
                                                                  "Please write to parking@greenmeadows."}))
    # S6 – more information required (no photo)
    t = now_dt - H(20)
    sim.at(t, "S6", create("S6", lakshmi, {"title": "Garbage not collected near C-block",
                                           "description": "Garbage bins are overflowing and waste has not been collected "
                                                          "for two days.", "location": "Near C-block", "category": "waste"}, []))
    sim.at(t + H(2), "S6", act("S6", gm_adm, "request_info", {"comment": "Please upload a photo and tell us the exact bin "
                                                                        "location (front or rear side of C-block)."}))
    # S7 – reopened pothole
    t = now_dt - timedelta(days=9)
    build = vendors["VND-005"]
    sim.at(t, "S7", create("S7", ananya, {"title": "Pothole at main gate entrance",
                                          "description": "A large pothole has formed right at the main gate entrance. "
                                                         "Two-wheelers are skidding.", "location": "Main gate",
                                          "category": "road_damage"}, [synth_image("road_damage", rng, "GM pothole")]))
    sim.at(t + H(4), "S7", act("S7", gm_adm, "stamp", {"severity": "medium"}))
    sim.at(t + H(5), "S7", act("S7", gm_adm, "assign", {"vendor_id": build["id"]}))
    sim.at(t + H(7), "S7", act("S7", build["user"], "accept"))
    sim.at(t + H(40), "S7", act("S7", build["user"], "resolve", {"comment": "Pothole filled with cold-mix asphalt."},
                                [synth_image("road_damage", rng, "GM pothole after", after=True)]))
    sim.at(t + H(44), "S7", act("S7", gm_adm, "approve"))
    sim.at(now_dt - H(22), "S7", act("S7", ananya, "reopen", {"comment": "The pothole reappeared after Sunday's rain – "
                                                                         "the patch has washed away."},
                                     [synth_image("road_damage", rng, "GM pothole again")]))
    # S8 – resolved, awaiting approval
    t = now_dt - H(30)
    sim.at(t, "S8", create("S8", vikram, {"title": "Sewage overflow near STP",
                                          "description": "Sewage overflowing from the manhole next to the STP, foul smell "
                                                         "across the garden.", "location": "STP area",
                                          "category": "sewage"}, [synth_image("sewage", rng, "GM STP manhole")]))
    sim.at(t + H(1), "S8", act("S8", gm_adm, "stamp", {"severity": "high"}))
    sim.at(t + H(1.5), "S8", act("S8", gm_adm, "assign", {"vendor_id": aqua["id"]}))
    sim.at(t + H(2), "S8", act("S8", aqua["user"], "accept"))
    sim.at(t + H(8), "S8", act("S8", aqua["user"], "progress", {"comment": "Jetting machine deployed."}))
    sim.at(t + H(14), "S8", act("S8", aqua["user"], "resolve", {"comment": "Line de-choked with jetting machine; manhole "
                                                                           "cleaned and disinfected."},
                                [synth_image("sewage", rng, "GM STP after", after=True)]))
    # S9 – re-used photo (duplicate flag) ; S10 – text/category mismatch flag
    sim.at(now_dt - H(5), "S9", create("S9", vikram, {"title": "Water leaking in B-block corridor",
                                                       "description": "Pipe is leaking and water is dripping on the floor.",
                                                       "location": "B-block 1st floor corridor",
                                                       "category": "water_leakage"}, [clone_file(leak_img)]))
    sim.at(now_dt - H(4), "S10", create("S10", lakshmi, {"title": "Huge garbage pile behind clubhouse",
                                                          "description": "Garbage and waste bags dumped behind the clubhouse, "
                                                                         "trash bins overflowing, stray dogs tearing the bags.",
                                                          "location": "Behind clubhouse", "category": "lift"},
                                         [synth_image("waste", rng, "GM clubhouse garbage")]))

    # Lakeview stories – vendor decline + reassignment; manual escalation
    lv_adm, (rahul, neha) = admins["LV"], residents["LV"]
    spark = vendors["VND-009"]
    t = now_dt - H(20)
    sim.at(t, "L1", create("L1", rahul, {"title": "Power outage in T2 – 11th to 14th floor",
                                         "description": "No power on floors 11 to 14 of T2 since 6 am; rising main suspected.",
                                         "location": "T2 electrical shaft", "category": "electrical"},
                           [synth_image("electrical", rng, "LV T2 shaft")]))
    sim.at(t + H(1), "L1", act("L1", lv_adm, "stamp", {"severity": "high"}))
    sim.at(t + H(1.5), "L1", act("L1", lv_adm, "assign", {"vendor_id": spark["id"]}))
    sim.at(t + H(3), "L1", act("L1", spark["user"], "decline", {"comment": "Our HT-licensed electrician is on leave; cannot "
                                                                           "attend rising-main faults this week."}))
    sim.at(t + H(4), "L1", act("L1", lv_adm, "assign", {"vendor_id": volt["id"]}))
    sim.at(t + H(5), "L1", act("L1", volt["user"], "accept"))
    sim.at(t + H(9), "L1", act("L1", volt["user"], "progress", {"comment": "Burnt busbar joint located at 12th floor; "
                                                                          "temporary supply restored, permanent fix in progress."}))
    t = now_dt - H(30)
    sim.at(t, "L2", create("L2", neha, {"title": "Fire exit on T1 7th floor blocked",
                                        "description": "The fire exit door on T1 7th floor is blocked by stored furniture "
                                                       "and cartons. This is a fire hazard.",
                                        "location": "T1 7th floor fire exit", "category": "fire_safety"},
                           [synth_image("fire_safety", rng, "LV fire exit")]))
    sim.at(t + H(1), "L2", act("L2", lv_adm, "stamp", {"severity": "critical"}))
    sim.at(t + H(1.3), "L2", act("L2", lv_adm, "assign", {"vendor_id": volt["id"], "override_category": "1"}))
    sim.at(t + H(2), "L2", act("L2", volt["user"], "accept"))
    sim.at(t + H(3), "L2", act("L2", lv_adm, "escalate", {"comment": "Flat owner refusing to remove items – escalating to "
                                                                    "PMC for management committee action."}))

    # compliance records & reviews (scheduled inside the simulated timeline)
    comp_ids = {}

    def comp(key, code, rtype, title, desc, status, due_days, when):
        def fn(now):
            comp_ids[key] = records.create_compliance(conn, admins[code], {
                "record_type": rtype, "title": title, "description": desc, "status": status,
                "due_date": (now_dt + timedelta(days=due_days)).strftime("%Y-%m-%d")}, now=now)["id"]
        sim.at(when, "C-" + key, fn)
    d20 = now_dt - timedelta(days=20)
    comp("fire", "GM", "fire_safety", "Annual fire extinguisher refill & pressure check – all blocks",
         "38 extinguishers refilled by Deccan Fire & Safety; certificates filed in RWA office.", "documented", 340, d20)
    comp("lift", "GM", "lift_maintenance", "Quarterly lift AMC inspection – A, B, C blocks",
         "OEM inspection report Q3; B-block lift 2 door operator flagged.", "documented", 75, d20 + H(1))
    comp("elec", "GM", "electrical_safety", "Electrical safety audit of main LT panel",
         "Third-party thermography audit to be scheduled.", "open", 12, d20 + H(2))
    comp("lvfire", "LV", "fire_safety", "Fire NOC renewal documentation", "Renewal file prepared for submission.",
         "open", 30, d20 + H(3))
    comp("sedrain", "SE", "infrastructure", "Monsoon preparedness – storm drain desilting", "Desilting done in May.",
         "documented", 200, d20 + H(4))
    sim.at(now_dt - timedelta(days=15), "C-fire-review", lambda now: records.update_compliance(
        conn, auditor, comp_ids["fire"], {"status": "reviewed", "note": "Certificates sighted; dates match vendor invoices."},
        now=now))

    def s1_comp_review(now):
        r = conn.execute("SELECT id FROM compliance_records WHERE incident_id=?", (sim.ids.get("S1"),)).fetchone()
        if r:
            records.update_compliance(conn, auditor, r["id"], {"status": "reviewed",
                                      "note": "Before/after evidence and SLA outcome verified against audit chain."}, now=now)
    sim.at(now_dt - timedelta(days=6), "C-s1-review", s1_comp_review)

    claim = {}

    def lv_claim(now):
        old = conn.execute("""SELECT id FROM incidents WHERE community_id=? AND status='CLOSED'
                              AND category IN ('waterlogging','water_leakage') ORDER BY created_at LIMIT 1""",
                           (comm["LV"],)).fetchone()
        if old:
            claim["lv"] = records.create_claim(conn, lv_adm, {
                "incident_id": old["id"], "insurer_name": "Shield General Insurance",
                "policy_number": "SGI-RWA-2026-00388", "amount_claimed": 42000,
                "notes": "Basement flooding damaged pump room equipment."}, now=now)["id"]
    sim.at(now_dt - timedelta(days=40), "CLM-lv", lv_claim)
    sim.at(now_dt - timedelta(days=30), "CLM-lv", lambda now: records.update_claim(
        conn, insurer, claim["lv"], {"status": "approved", "notes": "Approved for INR 36,500 after survey."}, now=now))
    sim.at(now_dt - H(1), "anchor", lambda now: records.anchor_checkpoint(conn, auditor, now=now))

    sim.run(until=now_dt, start=t_origin + timedelta(days=1))
    check_sla(conn, iso(now_dt))

    conn.execute("UPDATE notifications SET is_read=1 WHERE created_at < ?", (iso(now_dt - timedelta(days=2)),))
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('seeded_at', ?)", (iso(now_dt),))
    if sim.failed:
        log.warning("Seed: %d scripted incidents had a skipped step: %s", len(sim.failed), sorted(sim.failed)[:10])
    log.info("Seed complete: %s incidents", conn.execute("SELECT COUNT(*) n FROM incidents").fetchone()["n"])
