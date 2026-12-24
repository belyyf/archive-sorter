#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Тесты для проекта archive-sorter.

Запуск: python -m pytest -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

# Добавляем корень репозитория в sys.path, чтобы импортировать модули проекта.
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import dedup  # noqa: E402
import make_test_files  # noqa: E402


@pytest.fixture()
def source_dir(tmp_path: Path) -> Path:
    """Создаёт исходный каталог с 30 тестовыми файлами."""
    source = tmp_path / "source"
    make_test_files.create_test_files(source)
    return source


def snapshot(directory: Path) -> dict:
    """Возвращает снимок каталога: путь -> (размер, хеш)."""
    result = {}
    for path in dedup.iter_files(directory):
        result[str(path.relative_to(directory))] = (
            path.stat().st_size,
            dedup.file_sha256(path),
        )
    return result


# --- Генерация тестовых данных -------------------------------------------

def test_creates_30_files(source_dir: Path) -> None:
    """Скрипт создаёт ровно 30 тестовых файлов."""
    files = list(dedup.iter_files(source_dir))
    assert len(files) == 30


def test_has_empty_and_spaces_files(source_dir: Path) -> None:
    """Среди тестовых данных есть пустой файл и файл из пробелов."""
    sizes = {dedup.file_sha256(p): p.stat().st_size for p in dedup.iter_files(source_dir)}
    assert 0 in sizes.values()  # пустой файл
    assert (source_dir / "misc" / "spaces.txt").read_bytes() == b"   \n  \n"


# --- План и дубликаты -----------------------------------------------------

def test_build_plan_counts(source_dir: Path, tmp_path: Path) -> None:
    """План содержит корректные счётчики файлов и дубликатов."""
    plan = dedup.build_plan(source_dir, tmp_path / "target")
    assert plan["total_files"] == 30
    assert plan["duplicates_total"] > 0
    assert plan["unique_files"] == plan["total_files"] - plan["duplicates_total"]
    assert len(plan["moves"]) == 30


def test_duplicates_detected_by_content(source_dir: Path, tmp_path: Path) -> None:
    """Дубликаты находятся по содержимому, а не по имени."""
    plan = dedup.build_plan(source_dir, tmp_path / "target")
    # notes.txt и notes_copy.txt имеют одинаковое содержимое, но разные имена.
    dup_groups = [g for g in plan["duplicates"] if len(g["files"]) >= 3]
    assert dup_groups, "ожидалась группа минимум из трёх одинаковых файлов"
    all_dup_files = {f for g in plan["duplicates"] for f in g["files"]}
    assert str(source_dir / "docs" / "notes.txt") in all_dup_files
    assert str(source_dir / "docs" / "notes_copy.txt") in all_dup_files


def test_duplicate_moves_are_skipped(source_dir: Path, tmp_path: Path) -> None:
    """В плане лишние копии помечены действием skip_duplicate."""
    plan = dedup.build_plan(source_dir, tmp_path / "target")
    skipped = [m for m in plan["moves"] if m["action"] == "skip_duplicate"]
    copied = [m for m in plan["moves"] if m["action"] == "copy"]
    assert len(skipped) == plan["duplicates_total"]
    assert len(copied) == plan["unique_files"]


def test_groups_by_type_and_date(source_dir: Path, tmp_path: Path) -> None:
    """Файлы сгруппированы по типу и датам."""
    plan = dedup.build_plan(source_dir, tmp_path / "target")
    groups = plan["groups_by_type"]
    assert "txt" in groups and "json" in groups
    assert groups["txt"]["count"] >= 1
    assert sum(g["count"] for g in groups.values()) == 30


# --- Применение плана -----------------------------------------------------

def test_dry_run_does_not_write(source_dir: Path, tmp_path: Path) -> None:
    """Построение плана (dry-run) не создаёт целевой каталог."""
    target = tmp_path / "target"
    dedup.build_plan(source_dir, target)
    assert not target.exists()


def test_apply_plan_copies_files(source_dir: Path, tmp_path: Path) -> None:
    """Применение плана копирует уникальные файлы в целевой каталог."""
    target = tmp_path / "target"
    plan = dedup.build_plan(source_dir, target)
    result = dedup.apply_plan(plan)
    assert result["copied"] == plan["unique_files"]
    assert result["skipped_duplicates"] == plan["duplicates_total"]
    assert result["errors"] == []
    assert target.exists()


def test_source_unchanged_after_apply(source_dir: Path, tmp_path: Path) -> None:
    """Исходный каталог не изменяется после применения плана."""
    before = snapshot(source_dir)
    plan = dedup.build_plan(source_dir, tmp_path / "target")
    dedup.apply_plan(plan)
    after = snapshot(source_dir)
    assert before == after


def test_same_name_different_content_preserved(source_dir: Path, tmp_path: Path) -> None:
    """Одноимённые файлы с разным содержимым сохраняются (суффикс __1)."""
    target = tmp_path / "target"
    plan = dedup.build_plan(source_dir, target)
    dedup.apply_plan(plan)

    # readme.md встречается в docs, archive и misc на одну и ту же дату.
    # Все три должны существовать: readme.md и readme__1.md (и далее).
    md_files = sorted(p.name for p in (target / "md" / "2024-01-11").glob("readme*.md"))
    assert len(md_files) >= 2
    assert "readme.md" in md_files
    assert any(name.startswith("readme__") for name in md_files)

    # Содержимое разных файлов различается — ничего не потеряно.
    contents = {(target / "md" / "2024-01-11" / name).read_bytes() for name in md_files}
    assert len(contents) == len(md_files)


def test_empty_file_is_copied(source_dir: Path, tmp_path: Path) -> None:
    """Пустой файл обрабатывается как обычный и копируется один раз."""
    target = tmp_path / "target"
    plan = dedup.build_plan(source_dir, target)
    dedup.apply_plan(plan)
    empty_files = [p for p in target.rglob("empty.txt")]
    assert len(empty_files) == 1
    assert empty_files[0].read_bytes() == b""


# --- CLI ------------------------------------------------------------------

def test_json_output(tmp_path: Path, source_dir: Path, capsys) -> None:
    """CLI печатает план в JSON и сохраняет файл при --json."""
    target = tmp_path / "target"
    json_path = tmp_path / "plan.json"
    code = dedup.main([str(source_dir), str(target), "--dry-run", "--json", str(json_path)])
    assert code == 0

    out = capsys.readouterr().out
    parsed = json.loads(out)
    assert parsed["total_files"] == 30

    saved = json.loads(json_path.read_text(encoding="utf-8"))
    assert saved["total_files"] == 30
    assert not target.exists()  # dry-run ничего не создаёт
