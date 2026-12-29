"""Calls go one way: app -> core -> clients and db."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent

WEB = {"fastapi", "starlette", "uvicorn"}
FORBIDDEN = {
    "app": {"clients", "db"},
    "core": {"app", *WEB},
    "clients": {"app", "core", "db", *WEB},
    "db": {"app", "core", "clients", *WEB},
}


def imported_packages(file: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


@pytest.mark.parametrize("package", FORBIDDEN)
def test_imports_go_one_way(package):
    for file in (ROOT / package).rglob("*.py"):
        wrong = imported_packages(file) & FORBIDDEN[package]
        assert not wrong, f"{file.name} must not import {wrong}"


def test_private_files_are_ignored_by_git():
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert {".env", "data/", "private/"} <= set(ignored)
