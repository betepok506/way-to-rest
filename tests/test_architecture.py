"""Архитектурные инварианты, которые нельзя выразить линтерами.

Проверки выполняются по AST исходников `app/**`, поэтому комментарии и
докстринги не дают ложных срабатываний, а найденные нарушения сопровождаются
точным файлом и строкой.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = PROJECT_ROOT / "app"

OUTER_LAYERS = ("app.infrastructure", "app.presentation")
CORE_LAYERS = ("domain", "application")

FORBIDDEN_SYMBOL_IMPORTS = {
    "os.getenv": "INV-G09: os.getenv() запрещён, используйте get_settings()",
    "time.sleep": "INV-G05: time.sleep() запрещён, используйте asyncio.sleep()",
    "builtins.print": "INV-G06: print() запрещён, используйте get_logger(__name__)",
}
FORBIDDEN_CALLS = {
    "print": "INV-G06: print() запрещён, используйте get_logger(__name__)",
    "builtins.print": "INV-G06: print() запрещён, используйте get_logger(__name__)",
    "os.getenv": "INV-G09: os.getenv() запрещён, используйте get_settings()",
    "time.sleep": "INV-G05: time.sleep() запрещён, используйте asyncio.sleep()",
}
SESSION_METHODS = {"execute", "exec_driver_sql", "scalar", "scalars", "mappings"}
SESSION_TOKENS = {"session", "sessionmaker", "engine", "conn", "connection", "database", "db"}

SQL_STATEMENT_RE = re.compile(
    r"^\s*(?:"
    # Требуем SQL-подобную форму списка колонок, чтобы не ловить английские фразы.
    r"SELECT\s+(?:DISTINCT\s+)?"
    r"(?:\*|[\w\"`.]+\s*(?:\([^)]*\))?|[\w\"`]+\.\*)"
    r"(?:\s*,\s*(?:[\w\"`.]+\s*(?:\([^)]*\))?|[\w\"`]+\.\*))*"
    r"\s+FROM\s+(?:\(|[\w\"`.]+\b)"
    r"|SELECT\s+\d+\b"
    r"|INSERT\s+INTO\b"
    r"|UPDATE\s+[\w\"`.]+\s+SET\b"
    r"|DELETE\s+FROM\b"
    r"|CREATE\s+(?:OR\s+REPLACE\s+)?(?:UNIQUE\s+)?"
    r"(?:TABLE|INDEX|VIEW|SCHEMA|EXTENSION|SEQUENCE|TYPE)\b"
    r"|ALTER\s+TABLE\b"
    r"|DROP\s+(?:TABLE|INDEX|VIEW|SCHEMA|EXTENSION|SEQUENCE|TYPE)\b"
    r"|TRUNCATE(?:\s+TABLE)?\b"
    r"|WITH\s+(?:RECURSIVE\s+)?[\w\"`.]+\s*(?:\([^)]*\))?\s+AS\s*\("
    r")",
    re.IGNORECASE | re.DOTALL,
)

DOCSTRING_OWNERS = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def _python_files(root: Path) -> list[Path]:
    return sorted(path for path in root.rglob("*.py") if "__pycache__" not in path.parts)


def _relative(path: Path) -> str:
    return path.relative_to(PROJECT_ROOT).as_posix()


def _parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _package_of(path: Path) -> str:
    """Пакет, относительно которого разрешаются relative-импорты файла."""
    parts = list(path.relative_to(PROJECT_ROOT).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
        return ".".join(parts)
    return ".".join(parts[:-1])


def _from_base(node: ast.ImportFrom, package: str) -> str:
    if node.level == 0:
        return node.module or ""
    package_parts = package.split(".") if package else []
    trim = node.level - 1
    if trim:
        package_parts = package_parts[:-trim]
    if node.module:
        package_parts = [*package_parts, *node.module.split(".")]
    return ".".join(package_parts)


def _iter_imports(tree: ast.Module, package: str) -> Iterator[tuple[int, str]]:
    """Все импортируемые модули, включая цели `from ... import ...`."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            base = _from_base(node, package)
            if base:
                yield node.lineno, base
            for alias in node.names:
                if alias.name != "*" and base:
                    yield node.lineno, f"{base}.{alias.name}"


def _import_aliases(tree: ast.Module, package: str) -> tuple[dict[str, str], dict[str, str]]:
    """Локальные имена модулей/символов и их полные имена."""
    module_aliases: dict[str, str] = {}
    symbol_aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    module_aliases[alias.asname] = alias.name
                else:
                    root = alias.name.split(".")[0]
                    module_aliases[root] = root
        elif isinstance(node, ast.ImportFrom):
            base = _from_base(node, package)
            for alias in node.names:
                if alias.name == "*":
                    continue
                target = f"{base}.{alias.name}" if base else alias.name
                symbol_aliases[alias.asname or alias.name] = target
    return module_aliases, symbol_aliases


def _attribute_parts(node: ast.AST) -> list[str] | None:
    parts: list[str] = []
    current = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if not isinstance(current, ast.Name):
        return None
    parts.append(current.id)
    parts.reverse()
    return parts


def _resolve_name(
    node: ast.AST,
    module_aliases: dict[str, str],
    symbol_aliases: dict[str, str],
) -> str | None:
    """Полное имя выражения с учётом import/import-from алиасов."""
    parts = _attribute_parts(node)
    if parts is None:
        return None
    root = parts[0]
    if root in symbol_aliases:
        base = symbol_aliases[root]
    elif root in module_aliases:
        base = module_aliases[root]
    else:
        return ".".join(parts)
    if len(parts) > 1:
        return ".".join([base, *parts[1:]])
    return base


def _is_relative_to(target: str, prefix: str) -> bool:
    return target == prefix or target.startswith(f"{prefix}.")


def _violation(path: Path, lineno: int, message: str) -> str:
    return f"{_relative(path)}:{lineno}: {message}"


def _docstring_ids(tree: ast.Module) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, DOCSTRING_OWNERS):
            continue
        body = node.body
        if not body:
            continue
        first = body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            ids.add(id(first.value))
    return ids


def _string_literals(tree: ast.Module) -> Iterator[tuple[int, str]]:
    """Строковые литералы без докстрингов, включая f-строки."""
    docstrings = _docstring_ids(tree)
    joined_nodes = [node for node in ast.walk(tree) if isinstance(node, ast.JoinedStr)]
    joined_children: set[int] = set()
    for joined in joined_nodes:
        joined_children.update(id(child) for child in ast.walk(joined))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) in docstrings or id(node) in joined_children:
                continue
            yield node.lineno, node.value
    for joined in joined_nodes:
        yield joined.lineno, ast.unparse(joined)


def _forbidden_imports(tree: ast.Module, package: str) -> list[tuple[int, str]]:
    violations: list[tuple[int, str]] = []
    for lineno, target in _iter_imports(tree, package):
        if _is_relative_to(target, "requests"):
            violations.append(
                (lineno, "INV-G04: синхронный HTTP-клиент requests запрещён, используйте httpx")
            )
        elif target in FORBIDDEN_SYMBOL_IMPORTS:
            violations.append((lineno, FORBIDDEN_SYMBOL_IMPORTS[target]))
    return violations


def _forbidden_calls(
    tree: ast.Module, module_aliases: dict[str, str], symbol_aliases: dict[str, str]
) -> list[tuple[int, str]]:
    violations: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        resolved = _resolve_name(node.func, module_aliases, symbol_aliases)
        if resolved is None:
            continue
        if resolved in FORBIDDEN_CALLS:
            violations.append((node.lineno, FORBIDDEN_CALLS[resolved]))
        elif resolved == "create_all" or resolved.endswith(".create_all"):
            violations.append(
                (node.lineno, "INV-G15: create_all() запрещён, схема создаётся Alembic-миграциями")
            )
    return violations


def _naive_now_call(node: ast.Call, resolved: str) -> bool:
    if resolved in {"datetime.utcnow", "datetime.datetime.utcnow"}:
        return True
    if resolved not in {"datetime.now", "datetime.datetime.now"}:
        return False
    for keyword in node.keywords:
        if keyword.arg in {"tz", "tzinfo"}:
            return isinstance(keyword.value, ast.Constant) and keyword.value.value is None
    if node.args:
        first = node.args[0]
        return isinstance(first, ast.Constant) and first.value is None
    return True


def _naive_datetime_violations() -> list[str]:
    violations: list[str] = []
    for path in _python_files(APP_ROOT):
        tree = _parse(path)
        package = _package_of(path)
        module_aliases, symbol_aliases = _import_aliases(tree, package)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            resolved = _resolve_name(node.func, module_aliases, symbol_aliases)
            if resolved is not None and _naive_now_call(node, resolved):
                violations.append(
                    _violation(
                        path,
                        node.lineno,
                        "INV-G17: naive datetime; используйте app.core.time.now_utc()",
                    )
                )
    return violations


def _session_sql_call(
    node: ast.Call, module_aliases: dict[str, str], symbol_aliases: dict[str, str]
) -> str | None:
    func = node.func
    if not isinstance(func, ast.Attribute) or func.attr not in SESSION_METHODS:
        return None
    receiver = func.value
    if isinstance(receiver, ast.Call):
        receiver_name = _resolve_name(receiver.func, module_aliases, symbol_aliases)
    else:
        receiver_name = _resolve_name(receiver, module_aliases, symbol_aliases)
    if receiver_name is None:
        return None
    last = re.split(r"[^a-z0-9]+", receiver_name.rsplit(".", 1)[-1].lower())[-1]
    tokens = set(re.split(r"[^a-z0-9]+", receiver_name.rsplit(".", 1)[-1].lower()))
    if last in SESSION_TOKENS or tokens & SESSION_TOKENS:
        return f"{receiver_name}.{func.attr}()"
    return None


def _sql_literal_violations(path: Path, tree: ast.Module, label: str) -> list[str]:
    violations: list[str] = []
    for lineno, value in _string_literals(tree):
        if SQL_STATEMENT_RE.search(value):
            violations.append(
                _violation(
                    path,
                    lineno,
                    f"{label}: SQL-строка в запрещённом слое",
                )
            )
    return violations


def _core_layer_violations() -> list[str]:
    violations: list[str] = []
    for layer in ("domain", "application"):
        for path in _python_files(APP_ROOT / layer):
            tree = _parse(path)
            package = _package_of(path)
            for lineno, target in _iter_imports(tree, package):
                if _is_relative_to(target, "app.infrastructure") or _is_relative_to(
                    target, "app.presentation"
                ):
                    violations.append(
                        _violation(
                            path,
                            lineno,
                            "INV-G01: слой не должен импортировать infrastructure/presentation: "
                            f"{target}",
                        )
                    )
    return violations


def _forbidden_usage_violations() -> list[str]:
    violations: list[str] = []
    for path in _python_files(APP_ROOT):
        tree = _parse(path)
        package = _package_of(path)
        module_aliases, symbol_aliases = _import_aliases(tree, package)
        for lineno, message in _forbidden_imports(tree, package):
            violations.append(_violation(path, lineno, message))
        for lineno, message in _forbidden_calls(tree, module_aliases, symbol_aliases):
            violations.append(_violation(path, lineno, message))
    return violations


def _router_sql_violations() -> list[str]:
    violations: list[str] = []
    router_root = APP_ROOT / "presentation" / "routers"
    for path in _python_files(router_root):
        tree = _parse(path)
        package = _package_of(path)
        module_aliases, symbol_aliases = _import_aliases(tree, package)
        for lineno, target in _iter_imports(tree, package):
            if _is_relative_to(target, "sqlalchemy"):
                violations.append(
                    _violation(
                        path,
                        lineno,
                        f"INV-06-03/INV-003-01: SQLAlchemy запрещён в роутерах: {target}",
                    )
                )
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                session_call = _session_sql_call(node, module_aliases, symbol_aliases)
                if session_call is not None:
                    violations.append(
                        _violation(
                            path,
                            node.lineno,
                            f"INV-06-03/INV-003-01: SQL-вызов в роутере: {session_call}",
                        )
                    )
        violations.extend(_sql_literal_violations(path, tree, "INV-06-03/INV-003-01"))
    return violations


def _core_sql_violations() -> list[str]:
    violations: list[str] = []
    for layer in CORE_LAYERS:
        for path in _python_files(APP_ROOT / layer):
            tree = _parse(path)
            package = _package_of(path)
            module_aliases, symbol_aliases = _import_aliases(tree, package)
            for lineno, target in _iter_imports(tree, package):
                if target.startswith("sqlalchemy") and target.endswith(".text"):
                    violations.append(
                        _violation(
                            path,
                            lineno,
                            "INV-06-03: SQLAlchemy text() запрещён в domain/application",
                        )
                    )
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                resolved = _resolve_name(node.func, module_aliases, symbol_aliases)
                if (
                    resolved is not None
                    and resolved.startswith("sqlalchemy")
                    and resolved.endswith(".text")
                ):
                    violations.append(
                        _violation(
                            path,
                            node.lineno,
                            "INV-06-03: SQLAlchemy text() запрещён в domain/application",
                        )
                    )
            violations.extend(_sql_literal_violations(path, tree, "INV-06-03"))
    return violations


def _assert_no_violations(violations: list[str], invariant: str) -> None:
    assert not violations, f"Нарушен {invariant}:\n" + "\n".join(violations)


def test_core_layers_do_not_import_outer_layers() -> None:
    _assert_no_violations(_core_layer_violations(), "INV-G01 (границы слоёв)")


def test_app_does_not_use_forbidden_primitives() -> None:
    _assert_no_violations(_forbidden_usage_violations(), "INV-G04/G05/G06/G09/G15")


def test_app_does_not_use_naive_datetime() -> None:
    _assert_no_violations(_naive_datetime_violations(), "INV-G17 (naive datetime)")


def test_routers_do_not_contain_sql() -> None:
    _assert_no_violations(_router_sql_violations(), "INV-06-03/INV-003-01 (SQL в роутерах)")


def test_core_layers_do_not_contain_sql() -> None:
    _assert_no_violations(_core_sql_violations(), "INV-06-03 (SQL в domain/application)")
