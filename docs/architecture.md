# Фактическая архитектура

Основание: чтение файлов `F:/ResumeFitAI` 02.12.2026. Это обзор исходников,
а не протокол испытаний. Дерево ниже сокращено; служебные каталоги не перечислены.

```text
ResumeFitAI/
  backend/
    main.py             API, импорт, раздача собранного интерфейса
    models.py           Candidate, Entry, Resume, Settings, Analysis, Adaptation
    ai.py               REST Ollama, JSON Schema, ID, предупреждения, показатель
    db.py               SQLite, таблица records(kind, id, body)
    exports.py          PDF (ReportLab) и DOCX (python-docx)
    network.py          проверки Host/Origin и разрешённого адреса
    requirements.txt
    tests/              существующие файлы тестов; здесь не запускались
  frontend/
    src/
      App.tsx
      components.tsx
      ReviewDialog.tsx  согласование разделов и подтверждение достоверности
      review.ts         построение предложения и выбор раздела
      types.ts
      styles.css
    tests/
    package.json
    package-lock.json
    vite.config.ts
  scripts/
    manage.py           install, start, test, test-ai
    check_api_ai.py      проверка настоящей модели
    share.py
  install.ps1
  start.ps1
  install.command
  start.command
  start-radmin.ps1
  enable-radmin-access.ps1
  README.md
  .gitignore
```

`data/`, `.venv/`, `node_modules/`, `frontend/dist/` существуют локально или
создаются при работе и не являются дополнительными материалами из этого архива.
Содержимое пользовательской базы не читалось. До подготовки публикации метаданные `.git` в исходном каталоге
отсутствовали. Сведения о публичной версии и её проверке — [publication.md](publication.md).

## Поток данных

Браузер → FastAPI → SQLite; для задач генерации FastAPI → локальный Ollama.
В обычном режиме Uvicorn раздаёт и API, и собранный frontend на порту 8000.
При разработке Vite работает отдельно на 5173 и проксирует `/api` на backend.
Ссылка вакансии хранится в записи, а в модель передаётся вставленный текст.

Данные SQLite хранятся в `data/resumefit.sqlite3` либо в каталоге
`RESUMEFIT_DATA_DIR`. Таблица `records` содержит вид записи, ID и JSON-тело;
виды записей включают profile, resume, vacancy, settings. Резюме содержит
собственную копию Candidate и ссылки на исходную версию/вакансию.

## Основные методы API

| Метод и путь | Назначение |
|---|---|
| GET /api/health | Проверка ответа сервера |
| GET, PUT /api/profile | Получение/сохранение профиля |
| GET, POST /api/resumes | Список/создание резюме |
| GET, PUT, DELETE /api/resumes/{id} | Работа с версией резюме |
| GET /api/resumes/{id}/export/{format} | PDF или DOCX |
| POST /api/import | Извлечение текста и полей профиля |
| POST /api/analyze | Анализ вставленной вакансии |
| POST /api/vacancies/{id}/adapt | Предложение адаптации |
| PUT /api/vacancies/{id}/analysis | Исправление анализа |
| POST /api/generate | Предложение улучшения текущего резюме |
| GET /api/vacancies | История вакансий |
| DELETE /api/vacancies/{id} | Удаление вакансии |
| GET, PUT /api/settings | Настройки |
| GET /api/ollama | Подключение и список локальных моделей |
| GET /api/openapi.json | Схема API |

## Ограничение предложений ИИ

JSON Schema ограничивает форму ответа и допустимые ID; Pydantic проверяет ответ.
Записи фактов копируются из исходника, предложения формулировок передаются отдельно.
Проверки новых слов/чисел формируют предупреждения. В интерфейсе по умолчанию
выбран исходный текст; пользователь принимает предложение для нужного раздела.
Такая схема не доказывает смысловую достоверность свободного текста.

Показатель соответствия: `100 × Σ(wᵢ × cᵢ) / Σ(wᵢ)`, где `w=2` для обязательных,
`w=1` для дополнительных требований; `c=1/0.5/0` для confirmed/partial/missing.
Unassessable исключаются; при пустом знаменателе возвращается null.
В Python результат округляется до одного знака после запятой.
