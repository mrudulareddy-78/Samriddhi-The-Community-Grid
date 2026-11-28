"""Start Samriddhi – The Community Grid.

    python run.py                 start the server (auto-creates and seeds the database on first run)
    python run.py --reset         delete the database + uploads and re-seed demo data, then start
    python run.py --port 8000     use another port
"""
import argparse
import logging
import os
import shutil
import sys
import threading
import webbrowser

os.environ.setdefault("FLASK_SKIP_DOTENV", "1")  # Samriddhi loads .env itself (backend/config.py)

if sys.version_info < (3, 10):
    sys.exit("Samriddhi needs Python 3.10 or newer. You have " + sys.version.split()[0])

try:
    import flask  # noqa: F401
    import PIL  # noqa: F401
except ImportError:
    sys.exit("Dependencies are missing. Run:  pip install -r requirements.txt   (or double-click setup.bat)")

from backend.config import Config

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser(description="Samriddhi – The Community Grid")
    ap.add_argument("--reset", action="store_true", help="wipe data/ and reload the demo dataset")
    ap.add_argument("--port", type=int, default=Config.PORT)
    ap.add_argument("--host", default=Config.HOST)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    if args.reset:
        for p in (Config.DB_PATH, Config.DB_PATH.with_suffix(".db-wal"), Config.DB_PATH.with_suffix(".db-shm")):
            if p.exists():
                p.unlink()
        if Config.UPLOAD_DIR.exists():
            shutil.rmtree(Config.UPLOAD_DIR)
        print("Database and uploads cleared – demo data will be re-created.")

    from backend.app import create_app
    from backend.ai.classifier import ai_status
    from backend.blockchain import chain

    app = create_app(start_background=True)
    url = f"http://{'localhost' if args.host in ('127.0.0.1', '0.0.0.0') else args.host}:{args.port}"
    print("\n" + "=" * 68)
    print("  SAMRIDDHI – THE COMMUNITY GRID")
    print(f"  Open:        {url}")
    print(f"  Database:    {Config.DB_PATH}")
    print(f"  Blockchain:  {chain.status()['mode']} – {chain.reason}")
    print(f"  AI engine:   {ai_status()['active_engine']} (AI_MODE={Config.AI_MODE})")
    print("  Demo login:  see the login page (password Demo@123)")
    print("  Stop:        press Ctrl+C")
    print("=" * 68 + "\n")
    if not args.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    app.run(host=args.host, port=args.port, debug=False, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
