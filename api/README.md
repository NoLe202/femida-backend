## Femida API (FastAPI) — LLM Gateway

Эта папка содержит **API-сервер** Femida и **не смешивается** с оффлайн-скриптами (чанкинг, эмбеддинги, загрузка в pgvector).

### Установка зависимостей API

```bash
python -m pip install -e ".[api]"
```

### Переменные окружения
- `OPENAI_API_KEY` — обязательно
- `OPENAI_MODEL` — по умолчанию `gpt-5.2`
- `HISTORY_LAST_N` — по умолчанию `12`

### Запуск (dev)

```bash
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

### Эндпоинты
- `GET /healthz`
- `POST /chat/stream` — SSE streaming

