"""Framework-specific catalog preparation for source-audit PO generation."""

from __future__ import annotations

import logging
from pathlib import Path
import sys
from typing import Protocol

from polyglot_site_translator.domain.site_registry.models import RegisteredSite
from polyglot_site_translator.domain.source_audit.contracts import (
    SourceCatalogGenerationStrategy,
)
from polyglot_site_translator.domain.source_audit.models import (
    SourceCatalogCommandResult,
)
from polyglot_site_translator.infrastructure.po_compilation import (
    format_command_failure,
)
from polyglot_site_translator.infrastructure.subprocess_commands import (
    CAPTURED_COMMAND_ERRORS,
    run_captured_command,
)

_DEFAULT_MAKEMESSAGES_TIMEOUT_SECONDS = 120.0
_DJANGO_MESSAGES_DOMAIN = "django"
LOGGER = logging.getLogger(__name__)


class MakeMessagesCommandRunner(Protocol):
    """Callable boundary for bounded Django makemessages execution.

    Attributes:
        None:
            This protocol declares behavior only.
    """

    def __call__(
        self,
        *,
        command: tuple[str, ...],
        cwd: Path,
        timeout_seconds: float,
    ) -> tuple[str, str]:
        """Execute one bounded command and return captured output.

        Args:
            self:
                Runner implementation.
            command:
                Argument-vector command.
            cwd:
                Project working directory.
            timeout_seconds:
                Maximum execution seconds.

        Returns:
            tuple[str, str]:
                Captured stdout and stderr.
        """


class NoOpSourceCatalogGenerationStrategy:
    """Leave framework catalog preparation to shared PO insertion.

    Attributes:
        None:
            This strategy is stateless.
    """

    @staticmethod
    def prepare_catalogs(
        *,
        site: RegisteredSite,
        locales: tuple[str, ...],
        dry_run: bool,
    ) -> tuple[SourceCatalogCommandResult, ...]:
        """Return no command results for frameworks without preparatory tools.

        Args:
            site:
                Site accepted by the shared strategy contract.
            locales:
                Locale list accepted by the shared strategy contract.
            dry_run:
                Dry-run state accepted by the shared strategy contract.

        Returns:
            tuple[SourceCatalogCommandResult, ...]:
                Empty command result tuple.

        Side Effects:
            Does not execute subprocesses or write filesystem content.
        """
        LOGGER.debug(
            "Shared PO insertion requires no framework command for %s: %s, dry_run=%s",
            site.id,
            locales,
            dry_run,
        )
        return ()


class DjangoMakeMessagesStrategy:
    """Prepare Django catalogs through bounded ``manage.py makemessages`` calls.

    Attributes:
        timeout_seconds:
            Maximum seconds allowed for each locale command.
    """

    def __init__(
        self,
        *,
        command_runner: MakeMessagesCommandRunner | None = None,
        timeout_seconds: float = _DEFAULT_MAKEMESSAGES_TIMEOUT_SECONDS,
    ) -> None:
        """Store Django command execution dependencies.

        Args:
            self:
                Strategy instance.
            command_runner:
                Optional runner injected for deterministic tests.
            timeout_seconds:
                Explicit per-locale subprocess timeout.

        Returns:
            None:
                Dependencies are stored for later preparation.
        """
        self.timeout_seconds = timeout_seconds
        self._command_runner = command_runner or _run_makemessages_command

    def prepare_catalogs(
        self,
        *,
        site: RegisteredSite,
        locales: tuple[str, ...],
        dry_run: bool,
    ) -> tuple[SourceCatalogCommandResult, ...]:
        """Attempt Django catalog extraction for each configured locale.

        Args:
            self:
                Strategy instance.
            site:
                Django project containing ``manage.py``.
            locales:
                Configured run locales passed to ``makemessages``.
            dry_run:
                Whether subprocess execution must be skipped.

        Returns:
            tuple[SourceCatalogCommandResult, ...]:
                Successful and failed per-locale command outcomes.
        """
        if dry_run:
            return ()
        project_path = Path(site.local_path)
        manage_py = project_path / "manage.py"
        return tuple(
            self._prepare_locale(
                manage_py=manage_py,
                project_path=project_path,
                locale=locale,
            )
            for locale in locales
        )

    def _prepare_locale(
        self,
        *,
        manage_py: Path,
        project_path: Path,
        locale: str,
    ) -> SourceCatalogCommandResult:
        """Execute one locale-specific Django makemessages command.

        Args:
            self:
                Strategy instance.
            manage_py:
                Expected Django management script path.
            project_path:
                Project working directory.
            locale:
                Locale passed to Django extraction.

        Returns:
            SourceCatalogCommandResult:
                Controlled command result.
        """
        command = (
            sys.executable,
            str(manage_py),
            "makemessages",
            "-l",
            locale,
            "--domain",
            _DJANGO_MESSAGES_DOMAIN,
        )
        if not manage_py.is_file():
            return SourceCatalogCommandResult(
                locale=locale,
                domain=_DJANGO_MESSAGES_DOMAIN,
                command=command,
                succeeded=False,
                detail=f"manage.py not found at '{manage_py}'.",
            )
        try:
            stdout, stderr = self._command_runner(
                command=command,
                cwd=project_path,
                timeout_seconds=self.timeout_seconds,
            )
        except CAPTURED_COMMAND_ERRORS as error:
            return SourceCatalogCommandResult(
                locale=locale,
                domain=_DJANGO_MESSAGES_DOMAIN,
                command=command,
                succeeded=False,
                detail=format_command_failure(error),
            )
        return SourceCatalogCommandResult(
            locale=locale,
            domain=_DJANGO_MESSAGES_DOMAIN,
            command=command,
            succeeded=True,
            detail=_command_output_detail(stdout=stdout, stderr=stderr),
        )


class FrameworkSourceCatalogGenerationStrategyResolver:
    """Resolve catalog preparation strategy from persisted framework type.

    Attributes:
        None:
            Strategy instances are stored privately.
    """

    def __init__(self) -> None:
        """Initialize reusable framework strategy instances.

        Returns:
            None:
                Resolver is ready for deterministic strategy selection.
        """
        self._django_strategy = DjangoMakeMessagesStrategy()
        self._shared_strategy = NoOpSourceCatalogGenerationStrategy()

    def resolve(self, framework_type: str) -> SourceCatalogGenerationStrategy:
        """Return Django makemessages or the shared no-op strategy.

        Args:
            self:
                Resolver instance.
            framework_type:
                Persisted framework key.

        Returns:
            SourceCatalogGenerationStrategy:
                Framework-specific or shared preparation strategy.
        """
        if framework_type.strip().lower() == "django":
            return self._django_strategy
        return self._shared_strategy


def _run_makemessages_command(
    *,
    command: tuple[str, ...],
    cwd: Path,
    timeout_seconds: float,
) -> tuple[str, str]:
    """Run one bounded Django makemessages subprocess.

    Args:
        command:
            Argument-vector command.
        cwd:
            Django project working directory.
        timeout_seconds:
            Explicit process timeout.

    Returns:
        tuple[str, str]:
            Captured stdout and stderr.

    Raises:
        OSError:
            Raised when the process cannot start.
        subprocess.CalledProcessError:
            Raised for non-zero command exits.
        subprocess.TimeoutExpired:
            Raised when command execution exceeds its timeout.
    """
    return run_captured_command(
        command=command,
        cwd=cwd,
        timeout_seconds=timeout_seconds,
    )


def _command_output_detail(*, stdout: str, stderr: str) -> str:
    """Return concise captured command output for structured reporting.

    Args:
        stdout:
            Captured standard output.
        stderr:
            Captured standard error.

    Returns:
        str:
            Final relevant output line or a success summary.
    """
    stderr_lines = tuple(line.strip() for line in stderr.splitlines() if line.strip())
    if stderr_lines:
        return f"stderr={stderr_lines[-1]}"
    stdout_lines = tuple(line.strip() for line in stdout.splitlines() if line.strip())
    if stdout_lines:
        return f"stdout={stdout_lines[-1]}"
    return "makemessages completed successfully."
