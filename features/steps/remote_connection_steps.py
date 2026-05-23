"""BDD steps for remote connection workflows."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
import tempfile
from typing import Any, NoReturn, Protocol, TypeVar, cast

import behave as behave_module  # type: ignore[import-untyped]

from polyglot_site_translator.bootstrap import create_frontend_shell
from polyglot_site_translator.domain.remote_connections.models import (
    RemoteConnectionConfig,
    RemoteConnectionConfigInput,
    RemoteConnectionTestResult,
    RemoteConnectionTypeDescriptor,
)
from polyglot_site_translator.domain.sync.models import (
    RemoteSyncFile,
    SyncProgressEvent,
)
from polyglot_site_translator.infrastructure.remote_connections.registry import (
    RemoteConnectionRegistry,
)
from polyglot_site_translator.infrastructure.settings import (
    build_default_settings_service,
)
from polyglot_site_translator.presentation.frontend_shell import FrontendShell
from polyglot_site_translator.presentation.runtime_wiring import (
    build_default_frontend_services,
)
from polyglot_site_translator.presentation.view_models import SiteEditorViewModel
from polyglot_site_translator.services.remote_connections import RemoteConnectionService

StepFunction = TypeVar("StepFunction", bound=Callable[..., object])

given = cast(
    Callable[[str], Callable[[StepFunction], StepFunction]], behave_module.given
)
when = cast(Callable[[str], Callable[[StepFunction], StepFunction]], behave_module.when)
then = cast(Callable[[str], Callable[[StepFunction], StepFunction]], behave_module.then)


def _raise_bdd_expectation_failure(location: str) -> NoReturn:
    """Raise an explicit Behave expectation failure.

    Args:
        location:
            Source location of the failed BDD expectation.

    Returns:
        value:
            This helper never returns; it always raises AssertionError.

    Raises:
        AssertionError:
            Raised every time this helper is called so Behave reports the
            step as failed without relying on optimized-away assertions.
    """
    message = f"BDD expectation failed at {location}."
    raise AssertionError(message)


@dataclass(frozen=True)
class StubRemoteConnectionProvider:
    """BDD helper for StubRemoteConnectionProvider.

    Attributes:
        descriptor:
            Documented attribute exposed by this type.
        result:
            Documented attribute exposed by this type.
    """

    descriptor: RemoteConnectionTypeDescriptor
    result: RemoteConnectionTestResult

    def test_connection(
        self,
        config: RemoteConnectionConfigInput,
    ) -> RemoteConnectionTestResult:
        """Verify connection.

        Args:
            self:
                Value supplied to this callable.
            config:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return RemoteConnectionTestResult(
            success=self.result.success,
            connection_type=config.connection_type,
            host=config.host,
            port=config.port,
            message=self.result.message,
            error_code=self.result.error_code,
        )

    def list_remote_files(
        self,
        config: RemoteConnectionConfig,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
        *,
        max_files: int = 1000,
    ) -> list[RemoteSyncFile]:
        """Handle list remote files.

        Args:
            self:
                Value supplied to this callable.
            config:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.
            max_files:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return []

    @staticmethod
    def iter_remote_files(
        config: RemoteConnectionConfig,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
    ) -> Iterable[RemoteSyncFile]:
        """Handle iter remote files.

        Args:
            config:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return iter(())

    @staticmethod
    def open_session(config: RemoteConnectionConfig) -> Any:
        """Handle open session.

        Args:
            config:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            AssertionError:
                Raised when this callable hits the corresponding error path.
        """
        msg = f"open_session not used in this BDD provider for {config.connection_type}"
        raise AssertionError(msg)

    def download_file(
        self,
        config: RemoteConnectionConfig,
        remote_path: str,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
    ) -> bytes:
        """Handle download file.

        Args:
            self:
                Value supplied to this callable.
            config:
                Value supplied to this callable.
            remote_path:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            AssertionError:
                Raised when this callable hits the corresponding error path.
        """
        msg = f"download not used in this BDD provider for {remote_path}"
        raise AssertionError(msg)

    @staticmethod
    def ensure_remote_directory(
        config: RemoteConnectionConfig,
        remote_path: str,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
    ) -> int:
        """Handle ensure remote directory.

        Args:
            config:
                Value supplied to this callable.
            remote_path:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            AssertionError:
                Raised when this callable hits the corresponding error path.
        """
        msg = f"ensure_remote_directory not used in this BDD provider for {remote_path}"
        raise AssertionError(msg)

    @staticmethod
    def upload_file(
        config: RemoteConnectionConfig,
        remote_path: str,
        contents: bytes,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
    ) -> None:
        """Handle upload file.

        Args:
            config:
                Value supplied to this callable.
            remote_path:
                Value supplied to this callable.
            contents:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            AssertionError:
                Raised when this callable hits the corresponding error path.
        """
        msg = f"upload not used in this BDD provider for {remote_path}"
        raise AssertionError(msg)


class BehaveRemoteConnectionContext(Protocol):
    """BDD helper for BehaveRemoteConnectionContext.

    Attributes:
        shell:
            Documented attribute exposed by this type.
        settings_temp_dir:
            Documented attribute exposed by this type.
        remote_connection_service:
            Documented attribute exposed by this type.
        editor_draft:
            Documented attribute exposed by this type.
    """

    shell: FrontendShell
    settings_temp_dir: tempfile.TemporaryDirectory[str]
    remote_connection_service: RemoteConnectionService
    editor_draft: SiteEditorViewModel


def _context(context: object) -> BehaveRemoteConnectionContext:
    """Handle context.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return cast(BehaveRemoteConnectionContext, context)


def _rebuild_shell(context: BehaveRemoteConnectionContext) -> None:
    """Handle rebuild shell.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = build_default_settings_service(
        config_dir=Path(context.settings_temp_dir.name)
    )
    context.shell = create_frontend_shell(
        build_default_frontend_services(
            settings_service=settings_service,
            remote_connection_service=context.remote_connection_service,
        )
    )


@given("the frontend shell is wired with SQLite-backed remote connection services")
def step_remote_connection_shell(context: object) -> None:
    """Run the BDD step for remote connection shell.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context(context)
    typed_context.settings_temp_dir = tempfile.TemporaryDirectory()
    typed_context.remote_connection_service = RemoteConnectionService(
        registry=RemoteConnectionRegistry.default_registry(providers=[])
    )
    _rebuild_shell(typed_context)


@given('remote connection tests succeed for "{connection_type}"')
def step_remote_connection_success(context: object, connection_type: str) -> None:
    """Run the BDD step for remote connection success.

    Args:
        context:
            Value supplied to this callable.
        connection_type:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context(context)
    typed_context.remote_connection_service = RemoteConnectionService(
        registry=RemoteConnectionRegistry.default_registry(
            providers=[
                StubRemoteConnectionProvider(
                    descriptor=RemoteConnectionTypeDescriptor(
                        connection_type=connection_type,
                        display_name=connection_type.upper(),
                        default_port=22 if connection_type in {"sftp", "scp"} else 21,
                    ),
                    result=RemoteConnectionTestResult(
                        success=True,
                        connection_type=connection_type,
                        host="example.com",
                        port=22 if connection_type in {"sftp", "scp"} else 21,
                        message="Connected successfully.",
                        error_code=None,
                    ),
                )
            ]
        )
    )
    _rebuild_shell(typed_context)


@given('remote connection tests fail for "{connection_type}" with code "{error_code}"')
def step_remote_connection_failure(
    context: object,
    connection_type: str,
    error_code: str,
) -> None:
    """Run the BDD step for remote connection failure.

    Args:
        context:
            Value supplied to this callable.
        connection_type:
            Value supplied to this callable.
        error_code:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context(context)
    typed_context.remote_connection_service = RemoteConnectionService(
        registry=RemoteConnectionRegistry.default_registry(
            providers=[
                StubRemoteConnectionProvider(
                    descriptor=RemoteConnectionTypeDescriptor(
                        connection_type=connection_type,
                        display_name=connection_type.upper(),
                        default_port=21,
                    ),
                    result=RemoteConnectionTestResult(
                        success=False,
                        connection_type=connection_type,
                        host="example.com",
                        port=21,
                        message="Authentication failed.",
                        error_code=error_code,
                    ),
                )
            ]
        )
    )
    _rebuild_shell(typed_context)


@then('the remote connection selector includes the "No Remote Connection" option')
def step_assert_no_remote_option(context: object) -> None:
    """Run the BDD step for assert no remote option.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context(context)
    typed_context.shell.open_project_editor_create()
    if typed_context.shell.project_editor_state is None:
        _raise_bdd_expectation_failure("features/steps/remote_connection_steps.py:407")
    if (
        typed_context.shell.project_editor_state.connection_type_options[0].label
        != "No Remote Connection"
    ):
        _raise_bdd_expectation_failure("features/steps/remote_connection_steps.py:408")


@when("the operator submits a new project without remote connection")
def step_submit_without_remote(context: object) -> None:
    """Run the BDD step for submit without remote.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context(context)
    typed_context.shell.save_new_project(
        SiteEditorViewModel(
            site_id=None,
            name="Local Project",
            framework_type="unknown",
            local_path="/workspace/local-project",
            default_locale="en_US",
            connection_type="none",
            remote_host="",
            remote_port="",
            remote_username="",
            remote_password="",
            remote_path="",
            is_active=True,
        )
    )


@then("the project detail shows that no remote connection is configured")
def step_assert_no_remote_summary(context: object) -> None:
    """Run the BDD step for assert no remote summary.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context(context)
    if typed_context.shell.project_detail_state is None:
        _raise_bdd_expectation_failure("features/steps/remote_connection_steps.py:457")
    if (
        "Remote connection: None"
        not in typed_context.shell.project_detail_state.configuration_summary
    ):
        _raise_bdd_expectation_failure("features/steps/remote_connection_steps.py:458")


@when('the operator fills a valid "{connection_type}" remote connection draft')
def step_fill_valid_remote_draft(context: object, connection_type: str) -> None:
    """Run the BDD step for fill valid remote draft.

    Args:
        context:
            Value supplied to this callable.
        connection_type:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context(context)
    typed_context.editor_draft = SiteEditorViewModel(
        site_id=None,
        name="Remote Project",
        framework_type="unknown",
        local_path="/workspace/remote-project",
        default_locale="en_US",
        connection_type=connection_type,
        remote_host="example.com",
        remote_port="22" if connection_type in {"sftp", "scp"} else "21",
        remote_username="deploy",
        remote_password="super-secret",
        remote_path="/srv/app",
        is_active=True,
    )


@when("the operator fills a draft without remote connection")
def step_fill_no_remote_draft(context: object) -> None:
    """Run the BDD step for fill no remote draft.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context(context)
    typed_context.editor_draft = SiteEditorViewModel(
        site_id=None,
        name="Local Project",
        framework_type="unknown",
        local_path="/workspace/local-project",
        default_locale="en_US",
        connection_type="none",
        remote_host="",
        remote_port="",
        remote_username="",
        remote_password="",
        remote_path="",
        is_active=True,
    )


@when('the operator fills an invalid "{connection_type}" remote connection draft')
def step_fill_invalid_remote_draft(context: object, connection_type: str) -> None:
    """Run the BDD step for fill invalid remote draft.

    Args:
        context:
            Value supplied to this callable.
        connection_type:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context(context)
    typed_context.editor_draft = SiteEditorViewModel(
        site_id=None,
        name="Remote Project",
        framework_type="unknown",
        local_path="/workspace/remote-project",
        default_locale="en_US",
        connection_type=connection_type,
        remote_host="example.com",
        remote_port="twenty-two"
        if connection_type in {"sftp", "scp"}
        else "twenty-one",
        remote_username="deploy",
        remote_password="super-secret",
        remote_path="/srv/app",
        is_active=True,
    )


@when("the operator runs the remote connection test from the editor")
def step_run_remote_connection_test(context: object) -> None:
    """Run the BDD step for run remote connection test.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context(context)
    typed_context.shell.open_project_editor_create()
    typed_context.shell.test_project_connection(typed_context.editor_draft)


@then("the project editor shows a successful remote connection test result")
def step_assert_successful_remote_test(context: object) -> None:
    """Run the BDD step for assert successful remote test.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context(context)
    if typed_context.shell.project_editor_state is None:
        _raise_bdd_expectation_failure("features/steps/remote_connection_steps.py:587")
    if typed_context.shell.project_editor_state.connection_test_result is None:
        _raise_bdd_expectation_failure("features/steps/remote_connection_steps.py:588")
    if (
        typed_context.shell.project_editor_state.connection_test_result.success
        is not True
    ):
        _raise_bdd_expectation_failure("features/steps/remote_connection_steps.py:589")


@then("the project editor shows a failed remote connection test result")
def step_assert_failed_remote_test(context: object) -> None:
    """Run the BDD step for assert failed remote test.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context(context)
    if typed_context.shell.project_editor_state is None:
        _raise_bdd_expectation_failure("features/steps/remote_connection_steps.py:607")
    if typed_context.shell.project_editor_state.connection_test_result is None:
        _raise_bdd_expectation_failure("features/steps/remote_connection_steps.py:608")
    if (
        typed_context.shell.project_editor_state.connection_test_result.success
        is not False
    ):
        _raise_bdd_expectation_failure("features/steps/remote_connection_steps.py:609")


@then("the project editor shows the missing remote connection validation error")
def step_assert_missing_remote_validation_error(context: object) -> None:
    """Run the BDD step for assert missing remote validation error.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed_context = _context(context)
    if typed_context.shell.project_editor_state is None:
        _raise_bdd_expectation_failure("features/steps/remote_connection_steps.py:631")
    if typed_context.shell.project_editor_state.status != "failed":
        raise AssertionError
    if (
        typed_context.shell.project_editor_state.status_message
        != "Remote connection test requires a configured remote connection."
    ):
        raise AssertionError


@then("the project editor shows the invalid remote port validation error")
def step_assert_invalid_remote_port_validation_error(context: object) -> None:
    """Run the BDD step for assert invalid remote port validation error.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed_context = _context(context)
    if typed_context.shell.project_editor_state is None:
        _raise_bdd_expectation_failure("features/steps/remote_connection_steps.py:658")
    if typed_context.shell.project_editor_state.status != "failed":
        raise AssertionError
    if typed_context.shell.project_editor_state.status_message is None:
        _raise_bdd_expectation_failure("features/steps/remote_connection_steps.py:661")
    if (
        "invalid literal for int()"
        not in typed_context.shell.project_editor_state.status_message
    ):
        raise AssertionError
