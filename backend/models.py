from typing import Literal
from uuid import uuid4
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def new_id() -> str:
    return str(uuid4())


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_max_length=20000)


class Entry(StrictModel):
    id: str = Field(default_factory=new_id, min_length=1, max_length=100)
    title: str = ""
    organization: str = ""
    start: str = ""
    end: str = ""
    description: str = ""
    url: str = ""


SECTIONS = ["summary", "experience", "projects", "skills", "education", "achievements", "languages", "links"]
Section = Literal["summary", "experience", "projects", "skills", "education", "achievements", "languages", "links"]


class Candidate(StrictModel):
    name: str = ""
    email: str = ""
    phone: str = ""
    city: str = ""
    headline: str = ""
    summary: str = ""
    experience: list[Entry] = Field(default_factory=list, max_length=100)
    education: list[Entry] = Field(default_factory=list, max_length=100)
    skills: list[Entry] = Field(default_factory=list, max_length=200)
    projects: list[Entry] = Field(default_factory=list, max_length=100)
    achievements: list[Entry] = Field(default_factory=list, max_length=100)
    languages: list[Entry] = Field(default_factory=list, max_length=100)
    links: list[Entry] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def unique_ids(self):
        ids = [e.id for s in SECTIONS if s != "summary" for e in getattr(self, s)]
        if len(ids) != len(set(ids)):
            raise ValueError("Идентификаторы записей должны быть уникальны")
        return self


class Resume(StrictModel):
    id: str = Field(default_factory=new_id, max_length=100)
    title: str = Field(default="Новое резюме", min_length=1, max_length=200)
    content: Candidate = Field(default_factory=Candidate)
    order: list[Section] = Field(default_factory=lambda: SECTIONS.copy())
    hidden: list[Section] = Field(default_factory=list)
    source_resume_id: str | None = None
    vacancy_id: str | None = None
    updated_at: str = ""

    @field_validator("order")
    @classmethod
    def valid_order(cls, v):
        if sorted(v) != sorted(SECTIONS):
            raise ValueError("Порядок должен содержать каждый раздел ровно один раз")
        return v


class Settings(StrictModel):
    url: str = "http://127.0.0.1:11434"
    model: str = Field(default="qwen3.5:9b", min_length=1, max_length=150)
    timeout: int = Field(default=300, ge=30, le=1200)

    @field_validator("url")
    @classmethod
    def local_url(cls, v):
        p = urlparse(v)
        if p.scheme != "http" or p.hostname not in {"127.0.0.1", "localhost", "::1"} or p.username or p.password or p.path not in {"", "/"} or p.query or p.fragment:
            raise ValueError("Разрешён только локальный HTTP-адрес Ollama")
        return v.rstrip("/")

    @field_validator("model")
    @classmethod
    def local_model(cls, v):
        if "cloud" in v.lower() or "/" in v or "\\" in v:
            raise ValueError("Используйте локальную модель, облачные модели запрещены")
        return v


class VacancyInput(StrictModel):
    text: str = Field(min_length=30, max_length=35000)
    url: str = Field(default="", max_length=2000)
    resume_id: str = Field(max_length=100)

    @field_validator("url")
    @classmethod
    def source_url(cls, v):
        if v and (urlparse(v).scheme not in {"http", "https"} or not urlparse(v).netloc):
            raise ValueError("Укажите HTTP/HTTPS-ссылку или оставьте поле пустым")
        return v


class Requirement(StrictModel):
    text: str
    kind: Literal["required", "optional"]
    status: Literal["confirmed", "partial", "missing", "unassessable"]
    evidence_ids: list[str]
    explanation: str


class Analysis(StrictModel):
    position: str
    company: str
    responsibilities: list[str]
    requirements: list[Requirement]
    experience_ids: list[str]
    project_ids: list[str]
    recommendations: list[str]


class Wording(StrictModel):
    id: str
    text: str


class Adaptation(StrictModel):
    headline: str
    summary: str
    summary_evidence_ids: list[str]
    skill_ids: list[str]
    experience_ids: list[str]
    project_ids: list[str]
    wordings: list[Wording]


class GenerateInput(StrictModel):
    resume_id: str
