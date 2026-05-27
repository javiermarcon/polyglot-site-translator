"""Base classes for discoverable remote connection providers and sessions."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence
from itertools import islice

from polyglot_site_translator.domain.remote_connections.contracts import (
    DEFAULT_MATERIALIZED_REMOTE_FILE_LIMIT,
    RemoteConnectionSession,
)
from polyglot_site_translator.domain.remote_connections.models import (
    RemoteConnectionConfig,
    RemoteConnectionConfigInput,
    RemoteConnectionSessionState,
    RemoteConnectionTestResult,
    RemoteConnectionTypeDescriptor,
)
from polyglot_site_translator.domain.sync.models import (
    RemoteSyncFile,
    SyncProgressCallback,
    SyncProgressEvent,
    SyncProgressStage,
)


class RemoteConnectionOperationError(OSError):
    """Concrete remote operation failure with a stable structured error code.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(self, *, error_code: str, message: str) -> None:
        """Capture the stable provider-facing error code alongside the transport.

        message.

        Args:
            self:
                Value supplied to this callable.
            error_code:
                Value supplied to this callable.
            message:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        super().__init__(message)
        self.error_code = error_code


class RemoteConnectionDependencyError(RemoteConnectionOperationError):
    """Raised when a remote provider cannot run because a dependency is missing.

    Attributes:
        None: This type does not declare class-level attributes.
    """


class RemoteConnectionConfigurationError(RemoteConnectionOperationError):
    """Raised when local provider configuration prevents a remote operation.

    Attributes:
        None: This type does not declare class-level attributes.
    """


class RemoteConnectionTransportError(RemoteConnectionOperationError):
    """Raised when opening or using the remote transport fails.

    Attributes:
        None: This type does not declare class-level attributes.
    """


class RemoteConnectionListingError(RemoteConnectionOperationError):
    """Raised when remote file discovery fails.

    Attributes:
        None: This type does not declare class-level attributes.
    """


class RemoteConnectionDownloadError(RemoteConnectionOperationError):
    """Raised when a remote file download fails.

    Attributes:
        None: This type does not declare class-level attributes.
    """


class RemoteConnectionDirectoryError(RemoteConnectionOperationError):
    """Raised when remote directory preparation fails.

    Attributes:
        None: This type does not declare class-level attributes.
    """


class RemoteConnectionUploadError(RemoteConnectionOperationError):
    """Raised when uploading a remote file fails.

    Attributes:
        None: This type does not declare class-level attributes.
    """


def normalize_common_transport_failure(
    error: BaseException,
    *,
    default_code: str,
    authentication_patterns: Sequence[str],
) -> tuple[str, str]:
    """Normalize transport errors shared by FTP and SSH providers.

    Args:
        error:
            Transport exception raised by the concrete client.
        default_code:
            Error code used when no common classification matches.
        authentication_patterns:
            Protocol-specific authentication messages to classify uniformly.

    Returns:
        tuple[str, str]:
            Pair containing a usable error message and its common structured
            code. Protocol-specific callers may refine the default code.
    """
    error_message = str(error).strip() or default_code.replace("_", " ")
    normalized_message = error_message.lower()
    common_patterns = (
        (
            "dns_resolution_failed",
            (
                "temporary failure in name resolution",
                "name or service not known",
                "nodename nor servname provided",
                "getaddrinfo failed",
            ),
        ),
        ("connection_timeout", ("timed out", "timeout")),
        ("connection_refused", ("connection refused", "actively refused")),
        ("authentication_failed", authentication_patterns),
    )
    for error_code, patterns in common_patterns:
        if any(pattern in normalized_message for pattern in patterns):
            return error_message, error_code
    return error_message, default_code


def build_connection_test_result(
    config: RemoteConnectionConfigInput,
    *,
    success: bool,
    message: str,
    error_code: str | None = None,
) -> RemoteConnectionTestResult:
    """Build a transport-independent remote connection test result.

    Args:
        config:
            Operator-supplied remote endpoint fields used in the probe.
        success:
            Whether the provider completed its connection probe.
        message:
            Operator-facing result detail.
        error_code:
            Structured failure code, or ``None`` for a successful probe.

    Returns:
        RemoteConnectionTestResult:
            Uniform connection-test result shared by transport providers.
    """
    return RemoteConnectionTestResult(
        success=success,
        connection_type=config.connection_type,
        host=config.host,
        port=config.port,
        message=message,
        error_code=error_code,
    )


def format_connection_test_error(
    *,
    config: RemoteConnectionConfigInput,
    transport_label: str,
    error: RemoteConnectionOperationError,
) -> str:
    """Format a provider connection-probe failure consistently.

    Args:
        config:
            Operator-supplied remote endpoint fields used in the probe.
        transport_label:
            Human-readable transport name such as ``FTP`` or ``SSH``.
        error:
            Structured provider error including its stable failure code.

    Returns:
        str:
            Operator-facing message containing endpoint and failure detail.
    """
    return (
        f"{transport_label} connection test failed for {config.connection_type} "
        f"{config.host}:{config.port} at remote path '{config.remote_path}'. "
        f"Cause ({error.error_code}): {error}"
    )


def build_failed_connection_test_result(
    config: RemoteConnectionConfigInput,
    transport_label: str,
    error: RemoteConnectionOperationError,
) -> RemoteConnectionTestResult:
    """Build a failed connection probe result from a provider error.

    Args:
        config:
            Operator-supplied remote endpoint fields used in the probe.
        transport_label:
            Human-readable transport name.
        error:
            Structured provider failure.

    Returns:
        RemoteConnectionTestResult:
            Failure result with formatted diagnostic and stable error code.
    """
    return build_connection_test_result(
        config,
        success=False,
        message=format_connection_test_error(
            config=config,
            transport_label=transport_label,
            error=error,
        ),
        error_code=error.error_code,
    )


def emit_transport_progress(
    progress_callback: SyncProgressCallback | None,
    *,
    stage: SyncProgressStage,
    message: str,
    command_text: str,
) -> None:
    """Publish one transport progress event when observation is enabled.

    Args:
        progress_callback:
            Optional observer for synchronization progress.
        stage:
            Current lifecycle stage for the reported operation.
        message:
            Human-readable operation description.
        command_text:
            Sanitized transport command summary.

    Returns:
        None.
    """
    if progress_callback is not None:
        progress_callback(
            SyncProgressEvent(
                stage=stage,
                message=message,
                command_text=command_text,
            )
        )


def report_remote_download(
    progress_callback: SyncProgressCallback | None,
    transport_label: str,
    command: str,
    remote_path: str,
) -> None:
    """Report the start of a provider download operation.

    Args:
        progress_callback:
            Optional observer for synchronization progress.
        transport_label:
            Short protocol label rendered in the command log.
        command:
            Protocol-specific download command name.
        remote_path:
            Remote file that will be downloaded.

    Returns:
        None.
    """
    emit_transport_progress(
        progress_callback,
        stage=SyncProgressStage.DOWNLOADING_FILE,
        message=f"Downloading remote file {remote_path}.",
        command_text=f"{transport_label} {command} {remote_path}",
    )


def report_remote_connect(
    progress_callback: SyncProgressCallback | None,
    transport_label: str,
    host: str,
    port: int,
) -> None:
    """Report connection establishment for a reusable remote session.

    Args:
        progress_callback:
            Optional observer for synchronization progress.
        transport_label:
            Short protocol label rendered in the command log.
        host:
            Remote server hostname.
        port:
            Remote server port.

    Returns:
        None.
    """
    endpoint = f"{host}:{port}"
    emit_transport_progress(
        progress_callback,
        stage=SyncProgressStage.LISTING_REMOTE,
        message=f"Connecting to {endpoint} for remote sync.",
        command_text=f"{transport_label} CONNECT {endpoint}",
    )


def report_remote_upload(
    progress_callback: SyncProgressCallback | None,
    transport_label: str,
    command: str,
    remote_path: str,
) -> None:
    """Report the start of a provider upload operation.

    Args:
        progress_callback:
            Optional observer for synchronization progress.
        transport_label:
            Short protocol label rendered in the command log.
        command:
            Protocol-specific upload command name.
        remote_path:
            Remote file that will receive uploaded bytes.

    Returns:
        None.
    """
    emit_transport_progress(
        progress_callback,
        stage=SyncProgressStage.UPLOADING_FILE,
        message=f"Uploading local file into {remote_path}.",
        command_text=f"{transport_label} {command} {remote_path}",
    )


def report_remote_directory_creation(
    progress_callback: SyncProgressCallback | None,
    transport_label: str,
    current_path: str,
) -> None:
    """Report creation of a missing directory segment.

    Args:
        progress_callback:
            Optional observer for synchronization progress.
        transport_label:
            Short protocol label rendered in the command log.
        current_path:
            Directory segment being created.

    Returns:
        None.
    """
    emit_transport_progress(
        progress_callback,
        stage=SyncProgressStage.PREPARING_REMOTE,
        message=f"Creating remote directory {current_path}.",
        command_text=f"{transport_label} MKDIR {current_path}",
    )


def report_remote_listing(
    progress_callback: SyncProgressCallback | None,
    transport_label: str,
    command: str,
    current_path: str,
) -> None:
    """Report traversal of one remote directory.

    Args:
        progress_callback:
            Optional observer for synchronization progress.
        transport_label:
            Short protocol label rendered in the command log.
        command:
            Protocol-specific directory-listing command name.
        current_path:
            Remote directory being inspected.

    Returns:
        None.
    """
    emit_transport_progress(
        progress_callback,
        stage=SyncProgressStage.LISTING_REMOTE,
        message=f"Listing remote directory {current_path}.",
        command_text=f"{transport_label} {command} {current_path}",
    )


def remote_directory_segments(remote_path: str) -> tuple[str, ...]:
    """Return cumulative POSIX directory segments for remote creation.

    Args:
        remote_path:
            Normalized or unnormalized absolute remote directory path.

    Returns:
        tuple[str, ...]:
            Absolute cumulative directory paths, excluding the root itself.
    """
    segments: list[str] = []
    current_path = ""
    for segment in (part for part in remote_path.split("/") if part):
        current_path = f"{current_path}/{segment}" if current_path else f"/{segment}"
        segments.append(current_path)
    return tuple(segments)


class BaseRemoteConnectionSession(ABC):
    """Reusable remote connection session with state and controlled connect retries.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(
        self, config: RemoteConnectionConfig, *, max_connect_attempts: int = 2
    ) -> None:
        """Store remote config and initialize lifecycle state for a reusable session.

        Args:
            self:
                Value supplied to this callable.
            config:
                Value supplied to this callable.
            max_connect_attempts:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ValueError:
                Raised when this callable hits the corresponding error path.
        """
        if max_connect_attempts <= 0:
            msg = "max_connect_attempts must be a positive integer."
            raise ValueError(msg)
        self._config = config
        self._max_connect_attempts = max_connect_attempts
        self._state = RemoteConnectionSessionState.CLOSED

    @property
    def state(self) -> RemoteConnectionSessionState:
        """Return the current session lifecycle state.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self._state

    def iter_remote_files(
        self,
        progress_callback: SyncProgressCallback | None = None,
    ) -> Iterable[RemoteSyncFile]:
        """Yield remote files incrementally using the current session.

        Args:
            self:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._ensure_open(progress_callback)
        return self._iter_remote_files(progress_callback)

    def download_file(
        self,
        remote_path: str,
        progress_callback: SyncProgressCallback | None = None,
    ) -> bytes:
        """Download a remote file through the current session.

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
        self._ensure_open(progress_callback)
        return self._download_file(remote_path, progress_callback)

    def close(
        self,
        progress_callback: SyncProgressCallback | None = None,
    ) -> None:
        """Close the session and release remote resources.

        Args:
            self:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        if self._state is RemoteConnectionSessionState.CLOSED:
            return
        try:
            self._close(progress_callback)
        except RemoteConnectionOperationError:
            self._state = RemoteConnectionSessionState.FAILED
            raise
        finally:
            if self._state is not RemoteConnectionSessionState.FAILED:
                self._state = RemoteConnectionSessionState.CLOSED

    def ensure_remote_directory(
        self,
        remote_path: str,
        progress_callback: SyncProgressCallback | None = None,
    ) -> int:
        """Create a remote directory path through the current session.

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
        self._ensure_open(progress_callback)
        return self._ensure_remote_directory(remote_path, progress_callback)

    def upload_file(
        self,
        remote_path: str,
        contents: bytes,
        progress_callback: SyncProgressCallback | None = None,
    ) -> None:
        """Upload file contents through the current session.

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
        self._ensure_open(progress_callback)
        self._upload_file(remote_path, contents, progress_callback)

    def _ensure_open(self, progress_callback: SyncProgressCallback | None) -> None:
        """Handle ensure open.

        Args:
            self:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            RemoteConnectionOperationError:
                Raised when this callable hits the corresponding error path.
        """
        if self._state is RemoteConnectionSessionState.OPEN:
            return
        if self._state is RemoteConnectionSessionState.FAILED:
            msg = "Remote session is in a failed state."
            raise RemoteConnectionOperationError(
                error_code="remote_session_failed",
                message=msg,
            )
        attempt_number = 1
        while True:
            try:
                self._connect(progress_callback)
            except RemoteConnectionOperationError as error:
                self._reset_after_failed_connect()
                if (
                    attempt_number < self._max_connect_attempts
                    and self._should_retry_connect(error)
                ):
                    attempt_number += 1
                    continue
                self._state = RemoteConnectionSessionState.FAILED
                raise
            self._state = RemoteConnectionSessionState.OPEN
            return

    @staticmethod
    def _should_retry_connect(error: RemoteConnectionOperationError) -> bool:
        """Handle should retry connect.

        Args:
            error:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return error.error_code in {"connection_timeout", "transport_io_failed"}

    @abstractmethod
    def _connect(self, progress_callback: SyncProgressCallback | None) -> None:
        """Open the concrete transport session.

        Args:
            self:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """

    @abstractmethod
    def _iter_remote_files(
        self,
        progress_callback: SyncProgressCallback | None,
    ) -> Iterable[RemoteSyncFile]:
        """Yield remote files using an open concrete transport session.

        Args:
            self:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """

    @abstractmethod
    def _download_file(
        self,
        remote_path: str,
        progress_callback: SyncProgressCallback | None,
    ) -> bytes:
        """Download a remote file using an open concrete transport session.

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

    @abstractmethod
    def _ensure_remote_directory(
        self,
        remote_path: str,
        progress_callback: SyncProgressCallback | None,
    ) -> int:
        """Create a remote directory path using an open concrete transport session.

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

    @abstractmethod
    def _upload_file(
        self,
        remote_path: str,
        contents: bytes,
        progress_callback: SyncProgressCallback | None,
    ) -> None:
        """Upload file contents using an open concrete transport session.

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

    @abstractmethod
    def _close(self, progress_callback: SyncProgressCallback | None) -> None:
        """Close the concrete transport session.

        Args:
            self:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """

    @abstractmethod
    def _reset_after_failed_connect(self) -> None:
        """Reset transport resources after a failed connect attempt.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """


class BaseRemoteConnectionProvider(ABC):
    """Abstract discoverable remote connection provider.

    Attributes:
        descriptor:
            Documented attribute exposed by this type.
    """

    descriptor: RemoteConnectionTypeDescriptor

    @abstractmethod
    def test_connection(
        self,
        config: RemoteConnectionConfigInput,
    ) -> RemoteConnectionTestResult:
        """Attempt a transport-level connection test.

        Args:
            self:
                Value supplied to this callable.
            config:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """

    @abstractmethod
    def open_session(self, config: RemoteConnectionConfig) -> RemoteConnectionSession:
        """Create a reusable remote session for sync workflows.

        Args:
            self:
                Value supplied to this callable.
            config:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """

    def list_remote_files(
        self,
        config: RemoteConnectionConfig,
        progress_callback: SyncProgressCallback | None = None,
        *,
        max_files: int = DEFAULT_MATERIALIZED_REMOTE_FILE_LIMIT,
    ) -> list[RemoteSyncFile]:
        """Return a bounded materialized list of remote files.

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

        Raises:
            ValueError:
                Raised when this callable hits the corresponding error path.
        """
        if max_files <= 0:
            msg = "max_files must be a positive integer."
            raise ValueError(msg)
        session = self.open_session(config)
        try:
            iterator = iter(session.iter_remote_files(progress_callback))
            return list(islice(iterator, max_files))
        finally:
            session.close(progress_callback)

    def iter_remote_files(
        self,
        config: RemoteConnectionConfig,
        progress_callback: SyncProgressCallback | None = None,
    ) -> Iterable[RemoteSyncFile]:
        """Yield remote files through a short-lived reusable session.

        Args:
            self:
                Value supplied to this callable.
            config:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        session = self.open_session(config)
        try:
            yield from session.iter_remote_files(progress_callback)
        finally:
            session.close(progress_callback)

    def download_file(
        self,
        config: RemoteConnectionConfig,
        remote_path: str,
        progress_callback: SyncProgressCallback | None = None,
    ) -> bytes:
        """Download one remote file through a short-lived reusable session.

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
        """
        session = self.open_session(config)
        try:
            return session.download_file(remote_path, progress_callback)
        finally:
            session.close(progress_callback)

    def ensure_remote_directory(
        self,
        config: RemoteConnectionConfig,
        remote_path: str,
        progress_callback: SyncProgressCallback | None = None,
    ) -> int:
        """Create a remote directory path through a short-lived reusable session.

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
        """
        session = self.open_session(config)
        try:
            return session.ensure_remote_directory(remote_path, progress_callback)
        finally:
            session.close(progress_callback)

    def upload_file(
        self,
        config: RemoteConnectionConfig,
        remote_path: str,
        contents: bytes,
        progress_callback: SyncProgressCallback | None = None,
    ) -> None:
        """Upload one local file through a short-lived reusable session.

        Args:
            self:
                Value supplied to this callable.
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
        """
        session = self.open_session(config)
        try:
            session.upload_file(remote_path, contents, progress_callback)
        finally:
            session.close(progress_callback)
