import os
import asyncio
import subprocess
import sys

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from backend import ai, db
from backend.models import Adaptation, Analysis, Candidate, Entry, Requirement, Resume, Settings, Wording


def sample():
    return Candidate(name="Проверка", skills=[Entry(id="skill", title="Python")], experience=[Entry(id="work", title="Разработчик", organization="Компания", start="2024", description="Разработка приложения.")])


def test_weighted_score():
    def r(kind, status):
        return Requirement(text="Требование", kind=kind, status=status, evidence_ids=[], explanation="")
    a = Analysis(position="", company="", responsibilities=[], requirements=[r("required", "confirmed"), r("required", "partial"), r("optional", "missing"), r("required", "unassessable")], experience_ids=[], project_ids=[], recommendations=[])
    assert ai.score(a) == 60
    a.requirements = [r("optional", "unassessable")]
    assert ai.score(a) is None
    a.requirements = []
    assert ai.score(a) is None


def test_generation_context_excludes_gaps():
    req = Requirement(text="Docker", kind="optional", status="missing", evidence_ids=[], explanation="Нет сведений")
    a = Analysis(position="", company="", responsibilities=["Docker"], requirements=[req], experience_ids=[], project_ids=[], recommendations=["Изучить Docker"])
    assert "Docker" not in str(ai.adaptation_context(a))


def test_safe_assembly_and_unknown_ids():
    c = sample()
    a = Adaptation(headline="Разработчик Python", summary="Разработка приложения.", summary_evidence_ids=["work"], skill_ids=["skill"], experience_ids=["work"], project_ids=[], wordings=[])
    result = ai.assemble(c, a)
    assert result.experience == c.experience
    assert result.skills == c.skills
    assert result is not c
    result.experience[0].title = "Изменение"
    assert c.experience[0].title == "Разработчик"
    a.skill_ids.append("unknown")
    with pytest.raises(HTTPException):
        ai.assemble(c, a)


def test_model_schema_limits_ids_to_each_section():
    candidate = sample()
    data = {"candidate": candidate.model_dump()}
    analysis_schema = ai.response_schema(Analysis, data)
    assert analysis_schema["properties"]["experience_ids"]["items"]["enum"] == ["work"]
    assert analysis_schema["properties"]["project_ids"]["maxItems"] == 0
    assert set(analysis_schema["$defs"]["Requirement"]["properties"]["evidence_ids"]["items"]["enum"]) == {"skill", "work"}
    adaptation_schema = ai.response_schema(Adaptation, data)
    assert adaptation_schema["properties"]["skill_ids"]["items"]["enum"] == ["skill"]
    assert adaptation_schema["$defs"]["Wording"]["properties"]["id"]["enum"] == ["work"]
    empty = ai.response_schema(Adaptation, {"candidate": Candidate().model_dump()})
    assert empty["properties"]["summary_evidence_ids"]["maxItems"] == 0
    assert empty["properties"]["wordings"]["maxItems"] == 0
    assert "enum" not in Analysis.model_json_schema()["properties"]["experience_ids"]["items"]


def test_duplicate_references_are_deduplicated_without_losing_facts():
    c = sample()
    a = Adaptation(headline="", summary="", summary_evidence_ids=["work", "work"], skill_ids=["skill", "skill"], experience_ids=["work", "work"], project_ids=[], wordings=[Wording(id="work", text="Первая формулировка"), Wording(id="work", text="Другая формулировка")])
    result = ai.assemble(c, a)
    assert result.experience == c.experience and result.skills == c.skills
    assert a.skill_ids == ["skill"] and a.summary_evidence_ids == ["work"]
    assert len(a.wordings) == 1 and a.wordings[0].text == "Первая формулировка"
    analysis = Analysis(position="", company="", responsibilities=[], requirements=[Requirement(text="Python", kind="required", status="confirmed", evidence_ids=["skill", "skill"], explanation="")], experience_ids=["work", "work"], project_ids=[], recommendations=[])
    ai.validate_analysis(analysis, c)
    assert analysis.requirements[0].evidence_ids == ["skill"]
    assert analysis.experience_ids == ["work"] and ai.score(analysis) == 100


def test_wrong_section_reference_is_still_rejected():
    c = sample()
    a = Adaptation(headline="", summary="", summary_evidence_ids=[], skill_ids=["work"], experience_ids=[], project_ids=[], wordings=[])
    with pytest.raises(HTTPException):
        ai.assemble(c, a)


def test_generate_sends_bound_schema_to_ollama(monkeypatch):
    captured = {}

    async def fake_request(settings, method, path, **kwargs):
        if path == "/api/show":
            return {"capabilities": ["completion"]}
        captured.update(kwargs["json"])
        result = Analysis(position="", company="", responsibilities=[], requirements=[], experience_ids=[], project_ids=[], recommendations=[])
        return {"message": {"content": result.model_dump_json()}}

    monkeypatch.setattr(ai, "request", fake_request)
    asyncio.run(ai.generate(Settings(), Analysis, "Тест", {"candidate": sample().model_dump()}))
    assert captured["format"]["properties"]["experience_ids"]["items"]["enum"] == ["work"]
    assert '"enum": ["work"]' in captured["messages"][0]["content"]


def test_wording_guard():
    c = sample()
    a = Adaptation(headline="Разработчик Python", summary="Python.", summary_evidence_ids=["skill"], skill_ids=["skill"], experience_ids=["work"], project_ids=[], wordings=[])
    assert ai.wording_issues(a.summary, ai.factual_text(c.model_dump())) == []
    a.summary = "Знаю Docker."
    assert ai.wording_issues(a.summary, ai.factual_text(c.model_dump()))
    a.summary = "Повысил результат на 97%."
    assert ai.wording_issues(a.summary, ai.factual_text(c.model_dump()))


def test_prepare_keeps_all_suggestions_for_human_review():
    c = sample()
    c.headline = "Исходный заголовок"
    c.summary = "Исходное описание"
    original = c.model_dump()
    a = Adaptation(headline="Python-разработчик", summary="Повысил результат на 97% с Docker.", summary_evidence_ids=["work"], skill_ids=["skill"], experience_ids=["work"], project_ids=[], wordings=[Wording(id="work", text="Внедрил Kubernetes.")])
    content, warnings = ai.prepare_adaptation(c, a)
    assert content.headline == "Python-разработчик"
    assert content.summary == a.summary and content.summary != c.summary
    assert content.experience == c.experience
    assert a.summary_evidence_ids == ["work"] and len(a.wordings) == 1
    assert len(warnings) == 2
    assert c.model_dump() == original


def test_prepare_preserves_wording_and_warns_without_replacing_fields():
    c = sample()
    a = Adaptation(headline="Docker-разработчик", summary="Разработка приложений на Python.", summary_evidence_ids=["skill"], skill_ids=["skill"], experience_ids=["work"], project_ids=[], wordings=[Wording(id="work", text="Разработка приложений.")])
    content, warnings = ai.prepare_adaptation(c, a)
    assert content.headline == a.headline
    assert content.summary == a.summary
    assert len(a.wordings) == 1
    assert content.experience[0].description == c.experience[0].description
    assert len(warnings) == 1


def test_lexical_checks_normalize_numbers_and_keep_record_scope():
    assert not ai.wording_issues("Python. Значение 1.5", "Python, значение 1,50")
    assert ai.wording_issues("Увеличил результат на 50%", "Работа с приложением")
    c = sample()
    a = Adaptation(headline="", summary="", summary_evidence_ids=[], skill_ids=[], experience_ids=[], project_ids=[], wordings=[Wording(id="work", text="Разработка на Python.")])
    _, warnings = ai.prepare_adaptation(c, a)
    assert len(a.wordings) == 1 and warnings  # Advisory check; user decides whether to apply.


def test_import_strips_unsupported_fields():
    c, warnings = ai.verified_import(sample(), "Проверка\nPython\nРазработчик\n2024\nРазработка приложения.")
    assert c.experience[0].organization == ""
    assert c.skills[0].title == "Python"
    assert c.skills[0].id != "skill"
    assert warnings


def test_only_local_settings_and_unique_ids():
    for url in ["https://example.com", "http://127.0.0.1.evil", "http://localhost@evil.com", "http://127.0.0.1:11434/path"]:
        with pytest.raises(ValidationError):
            Settings(url=url)
    with pytest.raises(ValidationError):
        Settings(model="qwen:cloud")
    with pytest.raises(ValidationError):
        Candidate(skills=[Entry(id="x"), Entry(id="x")])
    with pytest.raises(ValidationError):
        Resume(order=["summary"])


def test_sqlite_survives_process_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    db.put("profile", "main", sample().model_dump())
    script = "from backend import db; assert db.get('profile','main')['skills'][0]['title']=='Python'; print('persistent')"
    result = subprocess.run([sys.executable, "-c", script], env={**os.environ, "RESUMEFIT_DATA_DIR": str(tmp_path)}, capture_output=True, text=True, check=True)
    assert "persistent" in result.stdout
    assert db.all_records("profile")[0]["name"] == "Проверка"
    db.delete("profile", "main")
    assert db.get("profile", "main") is None
