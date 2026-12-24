# Руководство пользователя

Утилита archive-sorter разбирает каталог с файлами:
раскладывает их по типам и датам, находит дубликаты по содержимому и копирует
уникальные файлы в новый каталог. Исходные файлы не изменяются.

## 1. Установка

Нужен Python 3.10 или новее.

```bash
# Проверить версию Python
python --version

# (Необязательно) создать виртуальное окружение
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

# Установить зависимости (только pytest для тестов)
pip install -r requirements.txt
```

Внешние библиотеки для работы самой утилиты не нужны — используется только
стандартная библиотека.

## 2. Запуск

```bash
# 1. Сгенерировать 30 тестовых файлов (по желанию)
python make_test_files.py testdata/source

# 2. Посмотреть план, ничего не копируя (dry-run)
python dedup.py testdata/source testdata/target --dry-run

# 3. Сохранить план в JSON-файл
python dedup.py testdata/source testdata/target --dry-run --json plan.json

# 4. Выполнить копирование
python dedup.py testdata/source testdata/target
```

Аргументы:

- `source` — исходный каталог (только для чтения).
- `target` — каталог, куда копировать файлы.
- `--dry-run` — показать план и не копировать.
- `--json [FILE]` — сохранить план в JSON (по умолчанию `dedup_plan.json`).

## 3. Пример

Исходные файлы:

```text
testdata/source/docs/notes.txt        hello world
testdata/source/docs/notes_copy.txt   hello world
testdata/source/docs/readme.md        # Readme docs
testdata/source/archive/readme.md     # Readme archive
```

Запуск:

```bash
python dedup.py testdata/source testdata/target --dry-run
```

Фрагмент плана (JSON):

```json
{
  "total_files": 30,
  "unique_files": 20,
  "duplicates_total": 10,
  "duplicates": [
    {
      "sha256": "...",
      "keep": "testdata/source/docs/notes.txt",
      "files": [
        "testdata/source/docs/notes.txt",
        "testdata/source/docs/notes_copy.txt",
        "testdata/source/misc/notes.txt"
      ],
      "copies": 2
    }
  ],
  "groups_by_type": { "txt": { "count": 10, "dates": { "2024-01-10": 3 } } },
  "moves": [
    {
      "source": "testdata/source/docs/readme.md",
      "destination": "testdata/target/md/2024-01-11/readme.md",
      "type": "md",
      "date": "2024-01-11",
      "action": "copy"
    }
  ]
}
```

Результат в целевом каталоге:

```text
testdata/target/txt/2024-01-10/notes.txt
testdata/target/md/2024-01-11/readme.md
testdata/target/md/2024-01-12/readme.md
```

## 4. Как читать план

- `total_files` — сколько файлов найдено в исходном каталоге.
- `unique_files` — сколько уникальных файлов будет скопировано.
- `duplicates_total` — сколько лишних копий пропущено.
- `duplicates` — группы файлов с одинаковым содержимым (по SHA-256).
- `groups_by_type` — сколько файлов каждого типа и на какие даты.
- `moves` — список операций; `action` = `copy` или `skip_duplicate`.

## 5. Типовые ошибки

| Сообщение | Причина | Решение |
| --- | --- | --- |
| `Ошибка: Исходный каталог не найден: ...` | Указан несуществующий `source` | Проверить путь; сначала запустить `make_test_files.py`. |
| `Не удалось сохранить план: ...` | Нет прав на запись JSON | Указать другой путь для `--json`. |
| `Ошибка копирования: ...` | Нет прав или файл занят | Закрыть файл, проверить права на `target`. |
| `python: command not found` | Python не в PATH | Использовать `python3` или переустановить Python. |
| `ModuleNotFoundError: pytest` | Не установлен pytest | `pip install -r requirements.txt`. |

## 6. Важно

- Исходный каталог **не изменяется** — утилита только читает и копирует.
- Повторный запуск безопасен: одинаковые файлы в `target` не перезаписываются,
  новые копии получают суффиксы `__1`, `__2`, ….
