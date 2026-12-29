#!/usr/bin/env python3
"""Проверка доказательной базы спецификаций (рекомендация 6 аудита).

Скрипт не зависит от сторонних библиотек и проверяет:
- у каждой `specs/features/*.md` есть разделы/заголовки «Критерии приёмки»,
  «Инварианты» и «Доказательства»;
- у каждого `specs/rfc/*.md` есть строка `**Статус:**`;
- все локальные markdown-ссылки в `specs/**/*.md` указывают на существующие файлы.

Код возврата: 0 — ошибок нет, 1 — найдены нарушения.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SPECS_DIR = PROJECT_ROOT / "specs"
FEATURES_DIR = SPECS_DIR / "features"
RFC_DIR = SPECS_DIR / "rfc"

REQUIRED_FEATURE_SECTIONS = ("Критерии приёмки", "Инварианты", "Доказательства")
RFC_STATUS_MARKER = "**Статус:**"

HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$")
INLINE_LINK_RE = re.compile(r"!?\[[^\]\n]*\]\(([^)\n]*)\)")
REFERENCE_LINK_RE = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(\S+)")
INLINE_CODE_RE = re.compile(r"(`+)(.+?)\1")
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def _normalize(text: str) -> str:
    """Регистронезависимое сравнение; «ё» и «е» считаем эквивалентными."""
    return text.casefold().replace("ё", "е")


def _iter_non_fence_lines(text: str) -> Iterator[tuple[int, str]]:
    """Строки вне fenced code blocks с сохранением номеров строк."""
    fence: str | None = None
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.lstrip()
        if fence is None:
            if stripped.startswith("```") or stripped.startswith("~~~"):
                fence = stripped[:3]
                continue
            yield lineno, line
        elif stripped.startswith(fence):
            fence = None


def _headings(text: str) -> list[str]:
    headings: list[str] = []
    for _, line in _iter_non_fence_lines(text):
        match = HEADING_RE.match(line)
        if match:
            headings.append(match.group(1))
    return headings


def _strip_inline_code(line: str) -> str:
    return INLINE_CODE_RE.sub("", line)


def _link_destination(raw: str) -> str | None:
    """Возвращает локальный путь ссылки или None для внешних/якорных ссылок."""
    destination = raw.strip()
    if not destination:
        return None
    if destination.startswith("<"):
        end = destination.find(">")
        if end == -1:
            return None
        destination = destination[1:end]
    else:
        destination = destination.split()[0]
    if not destination or destination.startswith("#"):
        return None
    if destination.startswith("//") or SCHEME_RE.match(destination):
        return None
    path_part = unquote(destination.split("#", 1)[0].split("?", 1)[0])
    return path_part or None


def _resolve_link_path(markdown_path: Path, target: str) -> Path:
    if target.startswith("/"):
        return PROJECT_ROOT / target.lstrip("/")
    return markdown_path.parent / target


def _check_feature_sections() -> list[str]:
    errors: list[str] = []
    if not FEATURES_DIR.is_dir():
        return [f"не найдена директория {FEATURES_DIR.relative_to(PROJECT_ROOT)}"]
    feature_files = sorted(FEATURES_DIR.glob("*.md"))
    if not feature_files:
        return ["в specs/features/ нет ни одной спецификации"]
    for path in feature_files:
        headings = [_normalize(heading) for heading in _headings(path.read_text(encoding="utf-8"))]
        for required in REQUIRED_FEATURE_SECTIONS:
            if not any(_normalize(required) in heading for heading in headings):
                relative = path.relative_to(PROJECT_ROOT)
                errors.append(f"{relative}: нет раздела/заголовка «{required}»")
    return errors


def _check_rfc_statuses() -> list[str]:
    errors: list[str] = []
    if not RFC_DIR.is_dir():
        return [f"не найдена директория {RFC_DIR.relative_to(PROJECT_ROOT)}"]
    rfc_files = sorted(RFC_DIR.glob("*.md"))
    if not rfc_files:
        return ["в specs/rfc/ нет ни одного RFC"]
    for path in rfc_files:
        lines = path.read_text(encoding="utf-8").splitlines()
        if not any(RFC_STATUS_MARKER in line for line in lines):
            relative = path.relative_to(PROJECT_ROOT)
            errors.append(f"{relative}: нет строки «{RFC_STATUS_MARKER}»")
    return errors


def _check_links() -> list[str]:
    errors: list[str] = []
    if not SPECS_DIR.is_dir():
        return [f"не найдена директория {SPECS_DIR.relative_to(PROJECT_ROOT)}"]
    for path in sorted(SPECS_DIR.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        relative = path.relative_to(PROJECT_ROOT)
        for lineno, line in _iter_non_fence_lines(text):
            code_free = _strip_inline_code(line)
            raw_targets = [match.group(1) for match in INLINE_LINK_RE.finditer(code_free)]
            reference = REFERENCE_LINK_RE.match(code_free)
            if reference:
                raw_targets.append(reference.group(1))
            for raw_target in raw_targets:
                target = _link_destination(raw_target)
                if target is None:
                    continue
                if not _resolve_link_path(path, target).exists():
                    errors.append(f"{relative}:{lineno}: ссылка «{raw_target}» не существует")
    return errors


def main() -> int:
    errors = [*_check_feature_sections(), *_check_rfc_statuses(), *_check_links()]
    if errors:
        print("Проверка спецификаций не пройдена:")
        for error in errors:
            print(f"  - {error}")
        print(f"Всего ошибок: {len(errors)}")
        return 1
    print("Проверка спецификаций пройдена.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
