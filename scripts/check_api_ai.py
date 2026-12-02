"""API smoke test with real Ollama and an isolated temporary SQLite database."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from docx import Document
from fastapi.testclient import TestClient

from backend import db
from backend.main import app
from backend.models import Candidate, Entry, Resume, Settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", help="Installed local model; does not change saved settings")
    parser.add_argument("--skip-pdf", action="store_true", help="Explicitly skip PDF verification")
    args = parser.parse_args()
    settings = Settings.model_validate(db.get("settings", "main", {}))
    if args.model:
        settings = Settings.model_validate({**settings.model_dump(), "model": args.model})
    candidate = Candidate(name="Проверка интеграции", headline="Python-разработчик", skills=[Entry(title="Python"), Entry(title="SQLite")], projects=[Entry(title="Планировщик", description="Разработал планировщик на Python с базой SQLite.")])

    def checked(response):
        if response.status_code != 200:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text}")
        return response.json()

    original_directory = db.DATA_DIR
    try:
        with TemporaryDirectory(prefix="resumefit-test-") as directory:
            db.DATA_DIR = Path(directory)
            with TestClient(app) as client:
                checked(client.put("/api/settings", json=settings.model_dump()))
                status = checked(client.get("/api/ollama"))
                assert status["selected_installed"], "Selected model is not installed"
                print("Real model:", settings.model, flush=True)
                checked(client.put("/api/profile", json=candidate.model_dump()))
                profile = checked(client.get("/api/profile"))
                original = checked(client.post("/api/resumes", json=Resume(content=Candidate.model_validate(profile)).model_dump()))
                vacancy = checked(client.post("/api/analyze", json={"text": "Ищем Python-разработчика. Обязательно Python и SQLite, дополнительно Docker. Обязанности: разработка приложения.", "url": "", "resume_id": original["id"]}))
                print("Analysis saved. Score:", vacancy["score"], flush=True)
                adapted = checked(client.post(f"/api/vacancies/{vacancy['id']}/adapt"))
                draft = adapted["adaptation"]["draft"]
                assert {e["id"] for e in draft["content"]["skills"]} == {e["id"] for e in original["content"]["skills"]}
                assert draft["content"]["projects"] == original["content"]["projects"]
                assert len(checked(client.get("/api/resumes"))) == 1
                saved = checked(client.post("/api/resumes", json=draft))
                assert saved["id"] != original["id"] and saved["vacancy_id"] == vacancy["id"]
                saved["title"] = "Проверенная адаптация"
                checked(client.put("/api/resumes/" + saved["id"], json=saved))
                exported = client.get(f"/api/resumes/{saved['id']}/export/docx")
                assert exported.status_code == 200
                text = "\n".join(p.text for p in Document(BytesIO(exported.content)).paragraphs)
                assert candidate.name in text and "Python" in text and "Docker" not in text
                if args.skip_pdf:
                    print("PDF verification SKIPPED (--skip-pdf)", flush=True)
                else:
                    import fitz
                    pdf = client.get(f"/api/resumes/{saved['id']}/export/pdf")
                    assert pdf.status_code == 200
                    with fitz.open(stream=pdf.content, filetype="pdf") as document:
                        assert candidate.name in "".join(page.get_text() for page in document)
                assert len(checked(client.get("/api/resumes"))) == 2
                assert checked(client.get("/api/vacancies"))[0]["adaptation"]
                print("API flow passed: profile -> resume -> real analysis -> real adaptation -> edit -> save -> DOCX", flush=True)
                print(json.dumps(adapted["adaptation"]["suggestion"], ensure_ascii=False, indent=2))
    finally:
        db.DATA_DIR = original_directory


if __name__ == "__main__":
    main()
