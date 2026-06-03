"""Shared bounded subprocess execution for infrastructure strategies."""

from __future__ import annotations

from pathlib import Path
import subprocess

CAPTURED_COMMAND_ERRORS = (
    OSError,
    subprocess.CalledProcessError,
    subprocess.TimeoutExpired,
)


def run_captured_command(
    *,
    command: tuple[str, ...],
    cwd: Path,
    timeout_seconds: float,
) -> tuple[str, str]:
    """Run one argument-vector subprocess with captured output and timeout.

    Args:
        command:
            Argument-vector command to execute without shell interpolation.
        cwd:
            Explicit subprocess working directory.
        timeout_seconds:
            Maximum seconds allowed before termination.

    Returns:
        tuple[str, str]:
            Captured standard output and standard error.

    Raises:
        OSError:
            Raised when the process cannot start.
        subprocess.CalledProcessError:
            Raised for non-zero command exits.
        subprocess.TimeoutExpired:
            Raised when command execution exceeds its timeout.
    """
    completed = subprocess.run(
        command,
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
    )
    return completed.stdout, completed.stderr
