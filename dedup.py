#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""archive-sorter — сортировка файлов и поиск дубликатов по содержимому (SHA-256).

Проект archive-sorter по заказу Freelance.ru № 04.

Модуль решает три задачи:
1. Рекурсивно обходит исходный каталог и группирует файлы по типу и дате.
2. Находит дубликаты по содержимому (а не по имени) с помощью SHA-256.
3. Строит план действий (dry-run) и безопасно копирует файлы в целевой
   каталог, не изменяя и не удаляя исходные файлы.

Зависимости: только стандартная библиотека Python 3.10+.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, Iterator, List

# Размер блока чтения файла при вычислении хеша (1 МиБ).
CHUNK_SIZE: int = 1024 * 1024

# Метка типа для файлов без расширения.
NO_EXT: str = "noext"

# Действия в плане.
ACTION_COPY: str = "copy"
ACTION_SKIP: str = "skip_duplicate"


# ---------------------------------------------------------------------------
# Обход каталога и вспомогательные функции
# ---------------------------------------------------------------------------

def iter_files(source: Path) -> Iterator[Path]:
    """Рекурсивно возвращает пути ко всем обычным файлам внутри source.

    Каталоги обходятся в отсортированном порядке, чтобы результат был
    детерминированным (важно для тестов и повторяемых прогонов).
    """
    for root, dirs, files in os.walk(source):
        dirs.sort()
        for name in sorted(files):
            yield Path(root) / name


def file_sha256(path: Path, chunk_size: int = CHUNK_SIZE) -> str:
    """Возвращает SHA-256 хеш содержимого файла в виде hex-строки.

    Файл читается блоками, поэтому метод подходит и для больших файлов.
    """
    hasher = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def get_type(path: Path) -> str:
    """Возвращает тип файла по расширению (нижний регистр, без точки)."""
    ext = path.suffix.lower().lstrip(".")
    return ext if ext else NO_EXT


def get_date(path: Path) -> str:
    """Возвращает дату изменения файла (mtime) в формате ГГГГ-ММ-ДД."""
    timestamp = path.stat().st_mtime
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d")


def _unique_destination(path: Path, reserved: set) -> Path:
    """Подбирает свободное имя назначения, добавляя суффиксы __1, __2, ...

    Учитывает как уже зарезервированные в плане имена, так и реально
    существующие файлы на диске, чтобы ничего не перезаписывать.
    """
    if str(path) not in reserved and not path.exists():
        reserved.add(str(path))
        return path

    stem = path.stem
    suffix = path.suffix
    index = 1
    while True:
        candidate = path.with_name(f"{stem}__{index}{suffix}")
        if str(candidate) not in reserved and not candidate.exists():
            reserved.add(str(candidate))
            return candidate
        index += 1


# ---------------------------------------------------------------------------
# Построение плана (dry-run)
# ---------------------------------------------------------------------------

def build_plan(src: str | os.PathLike, dst: str | os.PathLike) -> Dict:
    """Строит план действий без записи в целевой каталог.

    Возвращает словарь со ключами:
    - total_files       — всего файлов в исходном каталоге;
    - unique_files      — уникальных по содержимому файлов;
    - duplicates_total  — количество лишних копий (дубликатов);
    - duplicates        — список групп дубликатов (по SHA-256);
    - groups_by_type    — группировка файлов по типу и датам;
    - moves             — список планируемых операций копирования.
    """
    src_path = Path(src)
    dst_path = Path(dst)

    if not src_path.is_dir():
        raise NotADirectoryError(f"Исходный каталог не найден: {src_path}")

    files = list(iter_files(src_path))

    # 1. Собираем метаданные: размер, хеш, тип, дату.
    records: List[Dict] = []
    for path in files:
        records.append(
            {
                "path": path,
                "size": path.stat().st_size,
                "sha256": file_sha256(path),
                "type": get_type(path),
                "date": get_date(path),
            }
        )

    # 2. Группируем по хешу и находим дубликаты (совпадение по содержимому).
    by_hash: Dict[str, List[Dict]] = {}
    for record in records:
        by_hash.setdefault(record["sha256"], []).append(record)

    duplicates: List[Dict] = []
    duplicate_paths: set = set()
    for sha, group in by_hash.items():
        if len(group) > 1:
            group_sorted = sorted(group, key=lambda item: str(item["path"]))
            keep = group_sorted[0]
            for record in group_sorted[1:]:
                duplicate_paths.add(str(record["path"]))
            duplicates.append(
                {
                    "sha256": sha,
                    "size": group_sorted[0]["size"],
                    "keep": str(keep["path"]),
                    "files": [str(item["path"]) for item in group_sorted],
                    "copies": len(group_sorted) - 1,
                }
            )
    duplicates.sort(key=lambda item: item["sha256"])

    # 3. Группировка по типу и дате.
    groups_by_type: Dict[str, Dict] = {}
    for record in records:
        bucket = groups_by_type.setdefault(record["type"], {"count": 0, "dates": {}})
        bucket["count"] += 1
        dates = bucket["dates"]
        dates[record["date"]] = dates.get(record["date"], 0) + 1

    # 4. Формируем список операций (порядок детерминированный).
    reserved: set = set()
    moves: List[Dict] = []
    for record in sorted(records, key=lambda item: (item["type"], item["date"], str(item["path"]))):
        action = ACTION_SKIP if str(record["path"]) in duplicate_paths else ACTION_COPY
        destination = dst_path / record["type"] / record["date"] / record["path"].name

        if action == ACTION_COPY:
            destination = _unique_destination(destination, reserved)

        moves.append(
            {
                "source": str(record["path"]),
                "destination": str(destination),
                "type": record["type"],
                "date": record["date"],
                "size": record["size"],
                "sha256": record["sha256"],
                "renamed": destination.name != record["path"].name,
                "action": action,
            }
        )

    return {
        "source": str(src_path.resolve()),
        "target": str(dst_path.resolve()),
        "total_files": len(records),
        "unique_files": len(records) - len(duplicate_paths),
        "duplicates_total": len(duplicate_paths),
        "duplicates": duplicates,
        "groups_by_type": groups_by_type,
        "moves": moves,
    }


# ---------------------------------------------------------------------------
# Применение плана
# ---------------------------------------------------------------------------

def apply_plan(plan: Dict) -> Dict:
    """Выполняет план: копирует файлы в целевой каталог.

    Дубликаты по хешу пропускаются. Если файл с таким именем уже есть в
    каталоге назначения, добавляется суффикс __1, __2, ... Исходные файлы
    не изменяются и не удаляются (используется shutil.copy2).

    Возвращает сводку: copied, skipped_duplicates, skipped_existing, errors.
    """
    copied = 0
    skipped_duplicates = 0
    skipped_existing = 0
    errors: List[Dict] = []

    for move in plan["moves"]:
        # Пропускаем лишние копии, найденные по хешу.
        if move["action"] != ACTION_COPY:
            skipped_duplicates += 1
            continue

        source = Path(move["source"])
        destination = Path(move["destination"])

        try:
            # Если файл уже существует и его содержимое совпадает — не копируем.
            if destination.exists():
                if destination.is_file() and file_sha256(destination) == move["sha256"]:
                    skipped_existing += 1
                    continue
                # Иначе ищем свободное имя, чтобы не перезаписать файл.
                destination = _unique_destination(destination, set())

            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)  # copy2 сохраняет mtime
            copied += 1
        except OSError as exc:
            errors.append(
                {
                    "source": str(source),
                    "destination": str(destination),
                    "error": str(exc),
                }
            )

    return {
        "copied": copied,
        "skipped_duplicates": skipped_duplicates,
        "skipped_existing": skipped_existing,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Вывод и CLI
# ---------------------------------------------------------------------------

def dumps_plan(plan: Dict) -> str:
    """Сериализует план в JSON (UTF-8, с отступами)."""
    return json.dumps(plan, ensure_ascii=False, indent=2)


def build_parser() -> argparse.ArgumentParser:
    """Создаёт парсер аргументов командной строки."""
    parser = argparse.ArgumentParser(
        prog="dedup.py",
        description=(
            "Сортировка файлов по типу и дате и поиск дубликатов по "
            "содержимому (SHA-256). Исходный каталог не изменяется."
        ),
    )
    parser.add_argument("source", help="исходный каталог (только чтение)")
    parser.add_argument("target", help="целевой каталог для копий")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="показать план и ничего не копировать",
    )
    parser.add_argument(
        "--json",
        nargs="?",
        const="dedup_plan.json",
        default=None,
        metavar="FILE",
        help="сохранить план в JSON-файл (по умолчанию dedup_plan.json)",
    )
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    """Точка входа CLI. Возвращает код завершения."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        plan = build_plan(args.source, args.target)
    except (NotADirectoryError, PermissionError, OSError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 2

    # План всегда печатается в JSON.
    print(dumps_plan(plan))

    if args.json:
        output = Path(args.json)
        try:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(dumps_plan(plan), encoding="utf-8")
            print(f"План сохранён: {output}", file=sys.stderr)
        except OSError as exc:
            print(f"Не удалось сохранить план: {exc}", file=sys.stderr)
            return 2

    if args.dry_run:
        print("Режим dry-run: файлы не копировались.", file=sys.stderr)
        return 0

    result = apply_plan(plan)
    print(
        "Готово. Скопировано: {copied}, пропущено дубликатов: {dup}, "
        "пропущено существующих: {existing}.".format(
            copied=result["copied"],
            dup=result["skipped_duplicates"],
            existing=result["skipped_existing"],
        ),
        file=sys.stderr,
    )

    if result["errors"]:
        for error in result["errors"]:
            print(f"Ошибка копирования: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
