## Femida preprocessing: DOCX → юридические чанки для RAG

Этот проект берёт кодексы Республики Казахстан в формате DOCX (как на `adilet.zan.kz`) и превращает их в **структурированные чанки по статьям/пунктам/подпунктам** для последующей индексации в RAG.

### Требования
- Python **3.10+**

### Установка (локально)

```bash
python -m pip install -e ".[dev]"
```

### Быстрый старт

1) Настройте сопоставление файлов к кодексам в [`configs/codebooks.yml`](configs/codebooks.yml).

2) Прогоните парсинг:

```bash
femida-preprocess parse --input path/to/docx_dir --config configs/codebooks.yml --output out/chunks.jsonl
```

3) Проверьте качество:

```bash
femida-preprocess validate --input out/chunks.jsonl --report out/validate_report.json
```

4) Посмотрите краткую статистику:

```bash
femida-preprocess report --input out/chunks.jsonl
```

### Формат выхода (JSONL)
- 1 строка = 1 чанк.
- Каждый чанк содержит метаданные (кодекс, статья, путь пункт/подпункт), `chunk_id`, `group_id` и связность (`prev/next`) при разбиении длинных норм.

Ключевые поля:
- `codebook_id`: короткое имя кодекса (например `ГК РК`)
- `hierarchy.article_num`: номер статьи (например `21-1`)
- `hierarchy.clause_path`: путь внутри статьи (`пункт`/`подпункт`/`буква`)
- `text`: текст чанка
- `split.group_id`: идентификатор “целой нормы” (безопасно собрать все части)
- `split.part_index/part_count`: порядок частей нормы
- `split.prev_chunk_id/next_chunk_id`: связность между частями для подтягивания соседей в RAG

### Как добавить новый кодекс
- Добавьте запись в `codebooks:` в [`configs/codebooks.yml`](configs/codebooks.yml): `codebook_id`, `title`, `match`.
- При необходимости добавьте `drop_paragraph_patterns` для специфичных служебных строк.
- Запустите `parse` и затем `validate`.

### Примечания по качеству
- Проект **не режет по токенам**: базовая единица — статья/пункт/подпункт.
- Длинные нормы делятся на части по предложениям и связываются `prev/next`.
- Служебные строки (например `Сноска.`) выкидываются из корпуса по regex‑паттернам в конфиге.

