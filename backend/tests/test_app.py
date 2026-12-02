import io
import json
import subprocess
import sys

import pytest
from docx import Document
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend import ai, db
from backend.main import app
from backend.models import Adaptation, Analysis, Candidate, Entry, Requirement, Resume, Settings, Wording


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    with TestClient(app) as client:
        yield client


def candidate():
    return Candidate(name="Тест Экспорта", headline="Разработчик", city="Москва", summary="Разработка приложений на Python.", skills=[Entry(id="skill-python", title="Python")], experience=[Entry(id="work-1", title="Разработчик", organization="Тестовая организация", start="2024", end="2025", description="Разработка приложений.")])


def requirement(status, kind="required", ids=None):
    return Requirement(text="Python", kind=kind, status=status, evidence_ids=ids or [], explanation="Основание из профиля")


def analysis(requirements):
    return Analysis(position="Разработчик", company="", responsibilities=[], requirements=requirements, experience_ids=["work-1"], project_ids=[], recommendations=[])


def adaptation(**kwargs):
    return Adaptation(headline="Разработчик Python", summary="Разработка приложений.", summary_evidence_ids=["work-1"], skill_ids=["skill-python"], experience_ids=["work-1"], project_ids=[], wordings=[], **kwargs)


def test_score_and_unknown_requirements():
    a = analysis([requirement("confirmed"), requirement("partial"), requirement("missing", "optional"), requirement("unassessable")])
    assert ai.score(a) == 60
    assert ai.score(analysis([requirement("unassessable")])) is None
    assert ai.score(analysis([])) is None
    ai.validate_analysis(a, candidate())
    assert a.requirements[0].status == "missing"


def test_ids_and_immutable_facts():
    c = candidate()
    a = adaptation()
    result = ai.assemble(c, a)
    assert result.experience == c.experience
    assert result.skills == c.skills
    assert c.headline == "Разработчик"
    a.skill_ids = ["invented"]
    with pytest.raises(HTTPException):
        ai.assemble(c, a)
    a = analysis([requirement("confirmed", ids=["invented"])])
    with pytest.raises(HTTPException):
        ai.validate_analysis(a, c)


def test_import_verifies_quotes():
    c = candidate()
    imported, warnings = ai.verified_import(c, "Тест Экспорта\nРазработчик\nМосква\nPython\n2024\n2025\nРазработка приложений.")
    assert imported.experience[0].organization == ""
    assert imported.skills[0].title == "Python"
    assert imported.skills[0].id != "skill-python"
    assert imported.summary == ""
    assert warnings


def test_manual_crud_export_and_independence(client):
    import fitz
    c = candidate().model_dump()
    assert client.put("/api/profile", json=c).status_code == 200
    r = client.post("/api/resumes", json=Resume(content=Candidate(**c)).model_dump()).json()
    c["name"] = "Изменённый профиль"
    client.put("/api/profile", json=c)
    assert client.get("/api/resumes/" + r["id"]).json()["content"]["name"] == "Тест Экспорта"
    copy = client.post("/api/resumes", json=r).json()
    assert copy["id"] != r["id"]
    r["title"] = "Проверка кириллицы"
    assert client.put("/api/resumes/" + r["id"], json=r).status_code == 200
    pdf = client.get(f"/api/resumes/{r['id']}/export/pdf")
    assert pdf.status_code == 200
    with fitz.open(stream=pdf.content, filetype="pdf") as doc:
        text = "".join(p.get_text() for p in doc)
        assert "Тест Экспорта" in text and "Москва" in text and "2024" in text
        assert abs(doc[0].rect.width - 595.28) < 1
    exported = client.get(f"/api/resumes/{r['id']}/export/docx")
    assert exported.status_code == 200
    text = "\n".join(p.text for p in Document(io.BytesIO(exported.content)).paragraphs)
    assert "Тест Экспорта" in text and "Python" in text
    assert client.delete("/api/resumes/" + r["id"]).status_code == 200
    assert client.get("/api/resumes/" + r["id"]).status_code == 404
    assert client.get("/api/resumes/" + copy["id"]).status_code == 200


def test_hidden_sections_in_export(client):
    r = Resume(content=candidate(), hidden=["skills"])
    data = client.post("/api/resumes", json=r.model_dump()).json()
    exported = client.get(f"/api/resumes/{data['id']}/export/docx")
    text = "\n".join(p.text for p in Document(io.BytesIO(exported.content)).paragraphs)
    assert "Навыки" not in text


def test_persistence_in_new_process(client):
    c = candidate().model_dump()
    client.put("/api/profile", json=c)
    script = "from pathlib import Path; import sys; from backend import db; db.DATA_DIR=Path(sys.argv[1]); print(db.get('profile','main')['name'])"
    result = subprocess.run([sys.executable, "-c", script, str(db.DATA_DIR)], capture_output=True, text=True, encoding="utf-8", env={**__import__('os').environ, "PYTHONIOENCODING": "utf-8"}, check=True)
    assert "Тест Экспорта" in result.stdout


def test_validation_and_local_access(client):
    assert client.put("/api/settings", json={"url": "https://example.com"}).status_code == 422
    assert client.put("/api/settings", json={"model": "test:cloud"}).status_code == 422
    assert client.post("/api/resumes", json={"order": ["summary"]}).status_code == 422
    c = candidate().model_dump()
    c["skills"].append(c["skills"][0])
    assert client.put("/api/profile", json=c).status_code == 422
    assert client.put("/api/profile", json={}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/health", headers={"Host": "evil.example"}).status_code == 403


def test_bad_uploads(client):
    for name, raw in [("a.exe", b"abc"), ("a.pdf", b"abc"), ("a.docx", b"abc"), ("a.txt", b"")]:
        assert client.post("/api/import", files={"file": (name, raw)}).status_code == 422
    assert client.post("/api/import", files={"file": ("a.txt", b"x" * (10 * 1024 * 1024 + 1))}).status_code == 413


def test_two_step_adaptation_and_history(client, monkeypatch):
    calls = []

    async def fake_generate(settings, schema, task, data):
        calls.append(schema)
        return analysis([requirement("confirmed", ids=["skill-python"])]) if schema is Analysis else adaptation()

    monkeypatch.setattr(ai, "generate", fake_generate)
    r = client.post("/api/resumes", json=Resume(content=candidate()).model_dump()).json()
    v = client.post("/api/analyze", json={"text": "Требуется Python-разработчик. Обязательное требование — Python.", "url": "https://example.invalid/vacancy", "resume_id": r["id"]}).json()
    assert calls == [Analysis]
    assert v["score"] == 100 and v["adaptation"] is None
    response = client.post(f"/api/vacancies/{v['id']}/adapt")
    assert response.status_code == 200
    v = response.json()
    assert calls == [Analysis, Adaptation]
    draft = v["adaptation"]["draft"]
    assert draft["content"]["experience"] == r["content"]["experience"]
    assert len(client.get("/api/resumes").json()) == 1
    new = client.post("/api/resumes", json=draft).json()
    assert new["id"] != r["id"] and new["vacancy_id"] == v["id"]
    assert client.get("/api/vacancies").json()[0]["adaptation"]
    changed = v["analysis"]
    changed["requirements"][0]["status"] = "partial"
    updated = client.put(f"/api/vacancies/{v['id']}/analysis", json=changed).json()
    assert updated["score"] == 50 and updated["adaptation"] is None
    assert client.delete(f"/api/vacancies/{v['id']}").status_code == 200
    assert client.get("/api/resumes/" + new["id"]).status_code == 200


def test_ollama_failure_keeps_manual_mode(client, monkeypatch):
    async def failure(*args, **kwargs):
        raise HTTPException(502, "Ollama недоступна")

    monkeypatch.setattr(ai, "request", failure)
    assert client.get("/api/ollama").status_code == 502
    r = client.post("/api/resumes", json=Resume(content=candidate()).model_dump()).json()
    assert client.get(f"/api/resumes/{r['id']}/export/pdf").status_code == 200


def test_generate_returns_reviewable_draft_instead_of_502(client, monkeypatch):
    async def propose(*args):
        a = adaptation()
        a.summary = "Разработчик Docker с ростом показателей на 97%."
        a.wordings = [Wording(id="work-1", text="Внедрил Kubernetes.")]
        return a

    monkeypatch.setattr(ai, "generate", propose)
    original = client.post("/api/resumes", json=Resume(content=candidate()).model_dump()).json()
    response = client.post("/api/generate", json={"resume_id": original["id"]})
    assert response.status_code == 200
    result = response.json()
    assert len(result["warnings"]) == 2
    assert result["draft"]["content"]["summary"] == "Разработчик Docker с ростом показателей на 97%."
    assert result["draft"]["content"]["headline"] == "Разработчик Python"
    assert result["suggestion"]["wordings"][0]["text"] == "Внедрил Kubernetes."
    assert result["original"] == original
    assert client.get("/api/resumes/" + original["id"]).json() == original
    assert len(client.get("/api/resumes").json()) == 1


def test_adapt_preserves_proposals_and_original_snapshot(client, monkeypatch):
    async def propose(settings, schema, task, data):
        if schema is Analysis:
            return analysis([requirement("confirmed", ids=["skill-python"])])
        result = adaptation()
        result.headline = "Разработчик Kubernetes"
        return result

    monkeypatch.setattr(ai, "generate", propose)
    original = client.post("/api/resumes", json=Resume(content=candidate()).model_dump()).json()
    vacancy = client.post("/api/analyze", json={"text": "Требуется разработчик Python для разработки приложений.", "resume_id": original["id"]}).json()
    response = client.post(f"/api/vacancies/{vacancy['id']}/adapt")
    assert response.status_code == 200
    result = response.json()["adaptation"]
    assert result["draft"]["content"]["headline"] == "Разработчик Kubernetes"
    assert result["original"] == original
    assert len(result["warnings"]) == 1
    assert client.get("/api/vacancies").json()[0]["adaptation"]["warnings"] == result["warnings"]
    assert len(client.get("/api/resumes").json()) == 1
