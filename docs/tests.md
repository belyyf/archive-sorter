# Тестирование archive-sorter

## 1. Как запускать

```bash
pip install -r requirements.txt
python -m pytest -q
```

Файл тестов: `tests/test_dedup.py`. Тесты используют встроенную фикстуру
`tmp_path`, поэтому ничего не пишут в рабочий каталог и не зависят от ОС.

## 2. Тестовые данные

Генерируются скриптом `make_test_files.py` (30 файлов) в каталоге-фикстуре:

| Категория | Примеры |
| --- | --- |
| Дубликаты с разными именами | `docs/notes.txt`, `docs/notes_copy.txt`, `misc/notes.txt` (содержимое `hello world`) |
| Одноимённые с разным содержимым | `docs/readme.md`, `archive/readme.md`, `misc/readme.md`; `reports/config.json` / `app/config.json` |
| Разные типы | `txt`, `md`, `csv`, `json`, `log`, `bin`, `dat`, без расширения |
| Разные даты | `2023-12-30`, `2023-12-31`, `2024-01-10` … `2024-03-05` |
| Пустой файл | `misc/empty.txt` (0 байт) |
| Файл из пробелов | `misc/spaces.txt` (`   \n  \n`) |

Ожидаемые агрегаты: `total_files = 30`, `duplicates_total = 10`,
`unique_files = 20`.

## 3. Проверки

| Тест | Что проверяет | Ожидаемый результат |
| --- | --- | --- |
| `test_creates_30_files` | Генератор создаёт 30 файлов | `len(files) == 30` |
| `test_has_empty_and_spaces_files` | Есть пустой файл и файл из пробелов | размер 0 присутствует; содержимое `b"   \n  \n"` |
| `test_build_plan_counts` | Счётчики плана | `total_files=30`, `unique_files = total - duplicates`, `len(moves)=30` |
| `test_duplicates_detected_by_content` | Дубликаты находятся по содержимому | `notes.txt` и `notes_copy.txt` в одной группе |
| `test_duplicate_moves_are_skipped` | Лишние копии помечены `skip_duplicate` | `len(skipped) == duplicates_total` |
| `test_groups_by_type_and_date` | Группировка по типу и дате | есть `txt`/`json`; сумма `count == 30` |
| `test_dry_run_does_not_write` | Dry-run ничего не создаёт | `target` не существует |
| `test_apply_plan_copies_files` | Копирование уникальных файлов | `copied == unique_files`, `errors == []` |
| `test_source_unchanged_after_apply` | Исходный каталог не изменяется | снимок (размер+хеш) до и после совпадает |
| `test_same_name_different_content_preserved` | Одноимённые с разным содержимым сохраняются | есть `readme.md` и `readme__1.md`, содержимое различается |
| `test_empty_file_is_copied` | Пустой файл копируется один раз | найден ровно один `empty.txt`, 0 байт |
| `test_json_output` | CLI печатает и сохраняет JSON | `--json` пишет файл, dry-run не создаёт `target` |

## 4. Ожидаемый / фактический результат

Ожидаемый результат по ключевым тестам:

```text
test_creates_30_files ............... PASSED
test_build_plan_counts .............. PASSED  (total=30, unique=20, dups=10)
test_duplicates_detected_by_content . PASSED
test_apply_plan_copies_files ........ PASSED  (copied=20, skipped=10)
test_source_unchanged_after_apply ... PASSED
test_same_name_different_content_...  PASSED
test_json_output .................... PASSED
```

> Фактический результат: тесты написаны и логика выверена вручную; для
> подтверждения запустите `python -m pytest -q` в среде с Python 3.10+.
> Итоговая строка ожидается вида `12 passed`.

## 5. Ручная проверка

```bash
python make_test_files.py testdata/source
python dedup.py testdata/source testdata/target --dry-run
python dedup.py testdata/source testdata/target
```

Затем сравните `testdata/source` до и после (например, по хешам) — каталог
должен остаться неизменным.

## 6. Ограничения тестов

- Тесты не проверяют поведение при отсутствии прав на запись (сложно
  воспроизвести кроссплатформенно).
- Символические ссылки не покрыты отдельным тестом.
- Проверки завязаны на состав генератора `make_test_files.py`; при изменении
  набора данных ожидаемые числа (`30`, `20`, `10`) нужно обновить.
