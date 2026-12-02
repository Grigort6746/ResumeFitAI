import json
from pathlib import Path
import runpy
import sqlite3
import sys

from fastapi.testclient import TestClient
import pytest
import uvicorn

from backend import network
from backend.main import app


def test_default_is_local_only(monkeypatch):
    monkeypatch.delenv("RESUMEFIT_SHARE_IP", raising=False)
    assert network.allowed_request("localhost:8000", "http://localhost:8000")
    assert not network.allowed_request("26.192.54.183:8000", "http://26.192.54.183:8000")


def test_only_explicit_vpn_address_and_origin_are_allowed(monkeypatch):
    monkeypatch.setenv("RESUMEFIT_SHARE_IP", "26.192.54.183")
    monkeypatch.setenv("RESUMEFIT_SHARE_PORT", "8000")
    with TestClient(app) as client:
        assert client.get("/api/health", headers={"host": "26.192.54.183:8000", "origin": "http://26.192.54.183:8000"}).status_code == 200
        assert client.get("/api/health", headers={"host": "26.192.54.183:8000", "origin": "http://26.192.54.183:9000"}).status_code == 403
        assert client.get("/api/health", headers={"host": "evil.example", "origin": "http://26.192.54.183:8000"}).status_code == 403
        assert client.get("/api/health", headers={"host": "26.192.54.183.evil:8000"}).status_code == 403


@pytest.mark.parametrize("address", ["0.0.0.0", "127.0.0.1", "evil.example", "224.0.0.1"])
def test_no_wildcard_binding(address, monkeypatch):
    monkeypatch.setenv("RESUMEFIT_SHARE_IP", address)
    with pytest.raises(ValueError):
        network.shared_address()


def test_share_instance_copies_only_settings(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[2]
    module = runpy.run_path(str(root / "scripts/share.py"))
    module["main"].__globals__["ROOT"] = tmp_path
    (tmp_path / "frontend/dist").mkdir(parents=True)
    (tmp_path / "frontend/dist/index.html").write_text("test")
    (tmp_path / "data").mkdir()
    source = tmp_path / "data/resumefit.sqlite3"
    with sqlite3.connect(source) as db:
        db.execute("CREATE TABLE records (kind TEXT, id TEXT, body TEXT, PRIMARY KEY(kind,id))")
        db.execute("INSERT INTO records VALUES ('profile','main',?)", (json.dumps({"name": "Private profile"}),))
        db.execute("INSERT INTO records VALUES ('settings','main',?)", (json.dumps({"model": "qwen3:4b"}),))
    monkeypatch.setattr(sys, "argv", ["share.py", "--ip", "26.192.54.183"])
    for key in ["RESUMEFIT_SHARE_IP", "RESUMEFIT_SHARE_PORT", "RESUMEFIT_DATA_DIR"]:
        monkeypatch.setenv(key, "")
    calls = []
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: calls.append(kwargs))
    module["main"]()
    with sqlite3.connect(tmp_path / "data/friend-test/resumefit.sqlite3") as db:
        rows = db.execute("SELECT kind,body FROM records").fetchall()
    assert len(rows) == 1 and rows[0][0] == "settings"
    assert json.loads(rows[0][1])["model"] == "qwen3:4b"
    assert calls == [{"host": "26.192.54.183", "port": 8000}]
