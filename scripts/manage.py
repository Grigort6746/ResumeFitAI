"""Cross-platform setup and local launch. Uses only the Python standard library."""
import json
from contextlib import closing
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def command(args, cwd=ROOT):
    subprocess.run([str(a) for a in args], cwd=cwd, check=True)


def requirements():
    if sys.version_info < (3, 11):
        raise RuntimeError("Install Python 3.11 or newer: https://python.org/downloads/")
    for name in ["node", "npm"]:
        if not shutil.which(name):
            raise RuntimeError("Install Node.js 22 LTS (includes npm): https://nodejs.org/")
    version = subprocess.check_output([shutil.which("node"), "--version"], text=True).strip().lstrip("v")
    if int(version.split(".")[0]) < 20:
        raise RuntimeError("Node.js 20+ required; recommended: Node.js 22 LTS")


def check_ollama(offer=False):
    url, model = "http://127.0.0.1:11434", "qwen3.5:9b"
    database = ROOT / "data" / "resumefit.sqlite3"
    if database.exists():
        import sqlite3
        with closing(sqlite3.connect(database)) as db:
            row = db.execute("SELECT body FROM records WHERE kind='settings' AND id='main'").fetchone()
        if row:
            saved = json.loads(row[0])
            url, model = saved["url"], saved["model"]
    if not shutil.which("ollama"):
        print("Ollama is not installed. Manual editing/export will work. Install: https://ollama.com/download")
        return
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url + "/api/tags", timeout=5) as response:
            models = [m["name"] for m in json.load(response)["models"]]
        if model in models or model + ":latest" in models:
            print("Ollama ready:", model)
            return
        print("Selected model is not installed:", model)
        print("To download, run: ollama pull " + model)
        if offer and sys.stdin.isatty() and input("Download now? [y/N]: ").strip().lower() in {"y", "yes"}:
            command([shutil.which("ollama"), "pull", model])
    except (OSError, urllib.error.URLError, ValueError):
        print("Ollama is not running. Start Ollama or run 'ollama serve'. Manual mode remains available.")


def install():
    requirements()
    if not PYTHON.exists():
        command([sys.executable, "-m", "venv", ROOT / ".venv"])
    command([PYTHON, "-m", "pip", "install", "-r", ROOT / "backend/requirements.txt"])
    npm = shutil.which("npm")
    command([npm, "ci" if (ROOT / "frontend/package-lock.json").exists() else "install"], ROOT / "frontend")
    command([npm, "run", "build"], ROOT / "frontend")
    check_ollama(offer=True)
    print("Setup complete. Start: python scripts/manage.py start")


def start():
    requirements()
    if not PYTHON.exists() or not (ROOT / "frontend/dist/index.html").exists():
        install()
    check_ollama()
    print("ResumeFit AI: http://127.0.0.1:8000 (Ctrl+C to stop)")
    # The application is served by a single process; no background services to clean up.
    command([PYTHON, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8000"])


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2 or sys.argv[1] not in {"install", "start", "test", "test-ai"}:
            raise RuntimeError("Usage: python scripts/manage.py install|start|test|test-ai")
        action = sys.argv[1]
        if action == "install":
            install()
        elif action == "start":
            start()
        elif action == "test":
            command([PYTHON, "-m", "pytest", "backend/tests", "-q"])
            command([shutil.which("npm") or "npm", "test"], ROOT / "frontend")
            command([shutil.which("npm") or "npm", "run", "build"], ROOT / "frontend")
        else:
            command([PYTHON, "scripts/check_api_ai.py"])
    except KeyboardInterrupt:
        pass
    except (RuntimeError, subprocess.CalledProcessError) as error:
        print("Error:", error, file=sys.stderr)
        sys.exit(1)
