"""Launch a VPN test instance with separate persistent data and local Ollama."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.models import Settings
from backend.network import shared_address


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ip", required=True)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    os.environ["RESUMEFIT_SHARE_IP"] = args.ip
    os.environ["RESUMEFIT_SHARE_PORT"] = str(args.port)
    ip, port = shared_address()
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise RuntimeError("Build the frontend first: cd frontend; npm run build")
    target = ROOT / "data/friend-test"
    target.mkdir(parents=True, exist_ok=True)
    os.environ["RESUMEFIT_DATA_DIR"] = str(target)
    # Copy only Ollama settings, never the user's profile or resume records.
    settings = Settings().model_dump()
    source = ROOT / "data/resumefit.sqlite3"
    if source.exists():
        with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            row = db.execute("SELECT body FROM records WHERE kind='settings' AND id='main'").fetchone()
            if row:
                settings = Settings.model_validate_json(row[0]).model_dump()
    with closing(sqlite3.connect(target / "resumefit.sqlite3")) as db:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS records (kind TEXT NOT NULL, id TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(kind,id))")
            db.execute("INSERT OR IGNORE INTO records VALUES ('settings','main',?)", (json.dumps(settings, ensure_ascii=False),))
    print(f"Friend test URL: http://{ip}:{port}", flush=True)
    print("Separate test data: data/friend-test. Everyone using this link shares the test workspace.", flush=True)
    import uvicorn
    uvicorn.run("backend.main:app", host=ip, port=port)


if __name__ == "__main__":
    main()
