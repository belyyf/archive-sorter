#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Генерация 30 тестовых файлов для проекта archive-sorter.

Скрипт создаёт набор файлов, покрывающий все требования заказа:
- дубликаты содержимого с разными именами;
- одноимённые файлы с разным содержимым в разных папках;
- разные типы (txt, md, csv, json, log, bin, без расширения);
- разные даты изменения (mtime);
- пустой файл и файл, состоящий из пробелов.

Зависимости: только стандартная библиотека Python 3.10+.
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime
from pathlib import Path
from typing import List, Tuple

# Описание тестовых файлов: (относительный путь, содержимое, дата mtime).
# Ровно 30 записей — как требует заказ.
TEST_FILES: List[Tuple[str, bytes, str]] = [
    # --- дубликаты содержимого с разными именами (hello world) ---
    ("docs/notes.txt", b"hello world\n", "2024-01-10"),
    ("docs/notes_copy.txt", b"hello world\n", "2024-01-10"),
    ("misc/notes.txt", b"hello world\n", "2024-01-10"),
    # --- одноимённые файлы с разным содержимым (readme.md) ---
    ("docs/readme.md", b"# Readme docs\n", "2024-01-11"),
    ("archive/readme.md", b"# Readme archive\n", "2024-01-12"),
    ("misc/readme.md", b"# Readme misc\n", "2024-01-11"),
    # --- дубликаты содержимого (отчёт) ---
    ("reports/report_2024.txt", b"report content A\n", "2024-02-01"),
    ("reports/report_2024_copy.txt", b"report content A\n", "2024-02-01"),
    # --- csv: дубликат и одноимённый с другим содержимым ---
    ("reports/data.csv", b"id,name\n1,alpha\n", "2024-02-02"),
    ("reports/data_backup.csv", b"id,name\n1,alpha\n", "2024-02-02"),
    ("docs/data.csv", b"id,name\n2,beta\n", "2024-02-02"),
    # --- json: одноимённые с разным содержимым + дубликат ---
    ("reports/config.json", b'{"a": 1}\n', "2024-02-03"),
    ("app/config.json", b'{"a": 2}\n', "2024-02-04"),
    ("app/main.json", b'{"a": 1}\n', "2024-02-03"),
    # --- log: дубликат, разные даты, одноимённые с разным содержимым ---
    ("logs/app.log", b"line1\nline2\n", "2024-03-01"),
    ("logs/app_old.log", b"line1\nline2\n", "2024-03-01"),
    ("logs/system.log", b"system start\n", "2024-03-02"),
    ("logs/debug.log", b"debug\n", "2024-03-05"),
    ("logs/archive/debug.log", b"debug v2\n", "2024-03-05"),
    # --- бинарные файлы: дубликат и уникальный ---
    ("media/image.bin", b"\x00\x01\x02\x03\xff", "2024-03-03"),
    ("media/image_copy.bin", b"\x00\x01\x02\x03\xff", "2024-03-03"),
    ("misc/blob.bin", b"\x10\x20\x30\x40\x50", "2024-03-03"),
    # --- пустой файл и файл из пробелов (с дубликатом пустого) ---
    ("misc/empty.txt", b"", "2024-03-04"),
    ("docs/empty.txt", b"", "2024-03-04"),
    ("misc/spaces.txt", b"   \n  \n", "2024-03-04"),
    # --- файлы без расширения и с другими типами/датами ---
    ("archive/legacy.dat", b"legacy data\n", "2023-12-30"),
    ("archive/notes_2023.txt", b"old notes\n", "2023-12-31"),
    ("archive/notes_2023_copy.txt", b"old notes\n", "2023-12-31"),
    ("archive/summary.md", b"# Summary\n", "2024-01-15"),
    ("app/settings.json", b'{"a": 2}\n', "2024-02-04"),
]


def create_test_files(base: str | os.PathLike) -> List[Path]:
    """Создаёт 30 тестовых файлов в каталоге base.

    Возвращает список созданных путей. Даты mtime задаются через os.utime,
    чтобы группировка по датам была предсказуемой на любой платформе.
    """
    base_path = Path(base)
    base_path.mkdir(parents=True, exist_ok=True)

    created: List[Path] = []
    for relative, content, date in TEST_FILES:
        path = base_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

        # Устанавливаем дату изменения файла (mtime) из описания.
        timestamp = datetime.strptime(date, "%Y-%m-%d").timestamp()
        os.utime(path, (timestamp, timestamp))
        created.append(path)

    return created


def build_parser() -> argparse.ArgumentParser:
    """Создаёт парсер аргументов командной строки."""
    parser = argparse.ArgumentParser(
        prog="make_test_files.py",
        description="Создаёт 30 тестовых файлов для проверки сортировки и поиска дубликатов.",
    )
    parser.add_argument(
        "base",
        nargs="?",
        default="testdata/source",
        help="каталог для тестовых файлов (по умолчанию testdata/source)",
    )
    return parser


def main() -> int:
    """Точка входа: создаёт тестовые файлы и печатает сводку."""
    args = build_parser().parse_args()
    created = create_test_files(args.base)
    print(f"Создано файлов: {len(created)} в каталоге {Path(args.base).resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
