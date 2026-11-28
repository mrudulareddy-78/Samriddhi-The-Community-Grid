"""Central configuration for Samriddhi.

Values come from environment variables or an optional `.env` file in the
project root. Nothing here is mandatory: the application runs fully in local
mode with zero external accounts.
"""
import os
import secrets
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Tiny .env loader (avoids an extra dependency). Existing env vars win."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(ROOT_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


class Config:
    DATA_DIR = Path(os.environ.get("SAMRIDDHI_DATA_DIR", ROOT_DIR / "data"))
    DB_PATH = Path(os.environ.get("SAMRIDDHI_DB", DATA_DIR / "samriddhi.db"))
    UPLOAD_DIR = Path(os.environ.get("SAMRIDDHI_UPLOADS", DATA_DIR / "uploads"))
    FRONTEND_DIR = ROOT_DIR / "frontend"
    CONTRACT_ARTIFACTS = ROOT_DIR / "blockchain" / "artifacts"
    DEPLOYMENT_FILE = Path(os.environ.get("CONTRACTS_DEPLOYMENT_FILE",
                                          ROOT_DIR / "blockchain" / "deployments" / "amoy.json"))

    HOST = os.environ.get("HOST", "127.0.0.1")
    PORT = int(os.environ.get("PORT", "5000"))
    DEMO_MODE = _bool("DEMO_MODE", True)  # exposes demo credential list on the login page

    TOKEN_MAX_AGE = int(os.environ.get("TOKEN_MAX_AGE_SECONDS", str(12 * 3600)))
    MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "10"))
    MAX_FILES_PER_REQUEST = 5

    # SLA engine
    SLA_CHECK_INTERVAL = int(os.environ.get("SLA_CHECK_INTERVAL_SECONDS", "60"))
    SLA_WARNING_FRACTION = 0.25  # "approaching deadline" when < 25% of SLA time is left

    # AI: auto = try CLIP, fall back to heuristic; clip = CLIP only; heuristic = never load CLIP
    AI_MODE = os.environ.get("AI_MODE", "auto").lower()
    CLIP_MODEL = os.environ.get("CLIP_MODEL", "openai/clip-vit-base-patch32")

    # Optional Polygon Amoy integration
    POLYGON_RPC_URL = os.environ.get("POLYGON_RPC_URL", "").strip()
    POLYGON_PRIVATE_KEY = os.environ.get("POLYGON_PRIVATE_KEY", "").strip()
    POLYGON_CHAIN_ID = int(os.environ.get("POLYGON_CHAIN_ID", "80002"))
    POLYGON_EXPLORER = os.environ.get("POLYGON_EXPLORER", "https://amoy.polygonscan.com")

    # Optional Pinata IPFS pinning
    PINATA_JWT = os.environ.get("PINATA_JWT", "").strip()
    IPFS_GATEWAY = os.environ.get("IPFS_GATEWAY", "https://gateway.pinata.cloud/ipfs")

    BACKGROUND_WORKERS = _bool("BACKGROUND_WORKERS", True)

    @classmethod
    def secret_key(cls) -> str:
        env = os.environ.get("SECRET_KEY")
        if env:
            return env
        cls.DATA_DIR.mkdir(parents=True, exist_ok=True)
        f = cls.DATA_DIR / "secret.key"
        if not f.exists():
            f.write_text(secrets.token_hex(32), encoding="utf-8")
        return f.read_text(encoding="utf-8").strip()
