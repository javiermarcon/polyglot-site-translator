"""Unit tests for provider-level remote sync operations."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast, override

import pytest

from polyglot_site_translator.domain.remote_connections.models import (
    RemoteConnectionConfig,
    RemoteConnectionConfigInput,
    RemoteConnectionFlags,
    RemoteConnectionSessionState,
    RemoteConnectionTestResult,
    RemoteConnectionTypeDescriptor,
)
from polyglot_site_translator.domain.sync.models import RemoteSyncFile
from polyglot_site_translator.infrastructure.remote_connections.base import (
    BaseRemoteConnectionProvider,
    BaseRemoteConnectionSession,
    RemoteConnectionDependencyError,
    RemoteConnectionDirectoryError,
    RemoteConnectionDownloadError,
    RemoteConnectionListingError,
    RemoteConnectionOperationError,
    RemoteConnectionTransportError,
    RemoteConnectionUploadError,
)

ftp = import_module("polyglot_site_translator.infrastructure.remote_connections.ftp")
ssh = import_module("polyglot_site_translator.infrastructure.remote_connections.ssh")


@dataclass
class _ListBackedSession:
    """Test helper for ListBackedSession.

    Attributes:
        files:
            Documented attribute exposed by this type.
        state:
            Documented attribute exposed by this type.
        close_calls:
            Documented attribute exposed by this type.
        uploaded_files:
            Documented attribute exposed by this type.
        created_directories:
            Documented attribute exposed by this type.
    """

    files: list[RemoteSyncFile]
    state: RemoteConnectionSessionState = RemoteConnectionSessionState.OPEN
    close_calls: int = 0
    uploaded_files: dict[str, bytes] | None = None
    created_directories: list[str] | None = None

    def iter_remote_files(
        self, progress_callback: Any = None
    ) -> Iterator[RemoteSyncFile]:
        """Handle iter remote files.

        Args:
            self:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return iter(self.files)

    @staticmethod
    def download_file(remote_path: str, progress_callback: Any = None) -> bytes:
        """Handle download file.

        Args:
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
        msg = f"download not used in this test for {remote_path}"
        raise AssertionError(msg)

    def ensure_remote_directory(
        self, remote_path: str, progress_callback: Any = None
    ) -> int:
        """Handle ensure remote directory.

        Args:
            self:
                Value supplied to this callable.
            remote_path:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        if self.created_directories is None:
            self.created_directories = []
        self.created_directories.append(remote_path)
        return 1

    def upload_file(
        self,
        remote_path: str,
        contents: bytes,
        progress_callback: Any = None,
    ) -> None:
        """Handle upload file.

        Args:
            self:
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
        """
        if self.uploaded_files is None:
            self.uploaded_files = {}
        self.uploaded_files[remote_path] = contents

    def close(self, progress_callback: Any = None) -> None:
        """Handle close.

        Args:
            self:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.close_calls += 1
        self.state = RemoteConnectionSessionState.CLOSED


class _ControlledBaseSession(BaseRemoteConnectionSession):
    """Test helper for ControlledBaseSession.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(
        self,
        config: RemoteConnectionConfig,
        *,
        connect_errors: list[RemoteConnectionOperationError] | None = None,
        close_error: RemoteConnectionOperationError | None = None,
        max_connect_attempts: int = 2,
    ) -> None:
        """Initialize the test helper state.

        Args:
            self:
                Value supplied to this callable.
            config:
                Value supplied to this callable.
            connect_errors:
                Value supplied to this callable.
            close_error:
                Value supplied to this callable.
            max_connect_attempts:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        super().__init__(config, max_connect_attempts=max_connect_attempts)
        self.connect_errors = connect_errors or []
        self.close_error = close_error
        self.connect_calls = 0
        self.reset_calls = 0
        self.close_calls = 0

    def _connect(self, progress_callback: Any = None) -> None:
        """Handle connect.

        Args:
            self:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            pop:
                Raised when this callable hits the corresponding error path.
        """
        self.connect_calls += 1
        if self.connect_errors:
            raise self.connect_errors.pop(0)

    @override
    def _iter_remote_files(
        self, progress_callback: Any = None
    ) -> Iterator[RemoteSyncFile]:
        """Handle iter remote files.

        Args:
            self:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        yield RemoteSyncFile(
            remote_path="/srv/app/messages.po",
            relative_path="messages.po",
            size_bytes=8,
        )

    @override
    def _download_file(self, remote_path: str, progress_callback: Any = None) -> bytes:
        """Handle download file.

        Args:
            self:
                Value supplied to this callable.
            remote_path:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return remote_path.encode()

    @override
    def _ensure_remote_directory(
        self, remote_path: str, progress_callback: Any = None
    ) -> int:
        """Handle ensure remote directory.

        Args:
            self:
                Value supplied to this callable.
            remote_path:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return 1

    @override
    def _upload_file(
        self,
        remote_path: str,
        contents: bytes,
        progress_callback: Any = None,
    ) -> None:
        """Handle upload file.

        Args:
            self:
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
        """
        return

    def _close(self, progress_callback: Any = None) -> None:
        """Handle close.

        Args:
            self:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            close_error:
                Raised when this callable hits the corresponding error path.
        """
        self.close_calls += 1
        if self.close_error is not None:
            raise self.close_error

    def _reset_after_failed_connect(self) -> None:
        """Handle reset after failed connect.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.reset_calls += 1


def _build_ftp_config(connection_type: str = "ftp") -> RemoteConnectionConfig:
    """Handle build ftp config.

    Args:
        connection_type:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return RemoteConnectionConfig(
        id="remote-1",
        site_project_id="site-1",
        connection_type=connection_type,
        host="example.test",
        port=21,
        username="deploy",
        password="secret",
        remote_path="/srv/app",
    )


def _build_ssh_config(connection_type: str = "sftp") -> RemoteConnectionConfig:
    """Handle build ssh config.

    Args:
        connection_type:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return RemoteConnectionConfig(
        id="remote-1",
        site_project_id="site-1",
        connection_type=connection_type,
        host="example.test",
        port=22,
        username="deploy",
        password="secret",
        remote_path="/srv/app",
    )


@dataclass
class _FakeFtpClient:
    """Test helper for FakeFtpClient.

    Attributes:
        actions:
            Documented attribute exposed by this type.
        listing:
            Documented attribute exposed by this type.
        file_bytes:
            Documented attribute exposed by this type.
        fail_on_retrbinary:
            Documented attribute exposed by this type.
        existing_directories:
            Documented attribute exposed by this type.
    """

    actions: list[str]
    listing: dict[str, list[tuple[str, dict[str, str]]]]
    file_bytes: dict[str, bytes]
    fail_on_retrbinary: str | None = None
    existing_directories: set[str] | None = None

    def __post_init__(self) -> None:
        """Handle post init.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        if self.existing_directories is None:
            self.existing_directories = set()
            for remote_path in self.listing:
                current_path = remote_path
                while current_path and current_path != "/":
                    self.existing_directories.add(current_path)
                    current_path = current_path.rsplit("/", 1)[0] or "/"
                self.existing_directories.add("/")

    def connect(self, *, host: str, port: int, timeout: int) -> None:
        """Handle connect.

        Args:
            self:
                Value supplied to this callable.
            host:
                Value supplied to this callable.
            port:
                Value supplied to this callable.
            timeout:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append(f"connect:{host}:{port}:{timeout}")

    def login(self, *, user: str, passwd: str) -> None:
        """Handle login.

        Args:
            self:
                Value supplied to this callable.
            user:
                Value supplied to this callable.
            passwd:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append(f"login:{user}:{passwd}")

    def cwd(self, remote_path: str) -> None:
        """Handle cwd.

        Args:
            self:
                Value supplied to this callable.
            remote_path:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            OSError:
                Raised when this callable hits the corresponding error path.
        """
        self.actions.append(f"cwd:{remote_path}")
        if (
            self.existing_directories is None
            or remote_path not in self.existing_directories
        ):
            msg = f"missing directory {remote_path}"
            raise OSError(msg)

    def mlsd(self, remote_path: str) -> list[tuple[str, dict[str, str]]]:
        """Handle mlsd.

        Args:
            self:
                Value supplied to this callable.
            remote_path:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append(f"mlsd:{remote_path}")
        return list(self.listing.get(remote_path, []))

    def retrbinary(self, command: str, callback: Any) -> None:
        """Handle retrbinary.

        Args:
            self:
                Value supplied to this callable.
            command:
                Value supplied to this callable.
            callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            OSError:
                Raised when this callable hits the corresponding error path.
        """
        self.actions.append(f"retrbinary:{command}")
        remote_path = command.replace("RETR ", "", 1)
        if self.fail_on_retrbinary == remote_path:
            msg = f"download failed for {remote_path}"
            raise OSError(msg)
        callback(self.file_bytes[remote_path])

    def mkd(self, remote_path: str) -> str:
        """Handle mkd.

        Args:
            self:
                Value supplied to this callable.
            remote_path:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append(f"mkd:{remote_path}")
        if self.existing_directories is None:
            self.existing_directories = set()
        self.existing_directories.add(remote_path)
        return remote_path

    def storbinary(self, command: str, payload: Any) -> str:
        """Handle storbinary.

        Args:
            self:
                Value supplied to this callable.
            command:
                Value supplied to this callable.
            payload:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append(f"storbinary:{command}")
        remote_path = command.replace("STOR ", "", 1)
        self.file_bytes[remote_path] = cast(bytes, payload.read())
        return "226 Transfer complete"

    def quit(self) -> None:
        """Handle quit.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append("quit")

    def close(self) -> None:
        """Handle close.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append("close")


def test_ftp_provider_lists_remote_files_recursively(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ftp provider lists remote files recursively.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    actions: list[str] = []
    fake_client = _FakeFtpClient(
        actions=actions,
        listing={
            "/srv/app": [
                ("locale", {"type": "dir"}),
                ("README.md", {"type": "file", "size": "12"}),
            ],
            "/srv/app/locale": [
                ("es.po", {"type": "file", "size": "20"}),
            ],
        },
        file_bytes={},
    )
    provider = ftp.FTPRemoteConnectionProvider()
    monkeypatch.setattr(provider, "_build_client", lambda: fake_client)

    remote_files = provider.list_remote_files(_build_ftp_config())

    assert [remote_file.relative_path for remote_file in remote_files] == [
        "locale/es.po",
        "README.md",
    ]
    assert [remote_file.remote_path for remote_file in remote_files] == [
        "/srv/app/locale/es.po",
        "/srv/app/README.md",
    ]
    assert actions[:3] == [
        "connect:example.test:21:10",
        "login:deploy:secret",
        "mlsd:/srv/app",
    ]


def test_base_remote_session_rejects_invalid_retry_attempts() -> None:
    """Verify base remote session rejects invalid retry attempts.

    Returns:
        value:
            Structured value returned by this callable.
    """
    with pytest.raises(
        ValueError, match="max_connect_attempts must be a positive integer"
    ):
        _ControlledBaseSession(_build_ssh_config(), max_connect_attempts=0)


def test_base_remote_session_retries_retryable_connect_failures() -> None:
    """Verify base remote session retries retryable connect failures.

    Returns:
        value:
            Structured value returned by this callable.
    """
    session = _ControlledBaseSession(
        _build_ssh_config(),
        connect_errors=[
            RemoteConnectionOperationError(
                error_code="connection_timeout",
                message="timed out",
            )
        ],
    )

    remote_files = list(session.iter_remote_files())

    assert [remote_file.relative_path for remote_file in remote_files] == [
        "messages.po"
    ]
    assert session.connect_calls == 2
    assert session.reset_calls == 1
    assert session.state is RemoteConnectionSessionState.OPEN


def test_base_remote_session_close_is_noop_before_open() -> None:
    """Verify base remote session close is noop before open.

    Returns:
        value:
            Structured value returned by this callable.
    """
    session = _ControlledBaseSession(_build_ssh_config())

    session.close()

    assert session.close_calls == 0
    assert session.state is RemoteConnectionSessionState.CLOSED


def test_base_remote_session_exhausts_retryable_connect_failures() -> None:
    """Verify base remote session exhausts retryable connect failures.

    Returns:
        value:
            Structured value returned by this callable.
    """
    session = _ControlledBaseSession(
        _build_ssh_config(),
        connect_errors=[
            RemoteConnectionOperationError(
                error_code="connection_timeout",
                message="first timeout",
            ),
            RemoteConnectionOperationError(
                error_code="connection_timeout",
                message="second timeout",
            ),
        ],
    )

    with pytest.raises(RemoteConnectionOperationError, match="second timeout"):
        list(session.iter_remote_files())

    assert session.connect_calls == 2
    assert session.reset_calls == 2
    assert session.state is RemoteConnectionSessionState.FAILED


def test_base_remote_session_fails_without_retry_for_non_retryable_connect_errors() -> (
    None
):
    """Verify base remote session fails without retry for non retryable connect errors.

    Returns:
        value:
            Structured value returned by this callable.
    """
    session = _ControlledBaseSession(
        _build_ssh_config(),
        connect_errors=[
            RemoteConnectionOperationError(
                error_code="authentication_failed",
                message="auth failed",
            )
        ],
    )

    with pytest.raises(RemoteConnectionOperationError, match="auth failed"):
        list(session.iter_remote_files())

    assert session.connect_calls == 1
    assert session.reset_calls == 1
    assert session.state is RemoteConnectionSessionState.FAILED
    with pytest.raises(
        RemoteConnectionOperationError, match="Remote session is in a failed state"
    ):
        session.download_file("/srv/app/messages.po")


def test_base_remote_session_marks_failed_when_close_fails() -> None:
    """Verify base remote session marks failed when close fails.

    Returns:
        value:
            Structured value returned by this callable.
    """
    session = _ControlledBaseSession(
        _build_ssh_config(),
        close_error=RemoteConnectionOperationError(
            error_code="close_failed",
            message="close failed",
        ),
    )
    session.download_file("/srv/app/messages.po")

    with pytest.raises(RemoteConnectionOperationError, match="close failed"):
        session.close()

    assert session.close_calls == 1
    assert session.state is RemoteConnectionSessionState.FAILED


def test_base_remote_provider_materializes_a_bounded_remote_file_list() -> None:
    """Verify base remote provider materializes a bounded remote file list.

    Returns:
        value:
            Structured value returned by this callable.
    """

    class _IteratorBackedProvider(BaseRemoteConnectionProvider):
        """Test helper for IteratorBackedProvider.

        Attributes:
            descriptor:
                Documented attribute exposed by this type.
        """

        descriptor = RemoteConnectionTypeDescriptor(
            connection_type="sftp",
            display_name="SFTP",
            default_port=22,
        )

        @override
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
                success=True,
                connection_type=config.connection_type,
                host=config.host,
                port=config.port,
                message="ok",
                error_code=None,
            )

        def __init__(self) -> None:
            """Initialize the test helper state.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            self.session = _ListBackedSession(
                files=[
                    RemoteSyncFile(
                        remote_path="/srv/app/messages-1.po",
                        relative_path="messages-1.po",
                        size_bytes=8,
                    ),
                    RemoteSyncFile(
                        remote_path="/srv/app/messages-2.po",
                        relative_path="messages-2.po",
                        size_bytes=8,
                    ),
                    RemoteSyncFile(
                        remote_path="/srv/app/messages-3.po",
                        relative_path="messages-3.po",
                        size_bytes=8,
                    ),
                ]
            )

        def open_session(self, config: RemoteConnectionConfig) -> _ListBackedSession:
            """Handle open session.

            Args:
                self:
                    Value supplied to this callable.
                config:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            return self.session

    provider = _IteratorBackedProvider()

    remote_files = provider.list_remote_files(_build_ssh_config(), max_files=2)

    assert [remote_file.relative_path for remote_file in remote_files] == [
        "messages-1.po",
        "messages-2.po",
    ]
    assert provider.session.close_calls == 1


def test_base_remote_provider_closes_session_material__5808() -> None:
    """Verify base remote provider closes the session when materialization is truncated.

    Returns:
        value:
            Structured value returned by this callable.
    """

    class _IteratorBackedProvider(BaseRemoteConnectionProvider):
        """Test helper for IteratorBackedProvider.

        Attributes:
            descriptor:
                Documented attribute exposed by this type.
        """

        descriptor = RemoteConnectionTypeDescriptor(
            connection_type="sftp",
            display_name="SFTP",
            default_port=22,
        )

        def __init__(self) -> None:
            """Initialize the test helper state.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            self.session = _ListBackedSession(
                files=[
                    RemoteSyncFile(
                        remote_path="/srv/app/messages-1.po",
                        relative_path="messages-1.po",
                        size_bytes=8,
                    ),
                    RemoteSyncFile(
                        remote_path="/srv/app/messages-2.po",
                        relative_path="messages-2.po",
                        size_bytes=8,
                    ),
                ]
            )

        @override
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
                success=True,
                connection_type=config.connection_type,
                host=config.host,
                port=config.port,
                message="ok",
                error_code=None,
            )

        def open_session(self, config: RemoteConnectionConfig) -> _ListBackedSession:
            """Handle open session.

            Args:
                self:
                    Value supplied to this callable.
                config:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            return self.session

    provider = _IteratorBackedProvider()

    remote_files = provider.list_remote_files(_build_ssh_config(), max_files=1)

    assert [remote_file.relative_path for remote_file in remote_files] == [
        "messages-1.po"
    ]
    assert provider.session.close_calls == 1
    assert provider.session.state is RemoteConnectionSessionState.CLOSED


def test_base_remote_provider_iter_remote_files_closes_the_session() -> None:
    """Verify base remote provider iter remote files closes the session.

    Returns:
        value:
            Structured value returned by this callable.
    """

    class _IteratorBackedProvider(BaseRemoteConnectionProvider):
        """Test helper for IteratorBackedProvider.

        Attributes:
            descriptor:
                Documented attribute exposed by this type.
        """

        descriptor = RemoteConnectionTypeDescriptor(
            connection_type="sftp",
            display_name="SFTP",
            default_port=22,
        )

        def __init__(self) -> None:
            """Initialize the test helper state.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            self.session = _ListBackedSession(
                files=[
                    RemoteSyncFile(
                        remote_path="/srv/app/messages.po",
                        relative_path="messages.po",
                        size_bytes=8,
                    )
                ]
            )

        @override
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
                success=True,
                connection_type=config.connection_type,
                host=config.host,
                port=config.port,
                message="ok",
                error_code=None,
            )

        def open_session(self, config: RemoteConnectionConfig) -> _ListBackedSession:
            """Handle open session.

            Args:
                self:
                    Value supplied to this callable.
                config:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            return self.session

    provider = _IteratorBackedProvider()

    remote_files = list(provider.iter_remote_files(_build_ssh_config()))

    assert [remote_file.relative_path for remote_file in remote_files] == [
        "messages.po"
    ]
    assert provider.session.close_calls == 1


def test_base_remote_provider_rejects_non_positive_materialization_limits() -> None:
    """Verify base remote provider rejects non positive materialization limits.

    Returns:
        value:
            Structured value returned by this callable.
    """

    class _IteratorBackedProvider(BaseRemoteConnectionProvider):
        """Test helper for IteratorBackedProvider.

        Attributes:
            descriptor:
                Documented attribute exposed by this type.
        """

        descriptor = RemoteConnectionTypeDescriptor(
            connection_type="sftp",
            display_name="SFTP",
            default_port=22,
        )

        @override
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
                success=True,
                connection_type=config.connection_type,
                host=config.host,
                port=config.port,
                message="ok",
                error_code=None,
            )

        @override
        def open_session(self, config: RemoteConnectionConfig) -> _ListBackedSession:
            """Handle open session.

            Args:
                self:
                    Value supplied to this callable.
                config:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            return _ListBackedSession(
                files=[
                    RemoteSyncFile(
                        remote_path="/srv/app/messages.po",
                        relative_path="messages.po",
                        size_bytes=8,
                    )
                ]
            )

    provider = _IteratorBackedProvider()

    with pytest.raises(ValueError, match="max_files must be a positive integer"):
        provider.list_remote_files(_build_ssh_config(), max_files=0)


def test_ftp_provider_reuses_one_session_for_listing_and_multiple_downloads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ftp provider reuses one session for listing and multiple downloads.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    actions: list[str] = []
    fake_client = _FakeFtpClient(
        actions=actions,
        listing={
            "/srv/app": [
                ("messages.po", {"type": "file", "size": "8"}),
                ("theme.po", {"type": "file", "size": "10"}),
            ],
        },
        file_bytes={
            "/srv/app/messages.po": b"messages",
            "/srv/app/theme.po": b"theme",
        },
    )
    provider = ftp.FTPRemoteConnectionProvider()
    monkeypatch.setattr(provider, "_build_client", lambda: fake_client)

    session = provider.open_session(_build_ftp_config())
    remote_files = list(session.iter_remote_files())
    payloads = [
        session.download_file(remote_file.remote_path) for remote_file in remote_files
    ]
    session.close()

    assert [remote_file.relative_path for remote_file in remote_files] == [
        "messages.po",
        "theme.po",
    ]
    assert payloads == [b"messages", b"theme"]
    assert actions == [
        "connect:example.test:21:10",
        "login:deploy:secret",
        "mlsd:/srv/app",
        "retrbinary:RETR /srv/app/messages.po",
        "retrbinary:RETR /srv/app/theme.po",
        "quit",
    ]


def test_ftp_session_wraps_connect_failures_and_resets_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ftp session wraps connect failures and resets client.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """
    clients = [
        _FakeFtpClient(actions=[], listing={}, file_bytes={}),
        _FakeFtpClient(actions=[], listing={}, file_bytes={}),
    ]

    def _failing_connect(
        client: Any,
        config: RemoteConnectionConfig | RemoteConnectionConfigInput,
    ) -> None:
        """Handle failing connect.

        Args:
            client:
                Value supplied to this callable.
            config:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            OSError:
                Raised when this callable hits the corresponding error path.
        """
        msg = "login failed"
        raise OSError(msg)

    provider = ftp.FTPRemoteConnectionProvider()
    monkeypatch.setattr(provider, "_build_client", lambda: clients.pop(0))
    session = ftp._FtpRemoteConnectionSession(
        config=_build_ftp_config(),
        client_factory=provider._build_client,
        connect_fn=_failing_connect,
        connect_error_code="ftp_connection_failed",
        transport_label="FTP",
    )

    with pytest.raises(RemoteConnectionOperationError, match="login failed") as error:
        list(session.iter_remote_files())

    assert error.value.error_code == "authentication_failed"


def test_ftp_normalizes_empty_error_messages_to_default_code() -> None:
    """Verify ftp normalizes empty error messages to default code.

    Returns:
        value:
            Structured value returned by this callable.
    """
    error = ftp._normalize_ftp_error(OSError(), default_code="download_failed")

    assert error.error_code == "download_failed"
    assert str(error) == "download failed"


def test_sftp_provider_reuses_one_session_for_listing_and_multiple_downloads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sftp provider reuses one session for listing and multiple downloads.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    sftp_client = _FakeSftpClient(
        listing={
            "/srv/app": [
                _FakeSftpEntry("messages.po", 0o100644, 8),
                _FakeSftpEntry("theme.po", 0o100644, 5),
            ],
        },
        file_bytes={
            "/srv/app/messages.po": b"messages",
            "/srv/app/theme.po": b"theme",
        },
    )
    ssh_client = _FakeSshClient(sftp_client)
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)
    provider = ssh.SFTPRemoteConnectionProvider()

    session = provider.open_session(_build_ssh_config())
    remote_files = list(session.iter_remote_files())
    payloads = [
        session.download_file(remote_file.remote_path) for remote_file in remote_files
    ]
    session.close()

    assert [remote_file.relative_path for remote_file in remote_files] == [
        "messages.po",
        "theme.po",
    ]
    assert payloads == [b"messages", b"theme"]
    assert sftp_client.actions == [
        "listdir_attr:/srv/app",
        "file:/srv/app/messages.po:rb",
        "file:/srv/app/theme.po:rb",
        "sftp_close",
    ]
    assert ssh_client.actions == [
        "open_sftp",
        "ssh_close",
    ]


def test_sftp_provider_creates_remote_directories_and_uploads_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sftp provider creates remote directories and uploads bytes.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    sftp_client = _FakeSftpClient(
        listing={"/srv/app": []},
        file_bytes={},
    )
    ssh_client = _FakeSshClient(sftp_client)
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)
    provider = ssh.SFTPRemoteConnectionProvider()

    directories_created = provider.ensure_remote_directory(
        _build_ssh_config(),
        "/srv/app/locale/es",
    )
    provider.upload_file(
        _build_ssh_config(),
        "/srv/app/locale/es/messages.po",
        b'msgid "hola"\n',
    )

    assert directories_created == 2
    assert (
        sftp_client._file_bytes["/srv/app/locale/es/messages.po"] == b'msgid "hola"\n'
    )
    assert "mkdir:/srv/app/locale" in sftp_client.actions
    assert "mkdir:/srv/app/locale/es" in sftp_client.actions
    assert "file:/srv/app/locale/es/messages.po:wb" in sftp_client.actions


def test_sftp_session_wraps_open_sftp_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify sftp session wraps open sftp failures.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """

    class _OpenSftpFailingSshClient(_FakeSshClient):
        """Test helper for OpenSftpFailingSshClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @override
        def open_sftp(self) -> _FakeSftpClient:
            """Handle open sftp.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "Broken pipe"
            raise OSError(msg)

    ssh_client = _OpenSftpFailingSshClient(_FakeSftpClient(listing={}, file_bytes={}))
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)
    provider = ssh.SFTPRemoteConnectionProvider()

    with pytest.raises(RemoteConnectionTransportError, match="Broken pipe") as error:
        list(provider.open_session(_build_ssh_config()).iter_remote_files())

    assert error.value.error_code == "transport_io_failed"
    assert ssh_client.actions == ["ssh_close", "ssh_close"]


def test_sftp_session_rejects_listing_without_open_client() -> None:
    """Verify sftp session rejects listing without open client.

    Returns:
        value:
            Structured value returned by this callable.
    """
    session = ssh.SFTPRemoteConnectionProvider().open_session(_build_ssh_config())

    with pytest.raises(RemoteConnectionOperationError, match="SFTP client is not open"):
        list(session._iter_remote_files(None))


def test_sftp_session_rejects_download_without_open_client() -> None:
    """Verify sftp session rejects download without open client.

    Returns:
        value:
            Structured value returned by this callable.
    """
    session = ssh.SFTPRemoteConnectionProvider().open_session(_build_ssh_config())

    with pytest.raises(RemoteConnectionOperationError, match="SFTP client is not open"):
        session._download_file("/srv/app/messages.po", None)


def test_sftp_session_rejects_remote_directory_creation_without_open_client() -> None:
    """Verify sftp session rejects remote directory creation without open client.

    Returns:
        value:
            Structured value returned by this callable.
    """
    session = ssh.SFTPRemoteConnectionProvider().open_session(_build_ssh_config())

    with pytest.raises(RemoteConnectionOperationError, match="SFTP client is not open"):
        session._ensure_remote_directory("/srv/app/locale", None)


def test_sftp_session_rejects_upload_without_open_client() -> None:
    """Verify sftp session rejects upload without open client.

    Returns:
        value:
            Structured value returned by this callable.
    """
    session = ssh.SFTPRemoteConnectionProvider().open_session(_build_ssh_config())

    with pytest.raises(RemoteConnectionOperationError, match="SFTP client is not open"):
        session._upload_file("/srv/app/locale/es.po", b"payload", None)


def test_sftp_session_wraps_incremental_listing_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sftp session wraps incremental listing errors.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """

    class _ListingFailingSftpClient(_FakeSftpClient):
        """Test helper for ListingFailingSftpClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @override
        def listdir_attr(self, remote_path: str) -> list[_FakeSftpEntry]:
            """Handle listdir attr.

            Args:
                self:
                    Value supplied to this callable.
                remote_path:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "No such file"
            raise OSError(msg)

    ssh_client = _FakeSshClient(_ListingFailingSftpClient(listing={}, file_bytes={}))
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)
    session = ssh.SFTPRemoteConnectionProvider().open_session(_build_ssh_config())

    with pytest.raises(RemoteConnectionListingError, match="No such file") as error:
        list(session.iter_remote_files())

    assert error.value.error_code == "remote_path_not_found"


def test_sftp_session_wraps_incremental_download_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sftp session wraps incremental download errors.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """

    class _DownloadFailingSftpClient(_FakeSftpClient):
        """Test helper for DownloadFailingSftpClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @override
        def file(self, remote_path: str, *, mode: str) -> _FakeRemoteFile:
            """Handle file.

            Args:
                self:
                    Value supplied to this callable.
                remote_path:
                    Value supplied to this callable.
                mode:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "Broken pipe"
            raise OSError(msg)

    ssh_client = _FakeSshClient(_DownloadFailingSftpClient(listing={}, file_bytes={}))
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)
    session = ssh.SFTPRemoteConnectionProvider().open_session(_build_ssh_config())

    with pytest.raises(RemoteConnectionDownloadError, match="Broken pipe") as error:
        session.download_file("/srv/app/messages.po")

    assert error.value.error_code == "transport_io_failed"


def test_sftp_session_wraps_missing_paramiko_as_dependency_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sftp session wraps missing paramiko as dependency error.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        ModuleNotFoundError:
            Raised when this callable hits the corresponding error path.
    """

    def _missing_paramiko(name: str) -> Any:
        """Handle missing paramiko.

        Args:
            name:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ModuleNotFoundError:
                Raised when this callable hits the corresponding error path.
        """
        assert name == "paramiko"
        msg = "No module named 'paramiko'"
        raise ModuleNotFoundError(msg)

    monkeypatch.setattr(ssh, "import_module", _missing_paramiko)
    provider = ssh.SFTPRemoteConnectionProvider()

    with pytest.raises(RemoteConnectionDependencyError) as error:
        provider.list_remote_files(_build_ssh_config())

    assert error.value.error_code == "missing_dependency"


def test_ssh_close_helpers_ignore_missing_and_failing_clients() -> None:
    """Verify ssh close helpers ignore missing and failing clients.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
        AttributeError:
            Raised when this callable hits the corresponding error path.
    """

    class _FailingCloseClient:
        """Test helper for FailingCloseClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @staticmethod
        def close() -> None:
            """Handle close.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "close failed"
            raise OSError(msg)

    class _AttributeFailingCloseClient:
        """Test helper for AttributeFailingCloseClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @staticmethod
        def close() -> None:
            """Handle close.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                AttributeError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "close unavailable"
            raise AttributeError(msg)

    ssh._close_sftp_client(None)
    ssh._close_ssh_client(None)
    ssh._close_sftp_client(_FailingCloseClient())
    ssh._close_sftp_client(_AttributeFailingCloseClient())
    ssh._close_ssh_client(_FailingCloseClient())
    ssh._close_ssh_client(_AttributeFailingCloseClient())


def test_ftp_provider_downloads_remote_file_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ftp provider downloads remote file bytes.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    actions: list[str] = []
    fake_client = _FakeFtpClient(
        actions=actions,
        listing={},
        file_bytes={"/srv/app/messages.po": b'msgid "hello"\n'},
    )
    provider = ftp.FTPRemoteConnectionProvider()
    monkeypatch.setattr(provider, "_build_client", lambda: fake_client)

    file_bytes = provider.download_file(_build_ftp_config(), "/srv/app/messages.po")

    assert file_bytes == b'msgid "hello"\n'
    assert actions == [
        "connect:example.test:21:10",
        "login:deploy:secret",
        "retrbinary:RETR /srv/app/messages.po",
        "quit",
    ]


def test_ftp_provider_creates_remote_directories_and_uploads_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ftp provider creates remote directories and uploads bytes.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    actions: list[str] = []
    fake_client = _FakeFtpClient(
        actions=actions,
        listing={"/srv/app": []},
        file_bytes={},
    )
    provider = ftp.FTPRemoteConnectionProvider()
    monkeypatch.setattr(provider, "_build_client", lambda: fake_client)

    directories_created = provider.ensure_remote_directory(
        _build_ftp_config(),
        "/srv/app/locale/es",
    )
    provider.upload_file(
        _build_ftp_config(),
        "/srv/app/locale/es/messages.po",
        b'msgid "hola"\n',
    )

    assert directories_created == 2
    assert fake_client.file_bytes["/srv/app/locale/es/messages.po"] == b'msgid "hola"\n'
    assert "mkd:/srv/app/locale" in actions
    assert "mkd:/srv/app/locale/es" in actions
    assert "storbinary:STOR /srv/app/locale/es/messages.po" in actions


def test_ftp_session_returns_zero_for_root_remote_directories(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ftp session returns zero for root remote directories.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    fake_client = _FakeFtpClient(actions=[], listing={"/": []}, file_bytes={})
    provider = ftp.FTPRemoteConnectionProvider()
    monkeypatch.setattr(provider, "_build_client", lambda: fake_client)
    session = provider.open_session(_build_ftp_config())

    directories_created = session.ensure_remote_directory("/")

    assert directories_created == 0


def test_sftp_session_returns_zero_for_root_remote_directories(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sftp session returns zero for root remote directories.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    sftp_client = _FakeSftpClient(listing={"/": []}, file_bytes={})
    ssh_client = _FakeSshClient(sftp_client)
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)
    session = ssh.SFTPRemoteConnectionProvider().open_session(_build_ssh_config())

    directories_created = session.ensure_remote_directory("/")

    assert directories_created == 0


def test_ftp_provider_wraps_download_failures_as_os_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ftp provider wraps download failures as os errors.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    fake_client = _FakeFtpClient(
        actions=[],
        listing={},
        file_bytes={"/srv/app/messages.po": b""},
        fail_on_retrbinary="/srv/app/messages.po",
    )
    provider = ftp.FTPRemoteConnectionProvider()
    monkeypatch.setattr(provider, "_build_client", lambda: fake_client)

    with pytest.raises(
        RemoteConnectionDownloadError,
        match=r"download failed for /srv/app/messages\.po",
    ):
        provider.download_file(_build_ftp_config(), "/srv/app/messages.po")


def test_explicit_ftps_provider_lists_remote_files(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify explicit ftps provider lists remote files.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    fake_client = _FakeFtpClient(
        actions=[],
        listing={"/srv/app": [("messages.po", {"type": "file", "size": "8"})]},
        file_bytes={},
    )
    provider = ftp.ExplicitFTPSRemoteConnectionProvider()
    monkeypatch.setattr(provider, "_build_client", lambda: fake_client)
    monkeypatch.setattr(
        ftp, "_connect_explicit_ftps_client", lambda client, config: None
    )

    remote_files = provider.list_remote_files(_build_ftp_config("ftps_explicit"))

    assert [remote_file.remote_path for remote_file in remote_files] == [
        "/srv/app/messages.po"
    ]


def test_implicit_ftps_provider_downloads_remote_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify implicit ftps provider downloads remote file.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    fake_client = _FakeFtpClient(
        actions=[],
        listing={},
        file_bytes={"/srv/app/messages.po": b"payload"},
    )
    provider = ftp.ImplicitFTPSRemoteConnectionProvider()
    monkeypatch.setattr(provider, "_build_client", lambda: fake_client)
    monkeypatch.setattr(
        ftp, "_connect_implicit_ftps_client", lambda client, config: None
    )

    file_bytes = provider.download_file(
        _build_ftp_config("ftps_implicit"), "/srv/app/messages.po"
    )

    assert file_bytes == b"payload"


def test_ftp_provider_wraps_listing_failures_as_os_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ftp provider wraps listing failures as os errors.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """

    class _ListingFailingFtpClient(_FakeFtpClient):
        """Test helper for ListingFailingFtpClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @override
        def mlsd(self, remote_path: str) -> list[tuple[str, dict[str, str]]]:
            """Handle mlsd.

            Args:
                self:
                    Value supplied to this callable.
                remote_path:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = f"listing failed for {remote_path}"
            raise OSError(msg)

    fake_client = _ListingFailingFtpClient(actions=[], listing={}, file_bytes={})
    provider = ftp.FTPRemoteConnectionProvider()
    monkeypatch.setattr(provider, "_build_client", lambda: fake_client)

    with pytest.raises(
        RemoteConnectionListingError, match=r"listing failed for /srv/app"
    ):
        provider.list_remote_files(_build_ftp_config())


def test_ftp_provider_wraps_malformed_listing_sizes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ftp provider wraps malformed listing sizes.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    fake_client = _FakeFtpClient(
        actions=[],
        listing={
            "/srv/app": [("messages.po", {"type": "file", "size": "not-a-number"})]
        },
        file_bytes={},
    )
    provider = ftp.FTPRemoteConnectionProvider()
    monkeypatch.setattr(provider, "_build_client", lambda: fake_client)

    with pytest.raises(RemoteConnectionListingError) as error:
        provider.list_remote_files(_build_ftp_config())

    assert error.value.error_code == "remote_listing_malformed"
    assert "messages.po" in str(error.value)


def test_close_ftp_client_ignores_quit_failures_from_half_open_connections() -> None:
    """Verify close ftp client ignores quit failures from half open connections.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AttributeError:
            Raised when this callable hits the corresponding error path.
    """

    class _HalfOpenFtpClient:
        """Test helper for HalfOpenFtpClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @staticmethod
        def quit() -> None:
            """Handle quit.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                AttributeError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "socket is not connected"
            raise AttributeError(msg)

        @staticmethod
        def close() -> None:
            """Handle close.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            return

    ftp._close_ftp_client(cast(Any, _HalfOpenFtpClient()))


def test_close_ftp_client_ignores_close_failures_after_quit_errors() -> None:
    """Verify close ftp client ignores close failures after quit errors.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AttributeError:
            Raised when this callable hits the corresponding error path.
        OSError:
            Raised when this callable hits the corresponding error path.
    """

    class _CloseFailingFtpClient:
        """Test helper for CloseFailingFtpClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @staticmethod
        def quit() -> None:
            """Handle quit.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                AttributeError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "socket is not connected"
            raise AttributeError(msg)

        @staticmethod
        def close() -> None:
            """Handle close.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "close failed"
            raise OSError(msg)

    ftp._close_ftp_client(cast(Any, _CloseFailingFtpClient()))


def test_close_ftp_client_ignores_library_close_failures_after_os_errors() -> None:
    """Verify close ftp client ignores library close failures after os errors.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
        EOFError:
            Raised when this callable hits the corresponding error path.
    """

    class _LibraryCloseFailingFtpClient:
        """Test helper for LibraryCloseFailingFtpClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @staticmethod
        def quit() -> None:
            """Handle quit.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "network down"
            raise OSError(msg)

        @staticmethod
        def close() -> None:
            """Handle close.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                EOFError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "close failed"
            raise EOFError(msg)

    ftp._close_ftp_client(cast(Any, _LibraryCloseFailingFtpClient()))


def test_ftp_emit_progress_ignores_missing_callbacks() -> None:
    """Verify ftp emit progress ignores missing callbacks.

    Returns:
        value:
            Structured value returned by this callable.
    """
    ftp._emit_progress(None, cast(Any, object()))


def test_walk_ftp_directory_skips_navigation_and_unknown_entries() -> None:
    """Verify walk ftp directory skips navigation and unknown entries.

    Returns:
        value:
            Structured value returned by this callable.
    """
    remote_files = ftp._walk_ftp_directory(
        client=cast(
            Any,
            _FakeFtpClient(
                actions=[],
                listing={
                    "/": [
                        (".", {"type": "cdir"}),
                        ("..", {"type": "pdir"}),
                        ("workspace", {"type": "dir"}),
                        ("ignored", {"type": "link"}),
                    ],
                    "/workspace": [("messages.po", {"type": "file", "size": "7"})],
                },
                file_bytes={},
            ),
        ),
        base_remote_path="/",
        current_remote_path="/",
    )

    assert [remote_file.relative_path for remote_file in remote_files] == [
        "workspace/messages.po"
    ]


def test_ftp_remote_path_helpers_normalize_and_join_root_paths() -> None:
    """Verify ftp remote path helpers normalize and join root paths.

    Returns:
        value:
            Structured value returned by this callable.
    """
    assert ftp._normalize_remote_path(".") == "/"
    assert ftp._join_remote_path("/", "messages.po") == "/messages.po"


@dataclass
class _FakeSftpEntry:
    """Test helper for FakeSftpEntry.

    Attributes:
        filename:
            Documented attribute exposed by this type.
        st_mode:
            Documented attribute exposed by this type.
        st_size:
            Documented attribute exposed by this type.
    """

    filename: str
    st_mode: int
    st_size: int


class _FakeRemoteFile:
    """Test helper for FakeRemoteFile.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(
        self,
        payload: bytes = b"",
        *,
        writable: bool = False,
        on_close: Callable[[bytes], None] | None = None,
    ) -> None:
        """Initialize the test helper state.

        Args:
            self:
                Value supplied to this callable.
            payload:
                Value supplied to this callable.
            writable:
                Value supplied to this callable.
            on_close:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._payload = payload
        self._writable = writable
        self._on_close = on_close
        self.closed = False

    def read(self) -> bytes:
        """Handle read.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self._payload

    def write(self, payload: bytes) -> int:
        """Handle write.

        Args:
            self:
                Value supplied to this callable.
            payload:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            OSError:
                Raised when this callable hits the corresponding error path.
        """
        if not self._writable:
            msg = "remote file opened as read-only"
            raise OSError(msg)
        self._payload += payload
        return len(payload)

    def close(self) -> None:
        """Handle close.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.closed = True
        if self._on_close is not None:
            self._on_close(self._payload)


class _FakeSftpClient:
    """Test helper for FakeSftpClient.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(
        self,
        listing: dict[str, list[_FakeSftpEntry]],
        file_bytes: dict[str, bytes],
    ) -> None:
        """Initialize the test helper state.

        Args:
            self:
                Value supplied to this callable.
            listing:
                Value supplied to this callable.
            file_bytes:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._listing = listing
        self._file_bytes = file_bytes
        self._directories = {"/"}
        for remote_path in listing:
            current_path = remote_path
            while current_path and current_path != "/":
                self._directories.add(current_path)
                current_path = current_path.rsplit("/", 1)[0] or "/"
        self.actions: list[str] = []

    def listdir_attr(self, remote_path: str) -> list[_FakeSftpEntry]:
        """Handle listdir attr.

        Args:
            self:
                Value supplied to this callable.
            remote_path:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append(f"listdir_attr:{remote_path}")
        return list(self._listing.get(remote_path, []))

    def file(self, remote_path: str, *, mode: str) -> _FakeRemoteFile:
        """Handle file.

        Args:
            self:
                Value supplied to this callable.
            remote_path:
                Value supplied to this callable.
            mode:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append(f"file:{remote_path}:{mode}")
        if mode == "wb":
            return _FakeRemoteFile(
                writable=True,
                on_close=lambda payload: self._file_bytes.__setitem__(
                    remote_path, payload
                ),
            )
        return _FakeRemoteFile(self._file_bytes[remote_path])

    def chdir(self, remote_path: str) -> None:
        """Handle chdir.

        Args:
            self:
                Value supplied to this callable.
            remote_path:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append(f"chdir:{remote_path}")

    def stat(self, remote_path: str) -> _FakeSftpEntry:
        """Handle stat.

        Args:
            self:
                Value supplied to this callable.
            remote_path:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            OSError:
                Raised when this callable hits the corresponding error path.
        """
        self.actions.append(f"stat:{remote_path}")
        if remote_path not in self._directories:
            msg = f"missing directory {remote_path}"
            raise OSError(msg)
        return _FakeSftpEntry(remote_path.rsplit("/", 1)[-1], 0o040755, 0)

    def mkdir(self, remote_path: str) -> None:
        """Handle mkdir.

        Args:
            self:
                Value supplied to this callable.
            remote_path:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append(f"mkdir:{remote_path}")
        self._directories.add(remote_path)
        self._listing.setdefault(remote_path, [])

    def close(self) -> None:
        """Handle close.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append("sftp_close")


class _FakeSshClient:
    """Test helper for FakeSshClient.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(self, sftp_client: _FakeSftpClient) -> None:
        """Initialize the test helper state.

        Args:
            self:
                Value supplied to this callable.
            sftp_client:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._sftp_client = sftp_client
        self.actions: list[str] = []

    def load_system_host_keys(self) -> None:
        """Handle load system host keys.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append("load_system_host_keys")

    def connect(
        self,
        *,
        hostname: str,
        port: int,
        username: str,
        password: str,
        timeout: int,
    ) -> None:
        """Handle connect.

        Args:
            self:
                Value supplied to this callable.
            hostname:
                Value supplied to this callable.
            port:
                Value supplied to this callable.
            username:
                Value supplied to this callable.
            password:
                Value supplied to this callable.
            timeout:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append(
            f"connect:{hostname}:{port}:{username}:{password}:{timeout}"
        )

    def open_sftp(self) -> _FakeSftpClient:
        """Handle open sftp.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append("open_sftp")
        return self._sftp_client

    def close(self) -> None:
        """Handle close.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.actions.append("ssh_close")


def test_sftp_provider_lists_remote_files_recursively(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sftp provider lists remote files recursively.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    sftp_client = _FakeSftpClient(
        listing={
            "/srv/app": [
                _FakeSftpEntry("locale", 0o040755, 0),
                _FakeSftpEntry("README.md", 0o100644, 12),
            ],
            "/srv/app/locale": [
                _FakeSftpEntry("es.po", 0o100644, 20),
            ],
        },
        file_bytes={},
    )
    ssh_client = _FakeSshClient(sftp_client)
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)
    provider = ssh.SFTPRemoteConnectionProvider()

    remote_files = provider.list_remote_files(_build_ssh_config())

    assert [remote_file.relative_path for remote_file in remote_files] == [
        "locale/es.po",
        "README.md",
    ]
    assert sftp_client.actions == [
        "listdir_attr:/srv/app",
        "listdir_attr:/srv/app/locale",
        "sftp_close",
    ]
    assert ssh_client.actions == [
        "open_sftp",
        "ssh_close",
    ]


def test_sftp_provider_skips_symlinks_and_special_files_during_listing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sftp provider skips symlinks and special files during listing.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    sftp_client = _FakeSftpClient(
        listing={
            "/srv/app": [
                _FakeSftpEntry("messages.po", 0o100644, 8),
                _FakeSftpEntry("venv-lib64", 0o120777, 0),
                _FakeSftpEntry("socket", 0o140777, 0),
            ],
        },
        file_bytes={},
    )
    ssh_client = _FakeSshClient(sftp_client)
    progress_events: list[str] = []
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)

    remote_files = ssh.SFTPRemoteConnectionProvider().list_remote_files(
        _build_ssh_config(),
        progress_callback=lambda event: progress_events.append(
            event.command_text or ""
        ),
    )

    assert [remote_file.relative_path for remote_file in remote_files] == [
        "messages.po"
    ]
    assert "SFTP SKIP /srv/app/venv-lib64" in progress_events
    assert "SFTP SKIP /srv/app/socket" in progress_events


def test_sftp_provider_downloads_remote_file_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sftp provider downloads remote file bytes.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    sftp_client = _FakeSftpClient(
        listing={},
        file_bytes={"/srv/app/messages.po": b'msgid "hello"\n'},
    )
    ssh_client = _FakeSshClient(sftp_client)
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)
    provider = ssh.SFTPRemoteConnectionProvider()

    file_bytes = provider.download_file(_build_ssh_config(), "/srv/app/messages.po")

    assert file_bytes == b'msgid "hello"\n'
    assert sftp_client.actions == [
        "file:/srv/app/messages.po:rb",
        "sftp_close",
    ]
    assert ssh_client.actions == [
        "open_sftp",
        "ssh_close",
    ]


def test_scp_provider_lists_remote_files(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify scp provider lists remote files.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    sftp_client = _FakeSftpClient(
        listing={"/srv/app": [_FakeSftpEntry("messages.po", 0o100644, 8)]},
        file_bytes={},
    )
    ssh_client = _FakeSshClient(sftp_client)
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)

    remote_files = ssh.SCPRemoteConnectionProvider().list_remote_files(
        _build_ssh_config("scp")
    )

    assert [remote_file.relative_path for remote_file in remote_files] == [
        "messages.po"
    ]


def test_scp_provider_downloads_remote_file_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify scp provider downloads remote file bytes.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    sftp_client = _FakeSftpClient(
        listing={},
        file_bytes={"/srv/app/messages.po": b"payload"},
    )
    ssh_client = _FakeSshClient(sftp_client)
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)

    payload = ssh.SCPRemoteConnectionProvider().download_file(
        _build_ssh_config("scp"),
        "/srv/app/messages.po",
    )

    assert payload == b"payload"


def test_iter_ssh_files_wraps_listing_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify iter ssh files wraps listing errors.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """

    class _ListingFailingSftpClient(_FakeSftpClient):
        """Test helper for ListingFailingSftpClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        def __init__(self) -> None:
            """Initialize the test helper state.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            super().__init__(listing={}, file_bytes={})

        @override
        def listdir_attr(self, remote_path: str) -> list[_FakeSftpEntry]:
            """Handle listdir attr.

            Args:
                self:
                    Value supplied to this callable.
                remote_path:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "No such file"
            raise OSError(msg)

    ssh_client = _FakeSshClient(_ListingFailingSftpClient())
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)

    with pytest.raises(RemoteConnectionListingError, match="No such file") as error:
        list(ssh._iter_ssh_files(_build_ssh_config()))

    assert error.value.error_code == "remote_path_not_found"


def test_download_ssh_file_wraps_transport_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify download ssh file wraps transport errors.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """

    class _DownloadFailingSftpClient(_FakeSftpClient):
        """Test helper for DownloadFailingSftpClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        def __init__(self) -> None:
            """Initialize the test helper state.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            super().__init__(listing={}, file_bytes={})

        @override
        def file(self, remote_path: str, *, mode: str) -> _FakeRemoteFile:
            """Handle file.

            Args:
                self:
                    Value supplied to this callable.
                remote_path:
                    Value supplied to this callable.
                mode:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "Broken pipe"
            raise OSError(msg)

    ssh_client = _FakeSshClient(_DownloadFailingSftpClient())
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)

    with pytest.raises(
        RemoteConnectionDownloadError,
        match=r"Failed to download remote file '/srv/app/messages\.po'.*Broken pipe",
    ) as error:
        ssh._download_ssh_file(
            _build_ssh_config(), "/srv/app/messages.po", None, "SFTP"
        )

    assert error.value.error_code == "transport_io_failed"


def test_download_ssh_file_explains_generic_sftp_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify download ssh file explains generic sftp failures.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """

    class _DownloadFailingSftpClient(_FakeSftpClient):
        """Test helper for DownloadFailingSftpClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        def __init__(self) -> None:
            """Initialize the test helper state.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            super().__init__(listing={}, file_bytes={})

        @override
        def file(self, remote_path: str, *, mode: str) -> _FakeRemoteFile:
            """Handle file.

            Args:
                self:
                    Value supplied to this callable.
                remote_path:
                    Value supplied to this callable.
                mode:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "Failure"
            raise OSError(msg)

    ssh_client = _FakeSshClient(_DownloadFailingSftpClient())
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)

    with pytest.raises(
        RemoteConnectionDownloadError,
        match=r"generic SFTP failure.*directory, symlink, special file",
    ) as error:
        ssh._download_ssh_file(_build_ssh_config(), "/srv/app/venv/lib64", None, "SCP")

    assert error.value.error_code == "download_failed"


def test_download_ssh_file_reads_and_closes_remote_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify download ssh file reads and closes remote file.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    sftp_client = _FakeSftpClient(
        listing={},
        file_bytes={"/srv/app/messages.po": b"payload"},
    )
    ssh_client = _FakeSshClient(sftp_client)
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)

    payload = ssh._download_ssh_file(
        _build_ssh_config(), "/srv/app/messages.po", None, "SFTP"
    )

    assert payload == b"payload"
    assert sftp_client.actions == [
        "file:/srv/app/messages.po:rb",
        "sftp_close",
    ]
    assert ssh_client.actions == [
        "open_sftp",
        "ssh_close",
    ]


def test_ssh_emit_progress_ignores_missing_callbacks() -> None:
    """Verify ssh emit progress ignores missing callbacks.

    Returns:
        value:
            Structured value returned by this callable.
    """
    ssh._emit_progress(None, cast(Any, object()))


def test_ssh_emit_progress_calls_callback() -> None:
    """Verify ssh emit progress calls callback.

    Returns:
        value:
            Structured value returned by this callable.
    """
    events: list[object] = []

    ssh._emit_progress(events.append, cast(Any, object()))

    assert len(events) == 1


def test_connect_ssh_client_wraps_paramiko_ssh_exceptions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify connect ssh client wraps paramiko ssh exceptions.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        _FakeSshError:
            Raised when this callable hits the corresponding error path.
    """

    class _FakeSshError(OSError):
        """Test helper for FakeSshError.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        pass

    class _FailingSshClient(_FakeSshClient):
        """Test helper for FailingSshClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @override
        def connect(
            self,
            *,
            hostname: str,
            port: int,
            username: str,
            password: str,
            timeout: int,
        ) -> None:
            """Handle connect.

            Args:
                self:
                    Value supplied to this callable.
                hostname:
                    Value supplied to this callable.
                port:
                    Value supplied to this callable.
                username:
                    Value supplied to this callable.
                password:
                    Value supplied to this callable.
                timeout:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                _FakeSshError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "ssh transport failed"
            raise _FakeSshError(msg)

    monkeypatch.setattr(
        ssh,
        "import_module",
        lambda module_name: SimpleNamespace(SSHException=_FakeSshError),
    )
    monkeypatch.setattr(
        ssh,
        "_build_ssh_client",
        lambda: _FailingSshClient(_FakeSftpClient(listing={}, file_bytes={})),
    )

    with pytest.raises(OSError, match="ssh transport failed"):
        ssh._connect_ssh_client(_build_ssh_config())


def test_ssh_remote_path_helper_joins_root_paths() -> None:
    """Verify ssh remote path helper joins root paths.

    Returns:
        value:
            Structured value returned by this callable.
    """
    assert ssh._join_remote_path("/", "messages.po") == "/messages.po"


def test_build_ssh_client_uses_paramiko_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify build ssh client uses paramiko factory.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    sentinel = object()
    monkeypatch.setattr(
        ssh,
        "import_module",
        lambda module_name: (
            SimpleNamespace(SSHClient=lambda: sentinel)
            if module_name == "paramiko"
            else None
        ),
    )

    assert ssh._build_ssh_client() is sentinel


def test_base_remote_provider_short_lived_operations_delegate_and_close_sessions() -> (
    None
):
    """Verify base remote provider short lived operations delegate and close sessions.

    Returns:
        value:
            Structured value returned by this callable.
    """

    @dataclass
    class _DownloadSession(_ListBackedSession):
        """Test helper for DownloadSession.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @staticmethod
        def download_file(remote_path: str, progress_callback: Any = None) -> bytes:
            """Handle download file.

            Args:
                remote_path:
                    Value supplied to this callable.
                progress_callback:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            return b"payload"

    class _OperationBackedProvider(BaseRemoteConnectionProvider):
        """Test helper for OperationBackedProvider.

        Attributes:
            descriptor:
                Documented attribute exposed by this type.
        """

        descriptor = RemoteConnectionTypeDescriptor(
            connection_type="sftp",
            display_name="SFTP",
            default_port=22,
        )

        def __init__(self) -> None:
            """Initialize the test helper state.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            self.download_session = _DownloadSession(files=[])
            self.ensure_session = _ListBackedSession(files=[])
            self.upload_session = _ListBackedSession(files=[])
            self._opened_sessions = [
                self.download_session,
                self.ensure_session,
                self.upload_session,
            ]

        @override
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
                success=True,
                connection_type=config.connection_type,
                host=config.host,
                port=config.port,
                message="ok",
                error_code=None,
            )

        def open_session(self, config: RemoteConnectionConfig) -> _ListBackedSession:
            """Handle open session.

            Args:
                self:
                    Value supplied to this callable.
                config:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            return self._opened_sessions.pop(0)

    provider = _OperationBackedProvider()

    payload = provider.download_file(_build_ssh_config(), "/srv/app/messages.po")
    created_segments = provider.ensure_remote_directory(
        _build_ssh_config(), "/srv/app/locale"
    )
    provider.upload_file(_build_ssh_config(), "/srv/app/messages.po", b"hola")

    assert payload == b"payload"
    assert created_segments == 1
    assert provider.upload_session.uploaded_files == {"/srv/app/messages.po": b"hola"}
    assert provider.download_session.close_calls == 1
    assert provider.ensure_session.close_calls == 1
    assert provider.upload_session.close_calls == 1


def test_ftp_session_wraps_remote_directory_creation_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ftp session wraps remote directory creation failures.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """

    class _DirectoryFailingFtpClient(_FakeFtpClient):
        """Test helper for DirectoryFailingFtpClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        def mkd(self, remote_path: str) -> str:
            """Handle mkd.

            Args:
                self:
                    Value supplied to this callable.
                remote_path:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            self.actions.append(f"mkd:{remote_path}")
            msg = f"cannot create {remote_path}"
            raise OSError(msg)

    fake_client = _DirectoryFailingFtpClient(
        actions=[], listing={"/srv/app": []}, file_bytes={}
    )
    provider = ftp.FTPRemoteConnectionProvider()
    monkeypatch.setattr(provider, "_build_client", lambda: fake_client)
    session = provider.open_session(_build_ftp_config())

    with pytest.raises(
        RemoteConnectionOperationError,
        match="cannot create /srv/app/locale",
    ) as error:
        session.ensure_remote_directory("/srv/app/locale")

    assert error.value.error_code == "remote_directory_failed"


def test_ftp_provider_wraps_upload_failures_as_os_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ftp provider wraps upload failures as os errors.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """

    class _UploadFailingFtpClient(_FakeFtpClient):
        """Test helper for UploadFailingFtpClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        def storbinary(self, command: str, payload: Any) -> str:
            """Handle storbinary.

            Args:
                self:
                    Value supplied to this callable.
                command:
                    Value supplied to this callable.
                payload:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            self.actions.append(f"storbinary:{command}")
            msg = "upload failed for remote file"
            raise OSError(msg)

    fake_client = _UploadFailingFtpClient(
        actions=[], listing={"/srv/app": []}, file_bytes={}
    )
    provider = ftp.FTPRemoteConnectionProvider()
    monkeypatch.setattr(provider, "_build_client", lambda: fake_client)

    with pytest.raises(
        RemoteConnectionOperationError,
        match="upload failed for remote file",
    ) as error:
        provider.upload_file(_build_ftp_config(), "/srv/app/messages.po", b"payload")

    assert error.value.error_code == "upload_failed"


def test_close_ftp_client_ignores_socket_close_failures_after_quit_os_error() -> None:
    """Verify close ftp client ignores socket close failures after quit os error.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """

    class _SocketCloseFailingFtpClient:
        """Test helper for SocketCloseFailingFtpClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @staticmethod
        def quit() -> None:
            """Handle quit.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "network down"
            raise OSError(msg)

        @staticmethod
        def close() -> None:
            """Handle close.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "socket close failed"
            raise OSError(msg)

    ftp._close_ftp_client(cast(Any, _SocketCloseFailingFtpClient()))


def test_close_ftp_socket_ignores_attribute_errors() -> None:
    """Verify close ftp socket ignores attribute errors.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AttributeError:
            Raised when this callable hits the corresponding error path.
    """

    class _AttributeFailingFtpSocket:
        """Test helper for AttributeFailingFtpSocket.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @staticmethod
        def close() -> None:
            """Handle close.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                AttributeError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "close unavailable"
            raise AttributeError(msg)

    ftp._close_ftp_socket(cast(Any, _AttributeFailingFtpSocket()))


def test_ftp_emit_progress_calls_callback() -> None:
    """Verify ftp emit progress calls callback.

    Returns:
        value:
            Structured value returned by this callable.
    """
    events: list[object] = []

    ftp._emit_progress(events.append, cast(Any, object()))

    assert len(events) == 1


def test_ftp_error_type_helpers_cover_directory_upload_and_default_cases() -> None:
    """Verify ftp error type helpers cover directory upload and default cases.

    Returns:
        value:
            Structured value returned by this callable.
    """
    assert (
        ftp._ftp_error_type_for(
            error_code="remote_directory_failed",
            default_code="remote_directory_failed",
        )
        is RemoteConnectionDirectoryError
    )
    assert (
        ftp._ftp_error_type_for(
            error_code="upload_failed",
            default_code="upload_failed",
        )
        is RemoteConnectionUploadError
    )
    assert (
        ftp._ftp_error_type_for(
            error_code="other_failure",
            default_code="other_failure",
        )
        is RemoteConnectionOperationError
    )


def test_sftp_session_wraps_remote_directory_creation_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sftp session wraps remote directory creation failures.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """

    class _DirectoryFailingSftpClient(_FakeSftpClient):
        """Test helper for DirectoryFailingSftpClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        def mkdir(self, remote_path: str) -> None:
            """Handle mkdir.

            Args:
                self:
                    Value supplied to this callable.
                remote_path:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            self.actions.append(f"mkdir:{remote_path}")
            msg = f"cannot create {remote_path}"
            raise OSError(msg)

    sftp_client = _DirectoryFailingSftpClient(listing={"/srv/app": []}, file_bytes={})
    ssh_client = _FakeSshClient(sftp_client)
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)
    session = ssh.SFTPRemoteConnectionProvider().open_session(_build_ssh_config())

    with pytest.raises(
        RemoteConnectionOperationError,
        match="cannot create /srv/app/locale",
    ) as error:
        session.ensure_remote_directory("/srv/app/locale")

    assert error.value.error_code == "remote_directory_failed"


def test_sftp_session_wraps_upload_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sftp session wraps upload errors.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """

    class _UploadFailingSftpClient(_FakeSftpClient):
        """Test helper for UploadFailingSftpClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @override
        def file(self, remote_path: str, *, mode: str) -> _FakeRemoteFile:
            """Handle file.

            Args:
                self:
                    Value supplied to this callable.
                remote_path:
                    Value supplied to this callable.
                mode:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "Broken pipe"
            raise OSError(msg)

    sftp_client = _UploadFailingSftpClient(listing={}, file_bytes={})
    ssh_client = _FakeSshClient(sftp_client)
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)
    session = ssh.SFTPRemoteConnectionProvider().open_session(_build_ssh_config())

    with pytest.raises(RemoteConnectionOperationError, match="Broken pipe") as error:
        session.upload_file("/srv/app/messages.po", b"payload")

    assert error.value.error_code == "transport_io_failed"


def test_iter_ssh_files_wraps_open_sftp_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify iter ssh files wraps open sftp failures.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """

    class _OpenSftpFailingSshClient(_FakeSshClient):
        """Test helper for OpenSftpFailingSshClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        def open_sftp(self) -> _FakeSftpClient:
            """Handle open sftp.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            self.actions.append("open_sftp")
            msg = "Broken pipe"
            raise OSError(msg)

    ssh_client = _OpenSftpFailingSshClient(_FakeSftpClient(listing={}, file_bytes={}))
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)

    with pytest.raises(RemoteConnectionTransportError, match="Broken pipe") as error:
        list(ssh._iter_ssh_files(_build_ssh_config()))

    assert error.value.error_code == "transport_io_failed"
    assert ssh_client.actions == ["open_sftp", "ssh_close"]


def test_download_ssh_file_wraps_open_sftp_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify download ssh file wraps open sftp failures.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """

    class _OpenSftpFailingSshClient(_FakeSshClient):
        """Test helper for OpenSftpFailingSshClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        def open_sftp(self) -> _FakeSftpClient:
            """Handle open sftp.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                OSError:
                    Raised when this callable hits the corresponding error path.
            """
            self.actions.append("open_sftp")
            msg = "Broken pipe"
            raise OSError(msg)

    ssh_client = _OpenSftpFailingSshClient(_FakeSftpClient(listing={}, file_bytes={}))
    monkeypatch.setattr(ssh, "_connect_ssh_client", lambda config: ssh_client)

    with pytest.raises(RemoteConnectionTransportError, match="Broken pipe") as error:
        ssh._download_ssh_file(
            _build_ssh_config(), "/srv/app/messages.po", None, "SFTP"
        )

    assert error.value.error_code == "transport_io_failed"
    assert ssh_client.actions == ["open_sftp", "ssh_close"]


def test_connect_ssh_client_handles_missing_paramiko_module_during_host_key_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify connect ssh client handles missing paramiko module during host key policy.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        ModuleNotFoundError:
            Raised when this callable hits the corresponding error path.
    """
    fake_client = _FakeSshClient(_FakeSftpClient(listing={}, file_bytes={}))

    def _missing_paramiko(module_name: str) -> None:
        """Handle missing paramiko.

        Args:
            module_name:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ModuleNotFoundError:
                Raised when this callable hits the corresponding error path.
        """
        msg = "No module named 'paramiko'"
        raise ModuleNotFoundError(msg)

    config = RemoteConnectionConfigInput(
        connection_type="sftp",
        host="example.test",
        port=22,
        username="deploy",
        password="secret",
        remote_path="/srv/app",
        flags=RemoteConnectionFlags(verify_host=False),
    )
    monkeypatch.setattr(ssh, "_build_ssh_client", lambda: fake_client)
    monkeypatch.setattr(ssh, "_load_paramiko_module_if_available", lambda: None)
    monkeypatch.setattr(ssh, "import_module", _missing_paramiko)

    with pytest.raises(RemoteConnectionDependencyError) as error:
        ssh._connect_ssh_client(config)

    assert error.value.error_code == "missing_dependency"
    assert fake_client.actions == ["load_system_host_keys", "ssh_close"]


def test_load_paramiko_helpers_handle_missing_module(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify load paramiko helpers handle missing module.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        ModuleNotFoundError:
            Raised when this callable hits the corresponding error path.
    """

    def _missing_paramiko(module_name: str) -> None:
        """Handle missing paramiko.

        Args:
            module_name:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ModuleNotFoundError:
                Raised when this callable hits the corresponding error path.
        """
        msg = "No module named 'paramiko'"
        raise ModuleNotFoundError(msg)

    monkeypatch.setattr(ssh, "import_module", _missing_paramiko)

    assert ssh._load_paramiko_module_if_available() is None
    assert ssh._ssh_runtime_error_types() == (OSError, TimeoutError, EOFError)


def test_configure_host_key_policy_imports_paramiko_when_needed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verify configure host key policy imports paramiko when needed.

    Args:
        monkeypatch:
            Value supplied to this callable.
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    actions: list[str] = []

    class _FakeAutoAddPolicy:
        """Test helper for FakeAutoAddPolicy.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        pass

    class _RecordingSshClient:
        """Test helper for RecordingSshClient.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @staticmethod
        def load_system_host_keys() -> None:
            """Handle load system host keys.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            actions.append("load_system_host_keys")

        @staticmethod
        def load_host_keys(filename: str) -> None:
            """Handle load host keys.

            Args:
                filename:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            actions.append(f"load_host_keys:{filename}")

        @staticmethod
        def set_missing_host_key_policy(policy: object) -> None:
            """Handle set missing host key policy.

            Args:
                policy:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            actions.append(f"set_policy:{policy.__class__.__name__}")

    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(
        ssh,
        "import_module",
        lambda module_name: SimpleNamespace(AutoAddPolicy=_FakeAutoAddPolicy),
    )
    ssh._configure_host_key_policy(
        ssh_client=_RecordingSshClient(),
        config=RemoteConnectionConfigInput(
            connection_type="sftp",
            host="example.test",
            port=22,
            username="deploy",
            password="secret",
            remote_path="/srv/app",
            flags=RemoteConnectionFlags(verify_host=False),
        ),
        paramiko_module=None,
    )

    assert actions[:3] == [
        "load_system_host_keys",
        f"load_host_keys:{tmp_path / '.ssh' / 'known_hosts'}",
        "set_policy:_FakeAutoAddPolicy",
    ]


def test_ssh_error_type_helpers_cover_remaining_error_categories() -> None:
    """Verify ssh error type helpers cover remaining error categories.

    Returns:
        value:
            Structured value returned by this callable.
    """
    assert (
        ssh._ssh_error_type_for(
            error_code="missing_dependency",
            default_code="ssh_connection_failed",
        )
        is RemoteConnectionDependencyError
    )
    assert (
        ssh._ssh_error_type_for(
            error_code="remote_directory_failed",
            default_code="remote_directory_failed",
        )
        is RemoteConnectionDirectoryError
    )
    assert (
        ssh._ssh_error_type_for(
            error_code="upload_failed",
            default_code="upload_failed",
        )
        is RemoteConnectionUploadError
    )
    assert (
        ssh._ssh_error_type_for(
            error_code="other_failure",
            default_code="other_failure",
        )
        is RemoteConnectionOperationError
    )
