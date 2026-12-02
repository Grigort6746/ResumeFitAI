from io import BytesIO

from docx import Document
from fastapi.testclient import TestClient
import pytest

from backend import db
from backend.main import app
from backend.models import Candidate, Entry, Resume


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    with TestClient(app) as client:
        yield client


def test_profile_resume_copy_and_docx(client):
    profile = Candidate(name="Проверка экспорта", skills=[Entry(id="python", title="Python")])
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.put("/api/profile", json=profile.model_dump()).status_code == 200
    original = client.post("/api/resumes", json=Resume(content=profile).model_dump()).json()
    profile.name = "Изменение профиля"
    client.put("/api/profile", json=profile.model_dump())
    assert client.get("/api/resumes/" + original["id"]).json()["content"]["name"] == "Проверка экспорта"
    copied = client.post("/api/resumes", json={**original, "title": "Копия"}).json()
    assert copied["id"] != original["id"]
    copied["content"]["name"] = "Проверенная копия"
    assert client.put("/api/resumes/" + copied["id"], json=copied).status_code == 200
    response = client.get(f"/api/resumes/{copied['id']}/export/docx")
    assert response.status_code == 200
    document = Document(BytesIO(response.content))
    text = "\n".join(p.text for p in document.paragraphs)
    assert "Проверенная копия" in text and "Python" in text
    assert client.delete("/api/resumes/" + original["id"]).status_code == 200
    assert client.get("/api/resumes/" + original["id"]).status_code == 404
    assert len(client.get("/api/resumes").json()) == 1


def test_local_access_and_validation(client):
    assert client.put("/api/settings", json={"url": "http://example.com"}).status_code == 422
    assert client.put("/api/settings", json={"model": "qwen:cloud"}).status_code == 422
    assert client.put("/api/profile", json={}, headers={"Origin": "https://example.com"}).status_code == 403
    assert client.get("/api/profile", headers={"Host": "example.com"}).status_code == 403
    assert client.post("/api/resumes", json={"order": []}).status_code == 422


def test_hidden_sections_docx(client):
    content = Candidate(name="Проверка", skills=[Entry(title="Python")])
    resume = Resume(content=content, hidden=["skills"])
    saved = client.post("/api/resumes", json=resume.model_dump()).json()
    exported = client.get(f"/api/resumes/{saved['id']}/export/docx")
    text = "\n".join(p.text for p in Document(BytesIO(exported.content)).paragraphs)
    assert "Python" not in text and "Навыки" not in text


def test_readonly_database_returns_actionable_error(client, monkeypatch):
    client.put("/api/profile", json={"name": "Сохранённый профиль"})
    connect = db.sqlite3.connect

    def readonly_connect(path, timeout):
        return connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=timeout)

    with monkeypatch.context() as patch:
        patch.setattr(db.sqlite3, "connect", readonly_connect)
        response = client.post("/api/resumes", json={"title": "Проверка доступа"})
        assert response.status_code == 503
        assert "resumefit.sqlite3" in response.json()["detail"]
        assert "право изменения" in response.json()["detail"]
        assert client.get("/api/profile").json()["name"] == "Сохранённый профиль"
    assert client.post("/api/resumes", json={"title": "После восстановления доступа"}).status_code == 200
