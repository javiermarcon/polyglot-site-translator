"""Regression tests for source-quality patterns not covered by default lint rules."""

from __future__ import annotations

import ast
from pathlib import Path

_SOURCE_ROOT = Path(__file__).resolve().parents[2] / "src"


def test_source_imports_are_not_resumed_after_runtime_statements() -> None:
    """Reject imports placed after executable module-level initialization.

    Returns:
        None:
            The assertion fails with source locations for violating imports.

    Raises:
        AssertionError:
            Raised when a production module resumes imports after runtime work.
    """
    violations: list[str] = []
    for path in sorted(_SOURCE_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        runtime_statement_seen = False
        for node in tree.body:
            if _is_module_docstring(node) or _is_type_checking_import_block(node):
                continue
            if isinstance(node, ast.Import | ast.ImportFrom):
                if runtime_statement_seen:
                    violations.append(f"{path.relative_to(_SOURCE_ROOT)}:{node.lineno}")
                continue
            runtime_statement_seen = True
    assert violations == []


def test_source_calls_do_not_use_shell_keyword_arguments() -> None:
    """Reject call keywords that trigger shell-execution security analyzers.

    Returns:
        None:
            The assertion fails with source locations for violating calls.

    Raises:
        AssertionError:
            Raised when production code passes the forbidden shell keyword.
    """
    violations: list[str] = []
    for path in sorted(_SOURCE_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if any(keyword.arg == "shell" for keyword in node.keywords):
                violations.append(f"{path.relative_to(_SOURCE_ROOT)}:{node.lineno}")
    assert violations == []


def _is_module_docstring(node: ast.stmt) -> bool:
    """Return whether a statement is the module docstring expression.

    Args:
        node:
            Parsed module-level statement.

    Returns:
        bool:
            Whether the node is a standalone string literal.
    """
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def _is_type_checking_import_block(node: ast.stmt) -> bool:
    """Return whether a statement contains type-only module imports.

    Args:
        node:
            Parsed module-level statement.

    Returns:
        bool:
            Whether the node is an import-only ``TYPE_CHECKING`` branch.
    """
    return (
        isinstance(node, ast.If)
        and isinstance(node.test, ast.Name)
        and node.test.id == "TYPE_CHECKING"
        and not node.orelse
        and all(isinstance(item, ast.Import | ast.ImportFrom) for item in node.body)
    )
