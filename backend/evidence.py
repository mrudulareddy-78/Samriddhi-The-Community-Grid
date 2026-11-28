"""Evidence storage: secure local file storage + content addressing + optional Pinata/IPFS pinning.

* Every file is stored locally under data/uploads with a random name (works offline).
* SHA-256 and a CIDv1 (raw codec, sha2-256 multihash, base32) are computed from the bytes.
  For files <= 256 KiB this equals the CID `ipfs add --cid-version 1 --raw-leaves` produces;
  for larger files IPFS chunks the file and the real IPFS CID differs. The UI labels the
  local value as "locally computed content ID – not pinned".
* If PINATA_JWT is configured, files are pinned to IPFS through Pinata in a background thread
  and the CID returned by Pinata is stored separately in `ipfs_cid`.
"""
import base64
import io
import json
import logging
import threading
import urllib.request
import uuid
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from .config import Config
from .constants import ALLOWED_UPLOAD_EXT, IMAGE_EXT
from .db import WRITE_LOCK, connect
from .utils import ApiError, iso, sha256_hex, utcnow

log = logging.getLogger("samriddhi.evidence")

# allow large phone photos, but guard against decompression bombs
Image.MAX_IMAGE_PIXELS = 60_000_000


def cid_v1_raw(data: bytes) -> str:
    import hashlib
    digest = hashlib.sha256(data).digest()
    raw = bytes([0x01, 0x55, 0x12, 0x20]) + digest
    return "b" + base64.b32encode(raw).decode("ascii").lower().rstrip("=")


def dhash(img: Image.Image, size=8) -> str:
    g = img.convert("L").resize((size + 1, size), Image.LANCZOS)
    px = list(g.tobytes())
    bits = 0
    for y in range(size):
        for x in range(size):
            left = px[y * (size + 1) + x]
            right = px[y * (size + 1) + x + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return f"{bits:016x}"


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def validate_upload(filename: str, data: bytes) -> tuple[str, str, Image.Image | None]:
    """Return (ext, mime, image_or_None). Raises ApiError on invalid uploads."""
    name = (filename or "").strip()
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXT:
        raise ApiError(f"File type '{ext or 'unknown'}' is not allowed. Allowed: "
                       + ", ".join(sorted(ALLOWED_UPLOAD_EXT)), 422)
    if len(data) == 0:
        raise ApiError(f"'{name}' is empty", 422)
    if len(data) > Config.MAX_UPLOAD_MB * 1024 * 1024:
        raise ApiError(f"'{name}' exceeds the {Config.MAX_UPLOAD_MB} MB limit", 413)
    if ext == ".pdf":
        if not data.startswith(b"%PDF"):
            raise ApiError(f"'{name}' is not a valid PDF", 422)
        return ext, "application/pdf", None
    try:
        probe = Image.open(io.BytesIO(data))
        probe.verify()  # structural check
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError):
        raise ApiError(f"'{name}' is not a valid image file", 422)
    fmt = (img.format or "").upper()
    mime = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp", "GIF": "image/gif"}.get(fmt)
    if not mime:
        raise ApiError(f"'{name}' has unsupported image format {fmt}", 422)
    return ext, mime, img


def read_files(files) -> list[dict]:
    """Read & validate werkzeug FileStorage objects. Returns prepared dicts (not yet stored)."""
    files = [f for f in files if f and f.filename]
    if len(files) > Config.MAX_FILES_PER_REQUEST:
        raise ApiError(f"At most {Config.MAX_FILES_PER_REQUEST} files per upload", 422)
    prepared = []
    for f in files:
        data = f.read(Config.MAX_UPLOAD_MB * 1024 * 1024 + 1)
        ext, mime, img = validate_upload(f.filename, data)
        prepared.append({"name": Path(f.filename).name[:200], "ext": ext, "mime": mime, "data": data,
                         "image": img})
    return prepared


def store(conn, *, incident_id: int, uploader_id: int, kind: str, prepared: dict, now=None) -> dict:
    """Persist one validated file and its evidence row (caller commits)."""
    Config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{prepared['ext']}"
    (Config.UPLOAD_DIR / stored_name).write_bytes(prepared["data"])
    data = prepared["data"]
    ph = dhash(prepared["image"]) if prepared.get("image") is not None else None
    status = "pinning" if Config.PINATA_JWT else "local-only"
    cur = conn.execute(
        """INSERT INTO evidence (incident_id, uploader_id, kind, original_name, stored_name, mime, size_bytes,
               sha256, phash, local_cid, ipfs_status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (incident_id, uploader_id, kind, prepared["name"], stored_name, prepared["mime"], len(data),
         sha256_hex(data), ph, cid_v1_raw(data), status, now or iso(utcnow())))
    if status == "pinning":
        pinner.wake()
    return dict(conn.execute("SELECT * FROM evidence WHERE id=?", (cur.lastrowid,)).fetchone())


def file_path(ev) -> Path:
    return Config.UPLOAD_DIR / ev["stored_name"]


def verify_file(ev) -> dict:
    p = file_path(ev)
    if not p.exists():
        return {"exists": False, "intact": False}
    data = p.read_bytes()
    actual = sha256_hex(data)
    return {"exists": True, "intact": actual == ev["sha256"], "stored_sha256": ev["sha256"],
            "recomputed_sha256": actual, "recomputed_local_cid": cid_v1_raw(data),
            "cid_matches": cid_v1_raw(data) == ev["local_cid"]}


def evidence_set_hash(conn, incident_id: int) -> str:
    shas = [r["sha256"] for r in conn.execute("SELECT sha256 FROM evidence WHERE incident_id=? ORDER BY id",
                                               (incident_id,))]
    return sha256_hex("|".join(shas)) if shas else "0" * 64


# --- optional Pinata pinning ------------------------------------------------
class Pinner:
    URL = "https://api.pinata.cloud/pinning/pinFileToIPFS"

    def __init__(self):
        self._ev = threading.Event()
        self._t = None

    def wake(self):
        self._ev.set()

    def start(self):
        if not Config.PINATA_JWT or self._t:
            return
        self._t = threading.Thread(target=self._loop, daemon=True, name="ipfs-pinner")
        self._t.start()

    def _loop(self):
        while True:
            try:
                self.process()
            except Exception:  # pragma: no cover
                log.exception("pinner error")
            self._ev.wait(30)
            self._ev.clear()

    def process(self):
        conn = connect()
        try:
            for ev in conn.execute("SELECT * FROM evidence WHERE ipfs_status='pinning' LIMIT 10").fetchall():
                try:
                    cid = self._pin(ev)
                    vals = ("pinned", cid, None)
                except Exception as e:
                    vals = ("failed", None, str(e)[:300])
                with WRITE_LOCK:
                    conn.execute("UPDATE evidence SET ipfs_status=?, ipfs_cid=?, ipfs_error=? WHERE id=?",
                                 (*vals, ev["id"]))
                    conn.commit()
        finally:
            conn.close()

    def _pin(self, ev) -> str:
        boundary = uuid.uuid4().hex
        data = file_path(ev).read_bytes()
        meta = json.dumps({"name": f"samriddhi-{ev['incident_id']}-{ev['original_name']}"})
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{ev['stored_name']}\"\r\n"
                f"Content-Type: {ev['mime']}\r\n\r\n").encode() + data + (
                f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"pinataMetadata\"\r\n\r\n{meta}"
                f"\r\n--{boundary}--\r\n").encode()
        req = urllib.request.Request(self.URL, data=body, method="POST", headers={
            "Authorization": f"Bearer {Config.PINATA_JWT}",
            "Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())["IpfsHash"]


pinner = Pinner()
