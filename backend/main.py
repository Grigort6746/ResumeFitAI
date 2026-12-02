import asyncio
import io
import zipfile
from pathlib import Path

from docx import Document
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import ai, db, exports, network
from .models import Adaptation, Analysis, Candidate, GenerateInput, Resume, Settings, VacancyInput, new_id

app = FastAPI(title="ResumeFit AI", docs_url=None, redoc_url=None, openapi_url="/api/openapi.json")
ai_lock = asyncio.Lock()


@app.exception_handler(db.StorageUnavailable)
async def storage_error(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=503)


@app.middleware("http")
async def local_only(request: Request, call_next):
    # Reject cross-origin writes (including multipart uploads) and DNS rebinding.
    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    if not network.allowed_request(host, origin):
        return JSONResponse({"detail": "Адрес или источник запроса не разрешён"}, 403)
    try:
        length = int(request.headers.get("content-length", "0"))
    except ValueError:
        return JSONResponse({"detail": "Некорректная длина запроса"}, 400)
    limit = 11 * 1024 * 1024 if request.url.path == "/api/import" else 1024 * 1024
    if length > limit:
        return JSONResponse({"detail": "Слишком большой запрос"}, 413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse({"detail": "; ".join(f"{'.'.join(map(str, e['loc'][1:]))}: {e['msg']}" for e in exc.errors())}, status_code=422)


def saved_resume(id):
    data = db.get("resume", id)
    if not data:
        raise HTTPException(404, "Резюме не найдено")
    return Resume.model_validate(data)


def settings():
    return Settings.model_validate(db.get("settings", "main", {}))


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/profile")
def profile():
    return db.get("profile", "main", Candidate().model_dump())


@app.put("/api/profile")
def save_profile(candidate: Candidate):
    return db.put("profile", "main", candidate.model_dump())


@app.get("/api/resumes")
def resumes():
    return db.all_records("resume")


@app.get("/api/resumes/{id}")
def get_resume(id: str):
    return saved_resume(id)


@app.post("/api/resumes")
def create_resume(resume: Resume):
    resume.id = new_id()
    resume.updated_at = db.now()
    return db.put("resume", resume.id, resume.model_dump())


@app.put("/api/resumes/{id}")
def update_resume(id: str, resume: Resume):
    saved_resume(id)
    resume.id = id
    resume.updated_at = db.now()
    return db.put("resume", id, resume.model_dump())


@app.delete("/api/resumes/{id}")
def delete_resume(id: str):
    saved_resume(id)
    db.delete("resume", id)
    return {"ok": True}


@app.get("/api/resumes/{id}/export/{format}")
def export(id: str, format: str):
    resume = saved_resume(id)
    if format not in {"pdf", "docx"}:
        raise HTTPException(404, "Формат не поддерживается")
    try:
        content = exports.pdf(resume) if format == "pdf" else exports.docx(resume)
    except RuntimeError as exc:
        raise HTTPException(500, str(exc)) from exc
    mime = "application/pdf" if format == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(content, media_type=mime, headers={"Content-Disposition": f'attachment; filename="resume.{format}"'})


@app.get("/api/settings")
def get_settings():
    return settings()


@app.put("/api/settings")
def save_settings(value: Settings):
    return db.put("settings", "main", value.model_dump())


@app.get("/api/ollama")
async def ollama_status():
    s = settings()
    result = await ai.request(s, "GET", "/api/tags")
    models = [m["name"] for m in result.get("models", []) if not m.get("remote_model") and not m.get("remote_host") and "cloud" not in m["name"].lower()]
    selected = s.model in models or s.model + ":latest" in models
    info = await ai.model_info(s) if selected else None
    return {"connected": True, "models": models, "selected_installed": selected, "capabilities": info.get("capabilities", []) if info else []}


async def extract_file(file):
    name = file.filename or ""
    suffix = Path(name).suffix.lower()
    if suffix not in {".pdf", ".docx", ".txt"}:
        raise HTTPException(422, "Разрешены PDF, DOCX и TXT")
    raw = await file.read(10 * 1024 * 1024 + 1)
    await file.close()
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(413, "Максимальный размер файла — 10 МБ")
    try:
        if suffix == ".pdf":
            import fitz
            if not raw.startswith(b"%PDF-"):
                raise ValueError()
            with fitz.open(stream=raw, filetype="pdf") as document:
                if document.is_encrypted or len(document) > 50:
                    raise ValueError()
                text = "\n".join(page.get_text() for page in document)
        elif suffix == ".docx":
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                if sum(i.file_size for i in archive.infolist()) > 30 * 1024 * 1024 or len(archive.infolist()) > 2000:
                    raise ValueError()
            document = Document(io.BytesIO(raw))
            text = "\n".join([p.text for p in document.paragraphs] + [cell.text for t in document.tables for row in t.rows for cell in row.cells])
        else:
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("cp1251")
            if "\x00" in text:
                raise ValueError()
    except Exception as exc:
        raise HTTPException(422, "Не удалось прочитать документ. Проверьте формат; PDF должен содержать текст, не более 50 страниц, без пароля.") from exc
    if not text.strip():
        raise HTTPException(422, "В документе нет текста. OCR для сканов в MVP не поддерживается.")
    if len(text) > 35000:
        raise HTTPException(422, "Слишком большой документ: максимум 35 000 символов")
    return text


@app.post("/api/import")
async def import_profile(request: Request):
    try:
        form = await request.form(max_files=1, max_fields=0, max_part_size=10 * 1024 * 1024)
    except AssertionError as exc:
        raise HTTPException(503, "Для импорта установите зависимости: python-multipart") from exc
    except Exception as exc:
        raise HTTPException(422, "Некорректная загрузка документа") from exc
    file = form.get("file")
    if file is None or not hasattr(file, "read") or not hasattr(file, "filename"):
        raise HTTPException(422, "Выберите файл для импорта")
    text = await extract_file(file)
    async with ai_lock:
        candidate = await ai.generate(settings(), Candidate, "Извлеки профиль из документа. Все значения копируй ДОСЛОВНО, без перефразирования, перевода, догадок и нормализации дат. Неизвестные поля оставь пустыми. id — уникальные строки. Для навыков title — точная цитата названия навыка. Для языков title — язык, description — уровень.", {"document": text})
    candidate, warnings = ai.verified_import(candidate, text)
    return {"candidate": candidate, "source_text": text, "warnings": warnings}


@app.post("/api/analyze")
async def analyze(value: VacancyInput):
    resume = saved_resume(value.resume_id)
    async with ai_lock:
        analysis = await ai.generate(settings(), Analysis, "Проанализируй вакансию и сопоставь каждое отдельное обязательное и дополнительное требование с кандидатом. Для каждого требования укажи доказательства evidence_ids и объяснение. Неоценимое требование (например субъективное качество, которое нельзя проверить) — unassessable. Не путай обязанности с требованиями. Выбери релевантные experience_ids и project_ids.", {"vacancy": value.text, "candidate": resume.content.model_dump()})
    analysis = ai.validate_analysis(analysis, resume.content)
    record = {"id": new_id(), "text": value.text, "url": value.url, "resume_id": resume.id, "original": resume.model_dump(), "analysis": analysis.model_dump(), "score": ai.score(analysis), "created_at": db.now(), "adaptation": None, "model": settings().model}
    db.put("vacancy", record["id"], record)
    return record


@app.post("/api/vacancies/{id}/adapt")
async def adapt(id: str):
    record = db.get("vacancy", id)
    if not record:
        raise HTTPException(404, "Вакансия не найдена")
    original = Resume.model_validate(record["original"])
    analysis = Analysis.model_validate(record["analysis"])
    async with ai_lock:
        suggestion = await ai.generate(settings(), Adaptation, "Адаптируй резюме к анализу вакансии. Составь headline и summary от лица кандидата только по подтверждённым фактам; укажи summary_evidence_ids. Не пиши о кандидате в третьем лице. skill_ids, experience_ids, project_ids — релевантные записи в порядке важности. В wordings предложи улучшенное описание существующего опыта/проекта (id и text), сохранив смысл и не добавляя фактов, навыков и чисел. Неподтверждённые требования и навыки не упоминай в резюме вообще, даже с отрицанием. Не добавляй новых технических названий, не вычисляй числовые показатели.", {"candidate": original.content.model_dump(), "analysis": ai.adaptation_context(analysis)})
    content, warnings = ai.prepare_adaptation(original.content, suggestion, analysis)
    draft = original.model_copy(deep=True)
    draft.id = new_id()
    draft.title = original.title + " — " + (record["analysis"]["position"] or "адаптация")
    draft.source_resume_id = original.id
    draft.vacancy_id = id
    draft.content = content
    record["adaptation"] = {"draft": draft.model_dump(), "original": original.model_dump(), "suggestion": suggestion.model_dump(), "warnings": warnings}
    db.put("vacancy", id, record)
    return record


@app.put("/api/vacancies/{id}/analysis")
def correct_analysis(id: str, analysis: Analysis):
    record = db.get("vacancy", id)
    if not record:
        raise HTTPException(404, "Вакансия не найдена")
    source = Resume.model_validate(record["original"])
    analysis = ai.validate_analysis(analysis, source.content)
    record["analysis"] = analysis.model_dump()
    record["score"] = ai.score(analysis)
    # A changed analysis invalidates an earlier generated draft.
    if record["analysis"] != db.get("vacancy", id)["analysis"]:
        record["adaptation"] = None
    return db.put("vacancy", id, record)


@app.post("/api/generate")
async def generate_resume(value: GenerateInput):
    resume = saved_resume(value.resume_id)
    async with ai_lock:
        suggestion = await ai.generate(settings(), Adaptation, "Создай профессиональное резюме из сведений кандидата. Предложи headline, summary, summary_evidence_ids, порядок skill_ids, experience_ids, project_ids и улучшенные описания wordings (id, text) для опыта и проектов. Только подтвержденные сведения, без новых фактов и чисел.", {"candidate": resume.content.model_dump()})
    draft = resume.model_copy(deep=True)
    draft.id = new_id()
    draft.source_resume_id = resume.id
    draft.title = resume.title + " — ИИ"
    draft.content, warnings = ai.prepare_adaptation(resume.content, suggestion)
    return {"draft": draft, "original": resume, "suggestion": suggestion, "warnings": warnings}


@app.get("/api/vacancies")
def vacancies():
    return db.all_records("vacancy")


@app.delete("/api/vacancies/{id}")
def delete_vacancy(id: str):
    db.delete("vacancy", id)
    return {"ok": True}


DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{path:path}")
def frontend(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, "Метод API не найден")
    if not (DIST / "index.html").exists():
        return JSONResponse({"detail": "Сначала соберите frontend: npm run build в frontend/"}, 503)
    return FileResponse(DIST / "index.html")
