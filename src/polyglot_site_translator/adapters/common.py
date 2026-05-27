"""Shared filesystem helpers for framework adapters."""

from __future__ import annotations

from pathlib import Path

from polyglot_site_translator.domain.sync.scope import SyncFilterSpec, SyncFilterType


def find_first_level_file(project_path: Path, filename: str) -> Path | None:
    """Return the first matching file found at the project root or one level below.

    Args:
        project_path:
            Value supplied to this callable.
        filename:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    root_candidate = project_path / filename
    if root_candidate.is_file():
        return root_candidate
    for child in project_path.iterdir():
        candidate = child / filename
        if child.is_dir() and candidate.is_file():
            return candidate
    return None


def find_first_level_directory(project_path: Path, dirname: str) -> Path | None:
    """Return the first matching directory found at the project root or one level below.

    Args:
        project_path:
            Value supplied to this callable.
        dirname:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    root_candidate = project_path / dirname
    if root_candidate.is_dir():
        return root_candidate
    for child in project_path.iterdir():
        candidate = child / dirname
        if child.is_dir() and candidate.is_dir():
            return candidate
    return None


def read_text_if_present(path: Path) -> str:
    """Read a text file if possible and return an empty string otherwise.

    Args:
        path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""
    except UnicodeDecodeError:
        return ""


def python_project_sync_excludes() -> tuple[SyncFilterSpec, ...]:
    """Return shared sync exclusions for Python framework project trees.

    Returns:
        tuple[SyncFilterSpec, ...]:
            Virtual-environment, bytecode, and development-cache directories
            that Django and Flask projects must not synchronize.
    """
    return (
        SyncFilterSpec(
            relative_path=".venv",
            filter_type=SyncFilterType.DIRECTORY,
            description="Project virtual environment.",
        ),
        SyncFilterSpec(
            relative_path="venv",
            filter_type=SyncFilterType.DIRECTORY,
            description="Project virtual environment.",
        ),
        SyncFilterSpec(
            relative_path="__pycache__",
            filter_type=SyncFilterType.DIRECTORY,
            description="Python bytecode cache.",
        ),
        SyncFilterSpec(
            relative_path=".mypy_cache",
            filter_type=SyncFilterType.DIRECTORY,
            description="mypy cache.",
        ),
        SyncFilterSpec(
            relative_path=".pytest_cache",
            filter_type=SyncFilterType.DIRECTORY,
            description="pytest cache.",
        ),
    )


def new_detection_evidence(
    project_path: Path,
) -> tuple[list[str], list[str], list[str], list[str], int]:
    """Create mutable evidence accumulators for one adapter inspection.

    Args:
        project_path:
            Root path being inspected by a framework adapter.

    Returns:
        tuple[list[str], list[str], list[str], list[str], int]:
            Evidence, relevant paths, configuration files, warnings and the
            initial confidence value.
    """
    return [], [str(project_path)], [], [], 0
