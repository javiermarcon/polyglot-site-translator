"""Framework-aware infrastructure strategies for PO-to-MO compilation."""

from __future__ import annotations

import logging
from pathlib import Path
import subprocess
import sys
from typing import Protocol

from polyglot_site_translator.domain.po_processing.contracts import (
    POCatalogRepository,
    POCompilationStrategy,
)
from polyglot_site_translator.domain.po_processing.errors import (
    POProcessingCompilationError,
)
from polyglot_site_translator.domain.po_processing.models import (
    POCompilationFailure,
    POFileData,
)
from polyglot_site_translator.domain.site_registry.models import RegisteredSite

LOGGER = logging.getLogger(__name__)
_DEFAULT_COMPILEMESSAGES_TIMEOUT_SECONDS = 120.0


class CommandRunner(Protocol):
    """Callable boundary for bounded subprocess execution.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __call__(
        self,
        *,
        command: tuple[str, ...],
        cwd: Path,
        timeout_seconds: float,
    ) -> None:
        """Run one command with a bounded timeout.

        Args:
            self:
                Value supplied to this callable.
            command:
                Argument-vector command to execute.
            cwd:
                Working directory for the subprocess.
            timeout_seconds:
                Maximum seconds allowed before termination.

        Returns:
            None.
        """


class RepositoryMOCompilationStrategy:
    """Compile MO files through the shared PO repository contract.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    @staticmethod
    def compile_mo_files(
        *,
        site: RegisteredSite,
        files: tuple[POFileData, ...],
        fallback_repository: POCatalogRepository,
    ) -> tuple[int, list[POCompilationFailure]]:
        """Compile selected catalogs through the shared repository contract.

        Args:
            site:
                Site currently being processed. It is accepted to implement
                the common strategy interface; no framework-specific behavior
                is applied by this strategy.
            files:
                Selected PO catalogs requiring sibling MO artifacts.
            fallback_repository:
                Repository owning the common per-file compiler.

        Returns:
            tuple[int, list[POCompilationFailure]]:
                Count of compiled artifacts and structured per-file failures.

        Side Effects:
            Emits a debug-level diagnostic identifying the selected generic
            strategy before delegating compilation to the repository.
        """
        LOGGER.debug(
            "Compiling MO files with the shared repository strategy for site '%s'.",
            site.id,
        )
        return compile_with_repository(
            repository=fallback_repository,
            files=files,
        )


class DjangoCompileMessagesStrategy:
    """Compile Django PO catalogs through ``manage.py compilemessages``.

    Attributes:
        timeout_seconds:
            Bounded subprocess timeout used for ``compilemessages``.
    """

    def __init__(
        self,
        *,
        command_runner: CommandRunner | None = None,
        timeout_seconds: float = _DEFAULT_COMPILEMESSAGES_TIMEOUT_SECONDS,
    ) -> None:
        """Store subprocess execution dependencies for Django compilation.

        Args:
            self:
                Value supplied to this callable.
            command_runner:
                Optional runner used by tests to observe command execution.
            timeout_seconds:
                Maximum seconds allowed for ``compilemessages`` execution.

        Returns:
            None.
        """
        self.timeout_seconds = timeout_seconds
        self._command_runner = command_runner or _run_command

    def compile_mo_files(
        self,
        *,
        site: RegisteredSite,
        files: tuple[POFileData, ...],
        fallback_repository: POCatalogRepository,
    ) -> tuple[int, list[POCompilationFailure]]:
        """Compile Django catalogs and fall back to the shared compiler on failure.

        Args:
            self:
                Value supplied to this callable.
            site:
                Django site whose workspace should contain ``manage.py``.
            files:
                Selected PO files used for reporting the compiled count.
            fallback_repository:
                Shared repository compiler used when Django compilation fails.

        Returns:
            Tuple with compiled selected-file count and file-level failures.
        """
        manage_py = Path(site.local_path) / "manage.py"
        if not manage_py.is_file():
            return compile_with_repository(
                repository=fallback_repository,
                files=files,
            )
        command = (sys.executable, str(manage_py), "compilemessages")
        try:
            self._command_runner(
                command=command,
                cwd=Path(site.local_path),
                timeout_seconds=self.timeout_seconds,
            )
        except (
            OSError,
            subprocess.CalledProcessError,
            subprocess.TimeoutExpired,
        ) as error:
            LOGGER.warning(
                "Django compilemessages failed for site '%s'; falling back to "
                "shared polib MO compilation; reason=%s",
                site.id,
                _format_command_failure(error),
            )
            return compile_with_repository(
                repository=fallback_repository,
                files=files,
            )
        return len(files), []


class FrameworkMOCompilationStrategyResolver:
    """Resolve framework-specific MO compilation strategies.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(self) -> None:
        """Initialize reusable stateless strategy instances.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            None.
        """
        self._shared_strategy = RepositoryMOCompilationStrategy()
        self._django_strategy = DjangoCompileMessagesStrategy()

    def resolve(self, framework_type: str) -> POCompilationStrategy:
        """Return the MO compilation strategy for a framework type.

        Args:
            self:
                Value supplied to this callable.
            framework_type:
                Persisted framework type for the site.

        Returns:
            Django strategy for Django projects; shared strategy otherwise.
        """
        if framework_type.strip().lower() == "django":
            return self._django_strategy
        return self._shared_strategy


def compile_with_repository(
    *,
    repository: POCatalogRepository,
    files: tuple[POFileData, ...],
) -> tuple[int, list[POCompilationFailure]]:
    """Compile selected files with the shared repository compiler.

    Args:
        repository:
            Repository that owns per-file PO-to-MO compilation.
        files:
            Selected PO files to compile.

    Returns:
        Tuple with compiled-file count and file-level failures.
    """
    compiled = 0
    failures: list[POCompilationFailure] = []
    for file_data in files:
        try:
            repository.compile_mo_file(file_data)
        except POProcessingCompilationError as error:
            failures.append(
                POCompilationFailure(
                    relative_path=file_data.relative_path,
                    locale=file_data.locale,
                    mo_path=str(Path(file_data.relative_path).with_suffix(".mo")),
                    error_message=str(error),
                )
            )
            continue
        compiled += 1
    return compiled, failures


def _run_command(
    *,
    command: tuple[str, ...],
    cwd: Path,
    timeout_seconds: float,
) -> None:
    """Run one bounded subprocess command.

    Args:
        command:
            Argument-vector command to execute.
        cwd:
            Working directory for the subprocess.
        timeout_seconds:
            Maximum seconds allowed before termination.

    Returns:
        None.

    Raises:
        OSError:
            Raised when the process cannot be started.
        subprocess.CalledProcessError:
            Raised when the command exits with a non-zero status.
        subprocess.TimeoutExpired:
            Raised when the timeout is reached.
    """
    subprocess.run(
        command,
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
    )


def _format_command_failure(
    error: OSError | subprocess.CalledProcessError | subprocess.TimeoutExpired,
) -> str:
    """Return a concise operator-facing subprocess failure reason.

    Args:
        error:
            Concrete process-start, non-zero exit, or timeout failure raised by
            the Django ``compilemessages`` command runner.

    Returns:
        Human-readable reason that prefers captured subprocess stderr/stdout
        over Python's wrapper traceback.
    """
    if isinstance(error, subprocess.CalledProcessError):
        detail = _captured_process_detail(stderr=error.stderr, stdout=error.output)
        if detail:
            return f"command exited with status {error.returncode}; {detail}"
        return f"command exited with status {error.returncode}"
    if isinstance(error, subprocess.TimeoutExpired):
        detail = _captured_process_detail(stderr=error.stderr, stdout=error.output)
        if detail:
            return f"command timed out after {error.timeout} seconds; {detail}"
        return f"command timed out after {error.timeout} seconds"
    return str(error)


def _captured_process_detail(
    *,
    stderr: str | bytes | None,
    stdout: str | bytes | None,
) -> str:
    """Extract the most useful captured process output line.

    Args:
        stderr:
            Captured standard error, when available.
        stdout:
            Captured standard output, when available.

    Returns:
        A prefixed final non-empty stderr or stdout line. Empty captured output
        returns an empty string.
    """
    stderr_line = _last_non_empty_output_line(stderr)
    if stderr_line:
        return f"stderr={stderr_line}"
    stdout_line = _last_non_empty_output_line(stdout)
    if stdout_line:
        return f"stdout={stdout_line}"
    return ""


def _last_non_empty_output_line(output: str | bytes | None) -> str:
    """Return the final non-empty line from captured process output.

    Args:
        output:
            Captured process output as text, bytes, or ``None``.

    Returns:
        Final stripped non-empty line, or an empty string when there is no
        useful output.
    """
    if output is None:
        return ""
    text = output.decode(errors="replace") if isinstance(output, bytes) else output
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return ""
    return lines[-1]
