"""Layer dependency rule of docs/ARCHITECTURE.md (article X of the constitution).

The rule is checked on the source with the standard library's ast module, so
imports inside functions and under `if TYPE_CHECKING:` count too. Dynamic
imports with importlib are not detected; the project does not use them.
"""

import ast
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from textwrap import dedent

PACKAGE = "easyoptics"
SRC = Path(__file__).resolve().parents[1] / "src"

# docs/ARCHITECTURE.md, section "Capas de src/easyoptics/": the layers each
# layer may import. Imports inside the same layer are always allowed.
ALLOWED_LAYERS: dict[str, frozenset[str]] = {
    "domain": frozenset(),
    "application": frozenset({"domain"}),
    "infrastructure": frozenset({"domain"}),
    "presentation": frozenset({"application"}),
}
# The composition root may import every layer.
COMPOSITION_ROOT = "bootstrap"
# "Sin dependencias de frameworks": only the standard library besides itself.
STDLIB_ONLY_LAYER = "domain"


@dataclass(frozen=True, order=True)
class Violation:
    """An import, or a module, that breaks the rule."""

    path: str
    line: int
    target: str
    reason: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.target}: {self.reason}"


def module_name(path: Path, src: Path) -> str:
    parts = list(path.relative_to(src).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def layer_of(module: str) -> str | None:
    """Second component of an easyoptics module: its layer, or None for the root."""
    parts = module.split(".")
    return parts[1] if len(parts) > 1 else None


def imports(
    tree: ast.Module, module: str, is_package: bool
) -> Iterator[tuple[int, str]]:
    """Every imported module, as an absolute name, with its line."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                package = module if is_package else module.rpartition(".")[0]
                parts = package.split(".")
                base = ".".join(parts[: len(parts) - (node.level - 1)])
                target = f"{base}.{node.module}" if node.module else base
            else:
                target = node.module or ""
            yield node.lineno, target
            # `from easyoptics import domain` imports the layer itself.
            for alias in node.names:
                yield node.lineno, f"{target}.{alias.name}"


def find_violations(src: Path) -> list[Violation]:
    violations: set[Violation] = set()
    for path in sorted((src / PACKAGE).rglob("*.py")):
        module = module_name(path, src)
        layer = layer_of(module)
        shown = path.relative_to(src).as_posix()
        if layer is None or layer == COMPOSITION_ROOT:
            continue
        if layer not in ALLOWED_LAYERS:
            violations.add(
                Violation(shown, 1, module, "module outside the layers of the rule")
            )
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for line, target in imports(tree, module, path.name == "__init__.py"):
            top = target.split(".")[0]
            if top == PACKAGE:
                imported = layer_of(target)
                if imported in (None, layer) or imported in ALLOWED_LAYERS[layer]:
                    continue
                reason = f"{layer} may not import {imported}"
            elif layer == STDLIB_ONLY_LAYER and top not in sys.stdlib_module_names:
                reason = f"{layer} may only import the standard library"
            else:
                continue
            violations.add(Violation(shown, line, target, reason))
    return sorted(violations)


def test_source_follows_the_layer_rule() -> None:
    violations = find_violations(SRC)
    assert not violations, "\n".join(str(v) for v in violations)


def write_package(root: Path, files: dict[str, str]) -> None:
    for name, source in files.items():
        path = root / PACKAGE / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dedent(source), encoding="utf-8")


def test_rule_detects_every_kind_of_violation(tmp_path: Path) -> None:
    """Today only presentation exists, so the rule is proven on a fake package."""
    write_package(
        tmp_path,
        {
            "__init__.py": "",
            "bootstrap.py": """
                from easyoptics.domain import model
                from easyoptics.infrastructure import repo
                from easyoptics.presentation import api
            """,
            "domain/__init__.py": "",
            "domain/model.py": """
                from __future__ import annotations
                import dataclasses
                from . import ports
                import pydantic
                from easyoptics.application import use_case
            """,
            "domain/ports.py": "",
            "application/__init__.py": "",
            "application/use_case.py": """
                import sqlalchemy
                from easyoptics.domain import model
                from ..infrastructure import repo
            """,
            "infrastructure/__init__.py": "",
            "infrastructure/repo.py": """
                from easyoptics import presentation
            """,
            "presentation/__init__.py": "",
            "presentation/api.py": """
                from typing import TYPE_CHECKING
                from easyoptics.application import use_case

                if TYPE_CHECKING:
                    from easyoptics.bootstrap import serve_api

                def handler():
                    from easyoptics.domain.model import Thing
            """,
            "helpers.py": "",
        },
    )

    found = {(v.path, v.target, v.reason) for v in find_violations(tmp_path)}

    assert found == {
        (
            "easyoptics/domain/model.py",
            "pydantic",
            "domain may only import the standard library",
        ),
        (
            "easyoptics/domain/model.py",
            "easyoptics.application",
            "domain may not import application",
        ),
        (
            "easyoptics/domain/model.py",
            "easyoptics.application.use_case",
            "domain may not import application",
        ),
        (
            "easyoptics/application/use_case.py",
            "easyoptics.infrastructure",
            "application may not import infrastructure",
        ),
        (
            "easyoptics/application/use_case.py",
            "easyoptics.infrastructure.repo",
            "application may not import infrastructure",
        ),
        (
            "easyoptics/infrastructure/repo.py",
            "easyoptics.presentation",
            "infrastructure may not import presentation",
        ),
        (
            "easyoptics/presentation/api.py",
            "easyoptics.bootstrap",
            "presentation may not import bootstrap",
        ),
        (
            "easyoptics/presentation/api.py",
            "easyoptics.bootstrap.serve_api",
            "presentation may not import bootstrap",
        ),
        (
            "easyoptics/presentation/api.py",
            "easyoptics.domain.model",
            "presentation may not import domain",
        ),
        (
            "easyoptics/presentation/api.py",
            "easyoptics.domain.model.Thing",
            "presentation may not import domain",
        ),
        (
            "easyoptics/helpers.py",
            "easyoptics.helpers",
            "module outside the layers of the rule",
        ),
    }
