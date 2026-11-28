import io
import os
import sys
import tempfile
from pathlib import Path

import pytest

TMP = tempfile.mkdtemp(prefix="samriddhi_test_")
os.environ["SAMRIDDHI_DATA_DIR"] = TMP
os.environ["AI_MODE"] = "heuristic"          # CLIP weights are not available in CI
os.environ["BACKGROUND_WORKERS"] = "false"
os.environ.pop("POLYGON_RPC_URL", None)
os.environ.pop("PINATA_JWT", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw  # noqa: E402

from backend.app import create_app  # noqa: E402

PW = "Demo@123"


@pytest.fixture(scope="session")
def app():
    return create_app(start_background=False)


@pytest.fixture()
def client(app):
    return app.test_client()


def login(client, email, pw=PW):
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.get_json()
    return {"Authorization": "Bearer " + r.get_json()["data"]["token"]}


@pytest.fixture()
def h(client):
    cache = {}

    def get(role):
        emails = {"resident": "ananya.resident@samriddhi.demo", "resident_lv": "rahul.resident@samriddhi.demo",
                  "admin": "admin.greenmeadows@samriddhi.demo", "admin_lv": "admin.lakeview@samriddhi.demo",
                  "admin_pg": "admin.palmgrove@samriddhi.demo",
                  "pmc": "pmc@samriddhi.demo", "pmc2": "pmc.urbannest@samriddhi.demo",
                  "aquafix": "aquafix@samriddhi.demo", "liftcare": "liftcare@samriddhi.demo",
                  "voltsafe": "voltsafe@samriddhi.demo", "auditor": "auditor@samriddhi.demo",
                  "insurer": "insurer@samriddhi.demo"}
        if role not in cache:
            cache[role] = login(client, emails[role])
        return cache[role]
    return get


def make_image(color=(60, 110, 200), size=(640, 480), seed=0, fmt="JPEG"):
    import random
    rng = random.Random(seed)
    img = Image.new("RGB", size, (150, 150, 155))
    d = ImageDraw.Draw(img)
    for _ in range(40):
        x, y = rng.randint(0, size[0]), rng.randint(0, size[1])
        d.ellipse([x, y, x + rng.randint(5, 80), y + rng.randint(5, 40)], fill=color)
    for _ in range(10):
        x, y = rng.randint(0, size[0]), rng.randint(0, size[1])
        d.rectangle([x, y, x + 60, y + 60], fill=(rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255)))
    buf = io.BytesIO()
    img.save(buf, fmt)
    buf.seek(0)
    return buf


def report(client, headers, *, title="Water leakage from pipe in lobby", category="water_leakage",
           description="Water is leaking from the overhead pipe and dripping on the floor near the lobby.",
           location="A-block lobby", image=True, seed=1):
    data = {"title": title, "description": description, "category": category, "location": location}
    if image:
        data["files"] = (make_image(seed=seed), f"leak{seed}.jpg")
    r = client.post("/api/incidents", data=data, headers=headers, content_type="multipart/form-data")
    assert r.status_code == 201, r.get_json()
    return r.get_json()["data"]


def act(client, headers, iid, action, expect=200, files=None, **form):
    data = dict(form)
    if files:
        data["files"] = files
    r = client.post(f"/api/incidents/{iid}/actions/{action}", data=data, headers=headers,
                    content_type="multipart/form-data")
    assert r.status_code == expect, (action, r.status_code, r.get_json())
    return r.get_json().get("data")
