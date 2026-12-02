import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime, timezone

DATA_DIR = Path(os.environ.get("RESUMEFIT_DATA_DIR", Path(__file__).resolve().parent.parent / "data"))


class StorageUnavailable(RuntimeError):
    pass


@contextmanager
def connection():
    db = None
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(DATA_DIR / "resumefit.sqlite3", timeout=15)
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS records (kind TEXT NOT NULL, id TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(kind,id))")
            yield db
    except (PermissionError, sqlite3.OperationalError) as exc:
        code = getattr(exc, "sqlite_errorcode", 0) & 0xFF
        if isinstance(exc, PermissionError) or code in {sqlite3.SQLITE_READONLY, sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_PERM}:
            raise StorageUnavailable(
                f"Нет доступа к записи в базу данных: {DATA_DIR.resolve()}. "
                "Предоставьте своей учётной записи право изменения папки data "
                "и файла resumefit.sqlite3, затем повторите сохранение."
            ) from exc
        raise
    finally:
        if db is not None:
            db.close()


def put(kind, id, body):
    with connection() as db:
        db.execute("INSERT INTO records VALUES (?,?,?) ON CONFLICT(kind,id) DO UPDATE SET body=excluded.body", (kind, id, json.dumps(body, ensure_ascii=False)))
    return body


def get(kind, id, default=None):
    with connection() as db:
        row = db.execute("SELECT body FROM records WHERE kind=? AND id=?", (kind, id)).fetchone()
    return json.loads(row[0]) if row else default


def all_records(kind):
    with connection() as db:
        rows = db.execute("SELECT body FROM records WHERE kind=? ORDER BY rowid DESC", (kind,)).fetchall()
    return [json.loads(r[0]) for r in rows]


def delete(kind, id):
    with connection() as db:
        db.execute("DELETE FROM records WHERE kind=? AND id=?", (kind, id))


def now():
    return datetime.now(timezone.utc).isoformat()
