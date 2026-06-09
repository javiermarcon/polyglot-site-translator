"""Unit tests for framework-specific PO compilation strategies."""

from __future__ import annotations

import inspect
import logging
from pathlib import Path
import subprocess
from subprocess import CalledProcessError, TimeoutExpired
from typing import override

import polib
import pytest

from polyglot_site_translator.domain.po_processing.errors import (
    POProcessingCompilationError,
)
from polyglot_site_translator.domain.po_processing.models import POFileData
from polyglot_site_translator.domain.site_registry.models import (
    RegisteredSite,
    SiteProject,
)
from polyglot_site_translator.infrastructure.po_compilation import (
    DjangoCompileMessagesStrategy,
    FrameworkMOCompilationStrategyResolver,
    RepositoryMOCompilationStrategy,
    _run_command,
    compile_with_repository,
    format_command_failure,
)
from polyglot_site_translator.infrastructure.po_files import PolibPOCatalogRepository


class RecordingRunner:
    """Record command execution requests for strategy unit tests.

    Attributes:
        calls:
            Captured command, working directory, and timeout values.
        failure:
            Optional concrete subprocess failure raised by the runner.
    """

    def __init__(
        self,
        failure: CalledProcessError | TimeoutExpired | OSError | None = None,
    ) -> None:
        """Initialize runner state used by the tests.

        Args:
            failure:
                Optional subprocess failure to raise when invoked.

        Returns:
            None.
        """
        self.calls: list[tuple[tuple[str, ...], Path, float]] = []
        self.failure = failure

    def __call__(
        self,
        *,
        command: tuple[str, ...],
        cwd: Path,
        timeout_seconds: float,
    ) -> None:
        """Record one command invocation and optionally raise a failure.

        Args:
            command:
                Argument-vector command requested by the strategy.
            cwd:
                Directory where the command should run.
            timeout_seconds:
                Bounded execution timeout.

        Returns:
            None.

        Raises:
            CalledProcessError:
                Raised when ``failure`` contains that concrete error.
            TimeoutExpired:
                Raised when ``failure`` contains that concrete error.
        """
        self.calls.append((command, cwd, timeout_seconds))
        if self.failure is not None:
            raise self.failure


def test_django_strategy_runs_manage_py_compilemessages(tmp_path: Path) -> None:
    """Verify Django projects compile messages through ``manage.py``.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None.
    """
    manage_py = tmp_path / "manage.py"
    manage_py.write_text("print('manage')\n", encoding="utf-8")
    po_file = _write_po(tmp_path / "locale" / "es" / "LC_MESSAGES" / "django.po")
    runner = RecordingRunner()
    strategy = DjangoCompileMessagesStrategy(command_runner=runner)

    compiled, failures = strategy.compile_mo_files(
        site=_build_site(tmp_path, framework_type="django"),
        files=(_build_po_file_data(po_file, tmp_path),),
        fallback_repository=PolibPOCatalogRepository(),
    )

    command, cwd, timeout_seconds = runner.calls[0]
    assert compiled == 1
    assert failures == []
    assert cwd == tmp_path
    assert command[-2:] == (str(manage_py), "compilemessages")
    assert timeout_seconds > 0


def test_django_strategy_falls_back_to_polib_when_compilemessages_fails(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify Django compilation falls back to the shared polib strategy.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.
        caplog:
            Captured log records fixture.

    Returns:
        None.
    """
    (tmp_path / "manage.py").write_text("print('manage')\n", encoding="utf-8")
    po_file = _write_po(tmp_path / "locale" / "es" / "LC_MESSAGES" / "django.po")
    runner = RecordingRunner(
        failure=CalledProcessError(
            returncode=1,
            cmd=("python", "manage.py"),
            stderr=(
                "Traceback (most recent call last):\n"
                "ModuleNotFoundError: No module named 'django'\n"
            ),
        )
    )
    strategy = DjangoCompileMessagesStrategy(command_runner=runner)

    with caplog.at_level(logging.WARNING):
        compiled, failures = strategy.compile_mo_files(
            site=_build_site(tmp_path, framework_type="django"),
            files=(_build_po_file_data(po_file, tmp_path),),
            fallback_repository=PolibPOCatalogRepository(),
        )

    assert compiled == 1
    assert failures == []
    assert po_file.with_suffix(".mo").exists()
    assert "ModuleNotFoundError: No module named 'django'" in caplog.text
    assert "subprocess.CalledProcessError" not in caplog.text


@pytest.mark.parametrize(
    "failure",
    [
        TimeoutExpired(cmd=("python", "manage.py", "compilemessages"), timeout=1.0),
        OSError("cannot execute manage.py"),
    ],
)
def test_django_strategy_falls_back_for_timeout_and_process_start_errors(
    tmp_path: Path,
    failure: TimeoutExpired | OSError,
) -> None:
    """Verify Django fallback handles timeout and process-start failures.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.
        failure:
            Concrete subprocess failure raised by the runner.

    Returns:
        None.
    """
    (tmp_path / "manage.py").write_text("print('manage')\n", encoding="utf-8")
    po_file = _write_po(tmp_path / "locale" / "es" / "LC_MESSAGES" / "django.po")
    runner = RecordingRunner(failure=failure)
    strategy = DjangoCompileMessagesStrategy(command_runner=runner)

    compiled, failures = strategy.compile_mo_files(
        site=_build_site(tmp_path, framework_type="django"),
        files=(_build_po_file_data(po_file, tmp_path),),
        fallback_repository=PolibPOCatalogRepository(),
    )

    assert compiled == 1
    assert failures == []
    assert len(runner.calls) == 1
    assert po_file.with_suffix(".mo").exists()


def test_django_strategy_reports_fallback_compilation_failures(
    tmp_path: Path,
) -> None:
    """Verify fallback failures are returned as file-level compilation failures.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None.
    """
    (tmp_path / "manage.py").write_text("print('manage')\n", encoding="utf-8")
    po_file = _write_po(tmp_path / "locale" / "es" / "LC_MESSAGES" / "django.po")
    runner = RecordingRunner(
        failure=CalledProcessError(returncode=1, cmd=("python", "manage.py"))
    )
    strategy = DjangoCompileMessagesStrategy(command_runner=runner)
    repository = FailingCompileRepository()

    compiled, failures = strategy.compile_mo_files(
        site=_build_site(tmp_path, framework_type="django"),
        files=(_build_po_file_data(po_file, tmp_path),),
        fallback_repository=repository,
    )

    assert compiled == 0
    assert len(failures) == 1
    assert failures[0].relative_path == "locale/es/LC_MESSAGES/django.po"
    assert failures[0].mo_path == "locale/es/LC_MESSAGES/django.mo"


def test_django_strategy_falls_back_when_manage_py_is_missing(
    tmp_path: Path,
) -> None:
    """Verify Django strategy uses the shared compiler without ``manage.py``.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None.
    """
    po_file = _write_po(tmp_path / "locale" / "es" / "LC_MESSAGES" / "django.po")
    runner = RecordingRunner()
    strategy = DjangoCompileMessagesStrategy(command_runner=runner)

    compiled, failures = strategy.compile_mo_files(
        site=_build_site(tmp_path, framework_type="django"),
        files=(_build_po_file_data(po_file, tmp_path),),
        fallback_repository=PolibPOCatalogRepository(),
    )

    assert compiled == 1
    assert failures == []
    assert runner.calls == []
    assert po_file.with_suffix(".mo").exists()


def test_repository_strategy_delegates_to_shared_repository_compiler(
    tmp_path: Path,
) -> None:
    """Verify the shared strategy compiles through the repository contract.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None.
    """
    po_file = _write_po(tmp_path / "locale" / "messages-es.po")
    strategy = RepositoryMOCompilationStrategy()

    compiled, failures = strategy.compile_mo_files(
        site=_build_site(tmp_path, framework_type="wordpress"),
        files=(_build_po_file_data(po_file, tmp_path),),
        fallback_repository=PolibPOCatalogRepository(),
    )

    assert compiled == 1
    assert failures == []
    assert po_file.with_suffix(".mo").exists()


def test_repository_strategy_exposes_stateless_compilation_as_staticmethod() -> None:
    """Verify the shared compilation strategy declares its stateless boundary.

    Returns:
        None:
            The assertion prevents instance-independent implementation drift.
    """
    method = inspect.getattr_static(
        RepositoryMOCompilationStrategy,
        "compile_mo_files",
    )

    assert isinstance(method, staticmethod)


def test_compile_with_repository_reports_per_file_failures(tmp_path: Path) -> None:
    """Verify the shared compiler returns structured file-level failures.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None.
    """
    po_file = _write_po(tmp_path / "locale" / "messages-es.po")

    compiled, failures = compile_with_repository(
        repository=FailingCompileRepository(),
        files=(_build_po_file_data(po_file, tmp_path),),
    )

    assert compiled == 0
    assert len(failures) == 1
    assert failures[0].locale == "es"
    assert "forced compile failure" in failures[0].error_message


def test_framework_compilation_resolver_uses_django_strategy_for_django() -> None:
    """Verify the default resolver maps Django to the Django compiler.

    Returns:
        None.
    """
    resolver = FrameworkMOCompilationStrategyResolver()

    strategy = resolver.resolve("  DJANGO  ")

    assert isinstance(strategy, DjangoCompileMessagesStrategy)


def test_framework_compilation_resolver_uses_shared_strategy_by_default() -> None:
    """Verify non-Django frameworks keep the shared repository compiler.

    Returns:
        None.
    """
    resolver = FrameworkMOCompilationStrategyResolver()

    strategy = resolver.resolve("flask")

    assert not isinstance(strategy, DjangoCompileMessagesStrategy)


def test_format_command_failure_prefers_last_stderr_line() -> None:
    """Verify subprocess warnings report the captured command stderr.

    Returns:
        None.
    """
    error = CalledProcessError(
        returncode=1,
        cmd=("python", "manage.py", "compilemessages"),
        stderr=(
            "Traceback (most recent call last):\n"
            "ModuleNotFoundError: No module named 'django'\n"
        ),
    )

    assert format_command_failure(error) == (
        "command exited with status 1; stderr="
        "ModuleNotFoundError: No module named 'django'"
    )


def test_format_command_failure_uses_stdout_when_stderr_is_empty() -> None:
    """Verify subprocess warnings fall back to captured stdout.

    Returns:
        None.
    """
    error = CalledProcessError(
        returncode=2,
        cmd=("python", "manage.py", "compilemessages"),
        output="compilemessages failed\n",
    )

    assert format_command_failure(error) == (
        "command exited with status 2; stdout=compilemessages failed"
    )


def test_format_command_failure_reports_exit_status_without_captured_output() -> None:
    """Verify subprocess warnings keep status when no output was captured.

    Returns:
        None.
    """
    error = CalledProcessError(
        returncode=3,
        cmd=("python", "manage.py", "compilemessages"),
        stderr="\n",
    )

    assert format_command_failure(error) == "command exited with status 3"


def test_format_command_failure_reports_timeout_and_start_errors() -> None:
    """Verify subprocess warnings report timeout and process start failures.

    Returns:
        None.
    """
    timeout = TimeoutExpired(
        cmd=("python", "manage.py", "compilemessages"),
        timeout=1.5,
        stderr=b"still compiling\n",
    )
    start_error = OSError("cannot execute manage.py")

    assert format_command_failure(timeout) == (
        "command timed out after 1.5 seconds; stderr=still compiling"
    )
    assert format_command_failure(start_error) == "cannot execute manage.py"


def test_run_command_uses_bounded_argument_list_subprocess(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify the subprocess runner uses explicit arguments and timeout.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.
        monkeypatch:
            Pytest monkeypatch fixture.

    Returns:
        None.
    """
    calls: list[dict[str, object]] = []

    def fake_run(
        command: tuple[str, ...],
        **kwargs: object,
    ) -> subprocess.CompletedProcess[str]:
        """Record subprocess arguments passed by the runner.

        Args:
            command:
                Argument-vector command.
            kwargs:
                Keyword arguments passed to ``subprocess.run``.

        Returns:
            Completed subprocess result consumed by the shared runner.
        """
        calls.append(
            {
                "command": command,
                "cwd": kwargs["cwd"],
                "check": kwargs["check"],
                "capture_output": kwargs["capture_output"],
                "text": kwargs["text"],
                "timeout": kwargs["timeout"],
            }
        )
        return subprocess.CompletedProcess(command, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    _run_command(
        command=("python", "manage.py", "compilemessages"),
        cwd=tmp_path,
        timeout_seconds=3.5,
    )

    assert calls == [
        {
            "command": ("python", "manage.py", "compilemessages"),
            "cwd": tmp_path,
            "check": True,
            "capture_output": True,
            "text": True,
            "timeout": 3.5,
        }
    ]


def test_run_command_propagates_subprocess_failures(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify the subprocess runner lets concrete process errors propagate.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.
        monkeypatch:
            Pytest monkeypatch fixture.

    Returns:
        None.

    Raises:
        CalledProcessError:
            Expected from the fake subprocess runner and captured by pytest.
    """

    def failing_run(command: tuple[str, ...], **kwargs: object) -> None:
        """Raise a concrete subprocess error for runner propagation tests.

        Args:
            command:
                Argument-vector command.
            kwargs:
                Keyword arguments passed to ``subprocess.run``.

        Returns:
            None.

        Raises:
            CalledProcessError:
                Always raised to verify propagation.
        """
        raise CalledProcessError(returncode=2, cmd=command)

    monkeypatch.setattr(subprocess, "run", failing_run)

    with pytest.raises(CalledProcessError):
        _run_command(
            command=("python", "manage.py", "compilemessages"),
            cwd=tmp_path,
            timeout_seconds=3.5,
        )


class FailingCompileRepository(PolibPOCatalogRepository):
    """Repository test double that always fails MO compilation.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    @override
    def compile_mo_file(self, file_data: POFileData) -> None:
        """Raise a concrete PO compilation failure for one file.

        Args:
            self:
                Value supplied to this callable.
            file_data:
                PO file whose compilation should fail.

        Returns:
            None.

        Raises:
            POProcessingCompilationError:
                Always raised for this test double.
        """
        msg = f"forced compile failure for {file_data.relative_path}"
        raise POProcessingCompilationError(msg)


def _write_po(path: Path) -> Path:
    """Create a minimal PO file for compilation strategy tests.

    Args:
        path:
            PO file path to write.

    Returns:
        The written path.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    po_file = polib.POFile()
    po_file.metadata = {"Language": "es"}
    po_file.append(polib.POEntry(msgid="Save", msgstr="Guardar"))
    po_file.save(str(path))
    return path


def _build_po_file_data(path: Path, workspace: Path) -> POFileData:
    """Build domain file data for one test PO path.

    Args:
        path:
            Absolute PO path.
        workspace:
            Workspace root used to compute the relative path.

    Returns:
        Domain file data for strategy invocation.
    """
    return POFileData(
        source_path=str(path),
        relative_path=str(path.relative_to(workspace)),
        locale="es",
        family_key="django",
        nplurals=2,
        entries=(),
    )


def _build_site(workspace: Path, *, framework_type: str) -> RegisteredSite:
    """Build a registered site for strategy tests.

    Args:
        workspace:
            Local workspace root.
        framework_type:
            Framework type assigned to the site.

    Returns:
        Registered site with MO compilation enabled.
    """
    return RegisteredSite(
        project=SiteProject(
            id="site",
            name="Site",
            framework_type=framework_type,
            local_path=str(workspace),
            default_locale="es",
            is_active=True,
        ),
        remote_connection=None,
    )
