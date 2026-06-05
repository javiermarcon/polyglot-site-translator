"""Unit tests for presentation adapters around the real site registry service."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any, cast, override

import polib
import pytest

from polyglot_site_translator.adapters.framework_registry import (
    FrameworkAdapterRegistry,
)
from polyglot_site_translator.adapters.source_audit_registry import (
    SourceAuditScannerRegistry,
)
from polyglot_site_translator.domain.framework_detection.errors import (
    FrameworkDetectionAmbiguityError,
)
from polyglot_site_translator.domain.framework_detection.models import (
    FrameworkDetectionResult,
)
from polyglot_site_translator.domain.po_processing.errors import (
    POProcessingCompilationError,
    POProcessingTranslationError,
)
from polyglot_site_translator.domain.po_processing.models import (
    POCompilationFailure,
    POFileData,
    POProcessingCacheSettings,
    POProcessingFailure,
    POProcessingProgress,
    POProcessingResult,
)
from polyglot_site_translator.domain.remote_connections.models import (
    RemoteConnectionConfig,
    RemoteConnectionConfigInput,
    RemoteConnectionTestResult,
    RemoteConnectionTypeDescriptor,
)
from polyglot_site_translator.domain.site_registry.errors import (
    SiteRegistryConflictError,
    SiteRegistryNotFoundError,
    SiteRegistryPersistenceError,
)
from polyglot_site_translator.domain.site_registry.models import (
    RegisteredSite,
    SiteProject,
    SiteRegistrationInput,
)
from polyglot_site_translator.domain.source_audit.catalog_destinations import (
    POCatalogDestination,
    POCatalogDestinationSettings,
    POCatalogDestinationSource,
)
from polyglot_site_translator.domain.source_audit.errors import SourceAuditError
from polyglot_site_translator.domain.source_audit.models import (
    SourceAuditProgress,
    SourceAuditResult,
    SourceAuditSummary,
    SourceCatalogCommandResult,
    SourceCatalogGenerationFailure,
    SourceCatalogGenerationResult,
)
from polyglot_site_translator.domain.sync.errors import SyncConfigurationError
from polyglot_site_translator.domain.sync.models import (
    RemoteSyncFile,
    SyncDirection,
    SyncError,
    SyncProgressEvent,
    SyncResult,
    SyncSummary,
)
from polyglot_site_translator.domain.sync.scope import (
    SyncFilterType,
    SyncRuleBehavior,
    build_sync_rule_key,
)
from polyglot_site_translator.infrastructure.po_files import PolibPOCatalogRepository
from polyglot_site_translator.infrastructure.remote_connections.registry import (
    RemoteConnectionRegistry,
)
from polyglot_site_translator.infrastructure.settings import TomlSettingsService
from polyglot_site_translator.presentation import site_registry_services
from polyglot_site_translator.presentation.errors import ControlledServiceError
from polyglot_site_translator.presentation.site_registry_services import (
    SiteRegistryPresentationCatalogService,
    SiteRegistryPresentationManagementService,
    SiteRegistryPresentationWorkflowService,
    SourceAuditWorkflowDependencies,
    _build_project_detail,
    _build_project_rule_overrides,
    _build_sync_status,
)
from polyglot_site_translator.presentation.view_models import (
    SettingsStateViewModel,
    SiteEditorViewModel,
    SyncRuleEditorItemViewModel,
    TranslationOptionsViewModel,
    TranslationWorkflowRequestViewModel,
    build_default_app_settings,
    build_settings_state,
)
from polyglot_site_translator.presentation.workflow_summary_builders import (
    build_source_catalog_generation_summary_view_model,
)
from polyglot_site_translator.services.framework_detection import (
    FrameworkDetectionService,
)
from polyglot_site_translator.services.framework_sync_scope import (
    FrameworkSyncScopeService,
)
from polyglot_site_translator.services.po_processing import POProcessingService
from polyglot_site_translator.services.remote_connections import RemoteConnectionService
from polyglot_site_translator.services.site_registry import SiteRegistryService
from polyglot_site_translator.services.source_audit import SourceAuditService


class _StubPOTranslationProvider:
    """Test helper for StubPOTranslationProvider.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    @staticmethod
    def translate_text(*, text: str, target_locale: str) -> str:
        """Handle translate text.

        Args:
            text:
                Value supplied to this callable.
            target_locale:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        translations = {("es_ES", "Save"): "Guardar", ("es_AR", "Save"): "Guardar"}
        return translations[(target_locale, text)]


class _PartiallyFailingPOTranslationProvider:
    """Test helper for PartiallyFailingPOTranslationProvider.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    @staticmethod
    def translate_text(*, text: str, target_locale: str) -> str:
        """Handle translate text.

        Args:
            text:
                Value supplied to this callable.
            target_locale:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            POProcessingTranslationError:
                Raised when this callable hits the corresponding error path.
        """
        if text == "Broken":
            msg = f"translation failed for {target_locale}:{text}"
            raise POProcessingTranslationError(msg)
        translations = {("es_ES", "Save"): "Guardar"}
        return translations[(target_locale, text)]


def _request(locales: str, **modes: bool) -> TranslationWorkflowRequestViewModel:
    """Handle request.

    Args:
        locales:
            Value supplied to this callable.
        **modes:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    resolved_modes = {
        "compile_mo": True,
        "use_external_translator": True,
        "use_translation_cache": True,
        "only_fuzzy": False,
        "dry_run": False,
        "stats_only": False,
        "report_inconsistencies": False,
        "scan_source_strings": False,
        "generate_source_entries": False,
    }
    resolved_modes.update(modes)
    return TranslationWorkflowRequestViewModel(
        locales=locales,
        options=TranslationOptionsViewModel(**resolved_modes),
    )


class InMemorySiteRegistryRepository:
    """Test helper for InMemorySiteRegistryRepository.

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
        self.sites: dict[str, RegisteredSite] = {}

    def create_site(self, site: RegisteredSite) -> RegisteredSite:
        """Handle create site.

        Args:
            self:
                Value supplied to this callable.
            site:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.sites[site.id] = site
        return site

    def list_sites(self) -> list[RegisteredSite]:
        """Handle list sites.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return list(self.sites.values())

    def get_site(self, site_id: str) -> RegisteredSite:
        """Handle get site.

        Args:
            self:
                Value supplied to this callable.
            site_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            SiteRegistryNotFoundError:
                Raised when this callable hits the corresponding error path.
        """
        if site_id not in self.sites:
            msg = f"Unknown site id: {site_id}"
            raise SiteRegistryNotFoundError(msg)
        return self.sites[site_id]

    def update_site(self, site: RegisteredSite) -> RegisteredSite:
        """Handle update site.

        Args:
            self:
                Value supplied to this callable.
            site:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            SiteRegistryNotFoundError:
                Raised when this callable hits the corresponding error path.
        """
        if site.id not in self.sites:
            msg = f"Unknown site id: {site.id}"
            raise SiteRegistryNotFoundError(msg)
        self.sites[site.id] = site
        return site

    def delete_site(self, site_id: str) -> None:
        """Handle delete site.

        Args:
            self:
                Value supplied to this callable.
            site_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            SiteRegistryNotFoundError:
                Raised when no persisted site matches the provided id.
        """
        if site_id not in self.sites:
            msg = f"Unknown site id: {site_id}"
            raise SiteRegistryNotFoundError(msg)
        del self.sites[site_id]


class PersistenceFailingRepository(InMemorySiteRegistryRepository):
    """Test helper for PersistenceFailingRepository.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    @override
    def list_sites(self) -> list[RegisteredSite]:
        """Handle list sites.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            SiteRegistryPersistenceError:
                Raised when this callable hits the corresponding error path.
        """
        msg = "SQLite site registry read failed."
        raise SiteRegistryPersistenceError(msg)

    @override
    def get_site(self, site_id: str) -> RegisteredSite:
        """Handle get site.

        Args:
            self:
                Value supplied to this callable.
            site_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            SiteRegistryPersistenceError:
                Raised when this callable hits the corresponding error path.
        """
        msg = "SQLite site registry read failed."
        raise SiteRegistryPersistenceError(msg)


class SuccessfulSFTPProvider:
    """Test helper for SuccessfulSFTPProvider.

    Attributes:
        descriptor:
            Documented attribute exposed by this type.
    """

    descriptor = RemoteConnectionTypeDescriptor(
        connection_type="sftp",
        display_name="SFTP",
        default_port=22,
    )

    @staticmethod
    def test_connection(
        config: RemoteConnectionConfigInput,
    ) -> RemoteConnectionTestResult:
        """Verify connection.

        Args:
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
            message="Connected successfully.",
            error_code=None,
        )

    @staticmethod
    def list_remote_files(
        config: RemoteConnectionConfig,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
        *,
        max_files: int = 1000,
    ) -> list[RemoteSyncFile]:
        """Handle list remote files.

        Args:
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
        msg = f"open_session not used in this test for {config.connection_type}"
        raise AssertionError(msg)

    @staticmethod
    def download_file(
        config: RemoteConnectionConfig,
        remote_path: str,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
    ) -> bytes:
        """Handle download file.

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
        msg = f"download not used in this test for {remote_path}"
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
        msg = f"ensure_remote_directory not used in this test for {remote_path}"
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
        msg = f"upload not used in this test for {remote_path}"
        raise AssertionError(msg)


class SyncStub:
    """Test helper for SyncStub.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    @staticmethod
    def sync_remote_to_local(
        site: RegisteredSite,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
    ) -> SyncResult:
        """Handle sync remote to local.

        Args:
            site:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return SyncResult(
            direction=SyncDirection.REMOTE_TO_LOCAL,
            success=True,
            project_id=site.id,
            connection_type=(
                site.remote_connection.connection_type
                if site.remote_connection
                else None
            ),
            local_path=site.local_path,
            summary=SyncSummary(
                files_discovered=0,
                files_downloaded=0,
                directories_created=0,
                bytes_downloaded=0,
            ),
            error=None,
        )

    @staticmethod
    def sync_local_to_remote(
        site: RegisteredSite,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
    ) -> SyncResult:
        """Handle sync local to remote.

        Args:
            site:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return SyncResult(
            direction=SyncDirection.LOCAL_TO_REMOTE,
            success=True,
            project_id=site.id,
            connection_type=(
                site.remote_connection.connection_type
                if site.remote_connection
                else None
            ),
            local_path=site.local_path,
            summary=SyncSummary(
                files_discovered=0,
                files_downloaded=0,
                directories_created=0,
                bytes_downloaded=0,
                files_uploaded=0,
                bytes_uploaded=0,
            ),
            error=None,
        )


class _FailingSourceAuditService:
    """Source-audit service double that raises a controlled failure.

    Attributes:
        None:
            This test double is stateless.
    """

    @staticmethod
    def audit_site(
        site: RegisteredSite,
        progress_callback: Callable[[SourceAuditProgress], None] | None = None,
    ) -> SourceAuditResult:
        """Raise a source-audit failure for any site.

        Args:
            site:
                Registered site accepted to satisfy the workflow protocol.
            progress_callback:
                Optional observer accepted by the workflow protocol.

        Returns:
            SourceAuditResult:
                This method never returns a result.

        Raises:
            SourceAuditError:
                Always raised to exercise presentation wrapping.
        """
        msg = f"source audit failed for {site.id}"
        raise SourceAuditError(msg)


class _RecordingSourceAuditService:
    """Record read-only source scans and return deterministic audit state.

    Attributes:
        result:
            Typed source-audit result returned to presentation.
        sites:
            Registered sites received from the presentation workflow.
    """

    def __init__(self, result: SourceAuditResult) -> None:
        """Initialize deterministic output and captured site state.

        Args:
            self:
                Mutable recording service.
            result:
                Typed result returned for each source scan.

        Returns:
            None:
                Recording state is initialized.
        """
        self.result = result
        self.sites: list[RegisteredSite] = []

    def audit_site(
        self,
        site: RegisteredSite,
        progress_callback: Callable[[SourceAuditProgress], None] | None = None,
    ) -> SourceAuditResult:
        """Capture one site and return deterministic read-only scan output.

        Args:
            self:
                Mutable recording service.
            site:
                Registered site selected for source scanning.
            progress_callback:
                Optional observer receiving deterministic scan progress.

        Returns:
            SourceAuditResult:
                Deterministic typed source-audit result.
        """
        self.sites.append(site)
        if progress_callback is not None:
            progress_callback(
                SourceAuditProgress(
                    scanned_files=1,
                    total_files=1,
                    current_file="source.php",
                    message="Scanned source.php.",
                )
            )
        return self.result


class _RecordingSourceCatalogGenerationService:
    """Record catalog generation sites and return one deterministic result.

    Attributes:
        result:
            Typed source-catalog generation result returned to presentation.
        sites:
            Registered sites received from the presentation workflow.
        cache_settings:
            Effective cache settings received from the presentation workflow.
    """

    def __init__(self, result: SourceCatalogGenerationResult) -> None:
        """Initialize deterministic output and captured site state.

        Args:
            self:
                Mutable recording service.
            result:
                Typed result returned for each generation request.

        Returns:
            None:
                Recording state is initialized.
        """
        self.result = result
        self.sites: list[RegisteredSite] = []
        self.cache_settings: list[POProcessingCacheSettings] = []

    def generate_missing_entries(
        self,
        site: RegisteredSite,
        cache_settings: POProcessingCacheSettings | None = None,
        destination_settings: POCatalogDestinationSettings | None = None,
        progress_callback: Callable[[SourceAuditProgress], None] | None = None,
    ) -> SourceCatalogGenerationResult:
        """Capture one site and return deterministic generation output.

        Args:
            self:
                Mutable recording service.
            site:
                Registered site selected for source-catalog generation.
            cache_settings:
                Effective cache settings accepted by the workflow protocol.
            destination_settings:
                Effective catalog defaults accepted by the workflow protocol.
            progress_callback:
                Optional observer accepted by the workflow protocol.

        Returns:
            SourceCatalogGenerationResult:
                Deterministic typed generation result.

        Raises:
            AssertionError:
                Raised when presentation omits effective cache settings.
        """
        if cache_settings is None:
            msg = "Expected source-catalog cache settings."
            raise AssertionError(msg)
        self.sites.append(site)
        self.cache_settings.append(cache_settings)
        return self.result


class _FailingSourceCatalogGenerationService:
    """Raise a controlled source-catalog generation error.

    Attributes:
        None:
            This test double is stateless.
    """

    @staticmethod
    def generate_missing_entries(
        site: RegisteredSite,
        cache_settings: POProcessingCacheSettings | None = None,
        destination_settings: POCatalogDestinationSettings | None = None,
        progress_callback: Callable[[SourceAuditProgress], None] | None = None,
    ) -> SourceCatalogGenerationResult:
        """Raise a source-audit domain error for one generation request.

        Args:
            site:
                Registered site accepted to satisfy the workflow protocol.
            cache_settings:
                Effective cache settings accepted by the workflow protocol.
            destination_settings:
                Effective catalog defaults accepted by the workflow protocol.
            progress_callback:
                Optional observer accepted by the workflow protocol.

        Returns:
            SourceCatalogGenerationResult:
                This method never returns a result.

        Raises:
            SourceAuditError:
                Always raised to exercise presentation wrapping.
        """
        cache_label = "configured" if cache_settings is not None else "missing"
        destination_label = (
            "configured" if destination_settings is not None else "missing"
        )
        msg = f"catalog generation failed for {site.id} with {cache_label} cache"
        if destination_label == "missing":
            msg = f"{msg} and missing catalog defaults"
        raise SourceAuditError(msg)


class FailingFrameworkSyncScopeService:
    """Test helper for FailingFrameworkSyncScopeService.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    @staticmethod
    def resolve_for_framework(
        *,
        framework_type: str,
        project_path: Path | str,
        project_rule_overrides: tuple[object, ...] = (),
    ) -> Any:
        """Handle resolve for framework.

        Args:
            framework_type:
                Value supplied to this callable.
            project_path:
                Value supplied to this callable.
            project_rule_overrides:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            SyncConfigurationError:
                Raised when this callable hits the corresponding error path.
        """
        msg = "broken sync scope"
        raise SyncConfigurationError(msg)


def test_catalog_service_maps_project_summaries_and_detail() -> None:
    """Verify catalog service maps project summaries and detail.

    Returns:
        value:
            Structured value returned by this callable.
    """
    repository = InMemorySiteRegistryRepository()
    service = _build_domain_service(repository)
    created = service.create_site(_build_registration(framework_type="custom_cms"))
    catalog = SiteRegistryPresentationCatalogService(service)

    projects = catalog.list_projects()
    detail = catalog.get_project_detail(created.id)

    assert projects[0].status == "Active"
    assert projects[0].framework == "Custom_Cms"
    assert "Remote user: deploy" in detail.metadata_summary
    assert "No framework detected" in detail.metadata_summary


def test_management_service_preserves_filtered_sync_preference_in_payloads(
    tmp_path: Path,
) -> None:
    """Verify management service preserves filtered sync preference in payloads.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    repository = InMemorySiteRegistryRepository()
    management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(repository),
        settings_service=settings_service,
    )

    created_project = management.create_project(
        replace(_build_editor(), use_adapter_sync_filters=True)
    )

    persisted_site = repository.get_site(created_project.project.id)

    assert persisted_site.remote_connection is not None
    assert persisted_site.remote_connection.flags.use_adapter_sync_filters is True


def test_catalog_service_wraps_controlled_errors() -> None:
    """Verify catalog service wraps controlled errors.

    Returns:
        value:
            Structured value returned by this callable.
    """
    catalog = SiteRegistryPresentationCatalogService(
        SiteRegistryService(repository=PersistenceFailingRepository())
    )

    with pytest.raises(
        ControlledServiceError, match=r"SQLite site registry read failed\."
    ):
        catalog.list_projects()

    with pytest.raises(
        ControlledServiceError, match=r"SQLite site registry read failed\."
    ):
        catalog.get_project_detail("missing-site")


def test_management_service_builds_create_and_edit_editor_states(
    tmp_path: Path,
) -> None:
    """Verify management service builds create and edit editor states.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    repository = InMemorySiteRegistryRepository()
    domain_service = _build_domain_service(repository)
    created = domain_service.create_site(_build_registration())
    management = SiteRegistryPresentationManagementService(
        service=domain_service,
        settings_service=settings_service,
        framework_sync_scope_service=_build_framework_sync_scope_service(),
    )

    create_state = management.build_create_project_editor()
    edit_state = management.build_edit_project_editor(created.id)

    assert create_state.mode == "create"
    assert create_state.editor.local_path.endswith("/site")
    assert [option.value for option in create_state.framework_options] == [
        "unknown",
        "django",
        "flask",
        "wordpress",
    ]
    assert [option.value for option in create_state.connection_type_options] == [
        "none",
        "sftp",
    ]
    assert create_state.sync_scope_status == "framework_unresolved"
    assert edit_state.mode == "edit"
    assert edit_state.editor.site_id == created.id


def test_management_service_builds_create_state_from_translation_defaults(
    tmp_path: Path,
) -> None:
    """Verify management service builds create state from translation defaults.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.save_settings(
        replace(
            build_default_app_settings(database_directory=str(tmp_path)),
            default_project_locale="es_AR,es_ES",
            default_scan_source_strings=True,
            default_generate_source_entries=True,
        )
    )
    management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        settings_service=settings_service,
    )

    create_state = management.build_create_project_editor()

    assert create_state.editor.default_locale == "es_AR,es_ES"
    assert create_state.editor.scan_source_strings is True
    assert create_state.editor.generate_source_entries is True


def test_management_service_builds_create_state_from_translation_compile_defaults(
    tmp_path: Path,
) -> None:
    """Verify management service builds create state from translation compile defaults.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.save_settings(
        replace(
            build_default_app_settings(database_directory=str(tmp_path)),
            default_compile_mo=False,
        )
    )
    management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        settings_service=settings_service,
    )

    create_state = management.build_create_project_editor()

    assert create_state.editor.compile_mo is False


def test_manageme_service_builds_create_state_translat_2fbd(
    tmp_path: Path,
) -> None:
    """Verify management service builds create state from translation external.

    translator….

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.save_settings(
        replace(
            build_default_app_settings(database_directory=str(tmp_path)),
            default_use_external_translator=False,
        )
    )
    management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        settings_service=settings_service,
    )

    create_state = management.build_create_project_editor()

    assert create_state.editor.use_external_translator is False


def test_management_service_builds_edit_state_for_projects_without_remote_connection(
    tmp_path: Path,
) -> None:
    """Verify management service builds edit state for projects without remote.

    connection.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    repository = InMemorySiteRegistryRepository()
    domain_service = _build_domain_service(repository)
    created = domain_service.create_site(
        SiteRegistrationInput(
            name="Local Only",
            framework_type="django",
            local_path="/workspace/local-only",
            default_locale="en_US",
            remote_connection=None,
            is_active=True,
        )
    )
    management = SiteRegistryPresentationManagementService(
        service=domain_service,
        settings_service=settings_service,
        framework_sync_scope_service=_build_framework_sync_scope_service(),
    )

    edit_state = management.build_edit_project_editor(created.id)

    assert edit_state.editor.connection_type == "none"
    assert edit_state.editor.remote_host == ""
    assert "locale" in [
        item.relative_path for item in edit_state.editor.sync_rule_items
    ]


def test_management_service_deletes_project_and_wraps_missing_ids(
    tmp_path: Path,
) -> None:
    """Verify management service deletes projects through the registry service.

    Args:
        tmp_path:
            Temporary settings directory supplied by pytest.

    Returns:
        None:
            Assertions cover the successful delete path and controlled errors.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    repository = InMemorySiteRegistryRepository()
    domain_service = _build_domain_service(repository)
    created = domain_service.create_site(
        SiteRegistrationInput(
            name="Delete Me",
            framework_type="wordpress",
            local_path="/workspace/delete-me",
            default_locale="en_US",
            remote_connection=None,
            is_active=True,
        )
    )
    management = SiteRegistryPresentationManagementService(
        service=domain_service,
        settings_service=settings_service,
    )

    management.delete_project(created.id)

    assert repository.list_sites() == []
    with pytest.raises(ControlledServiceError, match=r"Unknown site id: missing"):
        management.delete_project("missing")


def test_management_service_wraps_build_edit_errors(tmp_path: Path) -> None:
    """Verify management service wraps build edit errors.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        settings_service=settings_service,
    )

    with pytest.raises(ControlledServiceError, match=r"Unknown site id: missing-site"):
        management.build_edit_project_editor("missing-site")


def test_management_service_wraps_build_create_configuration_errors(
    tmp_path: Path,
) -> None:
    """Verify management service wraps build create configuration errors.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """

    class InvalidSettingsService(TomlSettingsService):
        """Test helper for InvalidSettingsService.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @override
        def load_settings(self) -> SettingsStateViewModel:
            """Handle load settings.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            return build_settings_state(
                app_settings=replace(
                    build_default_app_settings(database_directory=str(tmp_path)),
                    database_filename="",
                ),
                status="loaded",
                status_message="Settings loaded.",
            )

    management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        settings_service=InvalidSettingsService(tmp_path / "settings.toml"),
    )

    with pytest.raises(
        ControlledServiceError, match=r"Database filename must not be empty\."
    ):
        management.build_create_project_editor()


def test_management_service_wraps_settings_load_errors_for_create_editor(
    tmp_path: Path,
) -> None:
    """Verify management service wraps settings load errors for create editor.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        SiteRegistryPersistenceError:
            Raised when this callable hits the corresponding error path.
    """

    class FailingSettingsService(TomlSettingsService):
        """Test helper for FailingSettingsService.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @override
        def load_settings(self) -> SettingsStateViewModel:
            """Handle load settings.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                SiteRegistryPersistenceError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "SQLite settings read failed."
            raise SiteRegistryPersistenceError(msg)

    management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        settings_service=FailingSettingsService(tmp_path / "settings.toml"),
    )

    with pytest.raises(ControlledServiceError, match=r"SQLite settings read failed\."):
        management.build_create_project_editor()


def test_management_service_wraps_invalid_editor_payloads_and_missing_sites(
    tmp_path: Path,
) -> None:
    """Verify management service wraps invalid editor payloads and missing sites.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    repository = InMemorySiteRegistryRepository()
    management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(repository),
        settings_service=settings_service,
    )

    invalid_editor = replace(_build_editor(), remote_port="not-a-number")

    with pytest.raises(ControlledServiceError, match=r"invalid literal for int"):
        management.create_project(invalid_editor)

    with pytest.raises(ControlledServiceError, match=r"Unknown site id: missing-site"):
        management.update_project("missing-site", _build_editor())


def test_management_service_wraps_domain_conflicts(tmp_path: Path) -> None:
    """Verify management service wraps domain conflicts.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        SiteRegistryConflictError:
            Raised when this callable hits the corresponding error path.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    repository = InMemorySiteRegistryRepository()
    _build_domain_service(repository).create_site(_build_registration())

    class ConflictRepository(InMemorySiteRegistryRepository):
        """Test helper for ConflictRepository.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @override
        def create_site(self, site: RegisteredSite) -> RegisteredSite:
            """Handle create site.

            Args:
                self:
                    Value supplied to this callable.
                site:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                SiteRegistryConflictError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "A site with the name 'Marketing Site' already exists."
            raise SiteRegistryConflictError(msg)

    conflict_management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(ConflictRepository()),
        settings_service=settings_service,
    )

    with pytest.raises(
        ControlledServiceError,
        match=r"A site with the name 'Marketing Site' already exists\.",
    ):
        conflict_management.create_project(_build_editor())


def test_management_service_updates_projects_successfully(tmp_path: Path) -> None:
    """Verify management service updates projects successfully.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    repository = InMemorySiteRegistryRepository()
    domain_service = _build_domain_service(repository)
    created = domain_service.create_site(_build_registration())
    management = SiteRegistryPresentationManagementService(
        service=domain_service,
        settings_service=settings_service,
        framework_sync_scope_service=_build_framework_sync_scope_service(),
    )

    detail = management.update_project(
        created.id,
        replace(_build_editor(), local_path="/workspace/marketing-site-v2"),
    )

    assert detail.project.local_path == "/workspace/marketing-site-v2"


def test_management_service_tests_remote_connections_successfully(
    tmp_path: Path,
) -> None:
    """Verify management service tests remote connections successfully.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        settings_service=settings_service,
    )

    result = management.test_remote_connection(_build_editor())

    assert result.success is True
    assert result.message == "Connected successfully."


def test_management_service_wraps_remote_connection_test_payload_errors(
    tmp_path: Path,
) -> None:
    """Verify management service wraps remote connection test payload errors.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        settings_service=settings_service,
    )

    with pytest.raises(ControlledServiceError, match=r"invalid literal for int"):
        management.test_remote_connection(
            replace(_build_editor(), remote_port="invalid-port")
        )


def test_management_service_preserves_remote_host_verification_choice(
    tmp_path: Path,
) -> None:
    """Verify management service preserves remote host verification choice.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    domain_service = _build_domain_service(InMemorySiteRegistryRepository())
    management = SiteRegistryPresentationManagementService(
        service=domain_service,
        settings_service=settings_service,
        framework_sync_scope_service=_build_framework_sync_scope_service(),
    )

    created_project = management.create_project(
        replace(_build_editor(), remote_verify_host=False)
    )

    persisted_site = domain_service.get_site(created_project.project.id)
    assert persisted_site.remote_connection is not None
    assert persisted_site.remote_connection.flags.verify_host is False


def test_management_service_previews_resolved_scope_and_project_rules(
    tmp_path: Path,
) -> None:
    """Verify management service previews resolved scope and project rules.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        settings_service=settings_service,
        framework_sync_scope_service=_build_framework_sync_scope_service(),
    )

    preview = management.preview_project_editor(
        replace(
            _build_editor(),
            framework_type="django",
            use_adapter_sync_filters=True,
            sync_rule_items=(
                SyncRuleEditorItemViewModel(
                    rule_key="",
                    target_rule_key=None,
                    relative_path="locale_custom",
                    filter_type="directory",
                    behavior="include",
                    description="Project locale override",
                    source="project",
                    is_enabled=True,
                    is_removable=True,
                ),
            ),
        ),
        mode="create",
    )

    assert preview.sync_scope_status == "filtered"
    assert "locale" in [item.relative_path for item in preview.editor.sync_rule_items]
    assert ".venv" in [item.relative_path for item in preview.editor.sync_rule_items]
    assert "locale_custom" in [
        item.relative_path for item in preview.editor.sync_rule_items
    ]


def test_management_service_keeps_editor_usable_when_sync_scope_resolution_fails(
    tmp_path: Path,
) -> None:
    """Verify management service keeps editor usable when sync scope resolution fails.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        settings_service=settings_service,
        framework_sync_scope_service=FailingFrameworkSyncScopeService(),  # type: ignore[arg-type]
    )

    preview = management.preview_project_editor(
        replace(
            _build_editor(), framework_type="django", use_adapter_sync_filters=True
        ),
        mode="create",
    )

    assert preview.status == "editing"
    assert preview.sync_scope_status == "adapter_unavailable"
    assert preview.sync_scope_message == (
        "Framework sync scope resolution failed. Cause: broken sync scope"
    )


def test_management_service_persists_project_sync_rule_overrides(
    tmp_path: Path,
) -> None:
    """Verify management service persists project sync rule overrides.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    repository = InMemorySiteRegistryRepository()
    domain_service = _build_domain_service(repository)
    management = SiteRegistryPresentationManagementService(
        service=domain_service,
        settings_service=settings_service,
        framework_sync_scope_service=_build_framework_sync_scope_service(),
    )
    preview = management.preview_project_editor(
        replace(
            _build_editor(),
            framework_type="django",
            use_adapter_sync_filters=True,
        ),
        mode="create",
    )
    disabled_cache_rule_items = (
        *(
            item
            if item.relative_path != "__pycache__"
            else SyncRuleEditorItemViewModel(
                rule_key=item.rule_key,
                target_rule_key=item.target_rule_key,
                relative_path=item.relative_path,
                filter_type=item.filter_type,
                behavior=item.behavior,
                description=item.description,
                source=item.source,
                is_enabled=False,
                is_removable=item.is_removable,
            )
            for item in preview.editor.sync_rule_items
        ),
        SyncRuleEditorItemViewModel(
            rule_key="",
            target_rule_key=None,
            relative_path="locale_custom",
            filter_type="directory",
            behavior="include",
            description="Project locale override",
            source="project",
            is_enabled=True,
            is_removable=True,
        ),
    )

    created_project = management.create_project(
        replace(
            _build_editor(),
            framework_type="django",
            use_adapter_sync_filters=True,
            sync_rule_items=disabled_cache_rule_items,
        )
    )
    persisted_site = domain_service.get_site(created_project.project.id)

    assert persisted_site.remote_connection is not None
    assert persisted_site.remote_connection.flags.sync_rule_overrides != ()
    assert any(
        override.rule_key
        == build_sync_rule_key(
            relative_path="locale_custom",
            filter_type=SyncFilterType.DIRECTORY,
            behavior=SyncRuleBehavior.INCLUDE,
        )
        for override in persisted_site.remote_connection.flags.sync_rule_overrides
    )
    assert any(
        override.target_rule_key
        == build_sync_rule_key(
            relative_path="__pycache__",
            filter_type=SyncFilterType.DIRECTORY,
            behavior=SyncRuleBehavior.EXCLUDE,
        )
        and override.is_enabled is False
        for override in persisted_site.remote_connection.flags.sync_rule_overrides
    )

    reloaded_editor = management.build_edit_project_editor(created_project.project.id)
    matching_custom_rules = [
        item
        for item in reloaded_editor.editor.sync_rule_items
        if item.relative_path == "locale_custom"
    ]
    matching_cache_rules = [
        item
        for item in reloaded_editor.editor.sync_rule_items
        if item.relative_path == "__pycache__"
    ]
    assert matching_custom_rules and matching_custom_rules[0].source == "project"
    assert matching_cache_rules and matching_cache_rules[0].is_enabled is False


def test_management_service_wraps_invalid_sync_rule_preview_payloads(
    tmp_path: Path,
) -> None:
    """Verify management service wraps invalid sync rule preview payloads.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        settings_service=settings_service,
        framework_sync_scope_service=_build_framework_sync_scope_service(),
    )

    with pytest.raises(
        ControlledServiceError, match=r"Sync rule paths must not be blank\."
    ):
        management.preview_project_editor(
            replace(
                _build_editor(),
                sync_rule_items=(
                    SyncRuleEditorItemViewModel(
                        rule_key="",
                        target_rule_key=None,
                        relative_path="",
                        filter_type="directory",
                        behavior="include",
                        description="invalid",
                        source="project",
                        is_enabled=True,
                        is_removable=True,
                    ),
                ),
            ),
            mode="create",
        )


def test_management_service_wraps_duplicate_sync_rule_payloads(
    tmp_path: Path,
) -> None:
    """Verify management service wraps duplicate sync rule payloads.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        settings_service=settings_service,
        framework_sync_scope_service=_build_framework_sync_scope_service(),
    )
    duplicate_rule = SyncRuleEditorItemViewModel(
        rule_key="",
        target_rule_key=None,
        relative_path="locale_custom",
        filter_type="directory",
        behavior="include",
        description="duplicate",
        source="project",
        is_enabled=True,
        is_removable=True,
    )

    with pytest.raises(
        ControlledServiceError,
        match=r"Duplicate sync rule detected for 'locale_custom'\.",
    ):
        management.preview_project_editor(
            replace(
                _build_editor(),
                sync_rule_items=(duplicate_rule, duplicate_rule),
            ),
            mode="create",
        )


def test_management_service_preview_without_scope_service_keeps_existing_rule_catalog(
    tmp_path: Path,
) -> None:
    """Verify management service preview without scope service keeps existing rule.

    catalog.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    management = SiteRegistryPresentationManagementService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        settings_service=settings_service,
    )
    adapter_rule = SyncRuleEditorItemViewModel(
        rule_key="exclude:directory:__pycache__",
        target_rule_key=None,
        relative_path="__pycache__",
        filter_type="directory",
        behavior="exclude",
        description="Adapter cache rule",
        source="adapter",
        is_enabled=True,
        is_removable=False,
    )

    preview = management.preview_project_editor(
        replace(_build_editor(), sync_rule_items=(adapter_rule,)),
        mode="create",
    )

    assert preview.sync_scope_status == "adapter_unavailable"
    assert preview.editor.sync_rule_items[0].rule_key == "exclude:directory:__pycache__"
    assert (
        preview.editor.sync_rule_items[0].target_rule_key
        == "exclude:directory:__pycache__"
    )


def test_framework_aware_workflow_service_builds_audit_preview_from_detection() -> None:
    """Verify framework aware workflow service builds audit preview from detection.

    Returns:
        value:
            Structured value returned by this callable.
    """
    repository = InMemorySiteRegistryRepository()
    service = _build_domain_service(repository)
    created = service.create_site(_build_registration())
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
    )

    audit = workflow.start_audit(created.id)

    assert audit.status == "completed"
    assert audit.findings_count == 0
    assert "No supported framework was detected" in audit.findings_summary


def test_workflow_service_builds_po_processing_preview(tmp_path: Path) -> None:
    """Verify workflow service builds po processing preview.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(_build_registration(local_path=str(tmp_path)))
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository()
        ),
    )

    preview = workflow.start_po_processing(site.id)

    assert preview.status == "completed"
    assert preview.processed_families == 0
    assert preview.progress_current == 0
    assert preview.progress_total == 0
    assert "Files found: 0" in preview.summary
    assert "Families found: 0" in preview.summary
    assert "Families processed: 0" in preview.summary
    assert "Total entries: 0" in preview.summary
    assert "Missing entries: 0" in preview.summary
    assert "Fuzzy entries: 0" in preview.summary
    assert "Completed from initial sync: 0" in preview.summary
    assert "Reused from other variant: 0" in preview.summary
    assert "Compiled MO files: 0" in preview.summary
    assert "Translated from cache: 0" in preview.summary
    assert "Skipped by sync-only: 0" in preview.summary
    assert "Translation cache: enabled" in preview.summary


def test_workflow_service_applies_run_source_scan_override_before_po_processing(
    tmp_path: Path,
) -> None:
    """Run source generation when the execution override enables the preflight.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate preflight metrics and duplicate-effect guards.
    """
    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(_build_registration(local_path=str(tmp_path)))
    generation_service = _RecordingSourceCatalogGenerationService(
        _source_catalog_generation_result()
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository()
        ),
        source_audit_workflows=SourceAuditWorkflowDependencies(
            catalog_generation_service=generation_service,
        ),
    )

    preview = workflow.start_po_processing(
        site.id,
        _request(
            "en_US",
            scan_source_strings=True,
            generate_source_entries=True,
        ),
    )

    generation_site = generation_service.sites[0]
    assert generation_site.compile_mo is False
    assert generation_site.use_external_translator is False
    assert generation_site.use_translation_cache is False
    assert "Source scan findings: 0" in preview.summary
    assert "Source PO entries generated: 1" in preview.summary


def test_workflow_service_reports_unavailable_enabled_source_scan(
    tmp_path: Path,
) -> None:
    """Report unavailable source generation only when translation requests it.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate the controlled preflight wiring failure.
    """
    site_service = _build_domain_service(InMemorySiteRegistryRepository())
    site = site_service.create_site(
        _build_registration(
            local_path=str(tmp_path),
            scan_source_strings=True,
            generate_source_entries=True,
        )
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository()
        ),
    )

    with pytest.raises(
        ControlledServiceError,
        match=r"Source catalog generation is unavailable\.",
    ):
        workflow.start_po_processing(site.id)


def test_workflow_service_rejects_source_generation_without_scan(
    tmp_path: Path,
) -> None:
    """Reject inconsistent source-generation configuration before PO processing.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate the controlled configuration error.
    """
    site_service = _build_domain_service(InMemorySiteRegistryRepository())
    site = site_service.create_site(
        _build_registration(
            local_path=str(tmp_path),
            generate_source_entries=True,
        )
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository()
        ),
    )

    with pytest.raises(
        ControlledServiceError,
        match=r"Source PO entry generation requires source scanning\.",
    ):
        workflow.start_po_processing(site.id)


def test_workflow_service_runs_read_only_source_scan_without_generation(
    tmp_path: Path,
) -> None:
    """Run read-only source scanning when catalog mutation is disabled.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate scan-only execution and summary rendering.
    """
    site_service = _build_domain_service(InMemorySiteRegistryRepository())
    site = site_service.create_site(
        _build_registration(local_path=str(tmp_path), scan_source_strings=True)
    )
    audit_service = _RecordingSourceAuditService(
        _source_catalog_generation_result().audit
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository()
        ),
        source_audit_workflows=SourceAuditWorkflowDependencies(
            audit_service=audit_service,
        ),
    )

    progress_events: list[POProcessingProgress] = []

    preview = workflow.start_po_processing(
        site.id,
        progress_callback=progress_events.append,
    )

    assert audit_service.sites == [site]
    assert progress_events[0].current_file == "source.php"
    assert progress_events[0].progress_label == "Source files scanned"
    assert "Source scan findings: 0" in preview.summary
    assert "Generate source entries: disabled" in preview.summary


def test_workflow_service_reports_unavailable_read_only_source_scan(
    tmp_path: Path,
) -> None:
    """Report unavailable source auditing when scan-only mode is enabled.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate the controlled scan-only wiring failure.
    """
    site_service = _build_domain_service(InMemorySiteRegistryRepository())
    site = site_service.create_site(
        _build_registration(local_path=str(tmp_path), scan_source_strings=True)
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository()
        ),
    )

    with pytest.raises(ControlledServiceError, match=r"Source audit is unavailable\."):
        workflow.start_po_processing(site.id)


def test_workflow_service_wraps_read_only_source_scan_failure(tmp_path: Path) -> None:
    """Wrap scan-only source-audit failures raised during translation preflight.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate the controlled source-audit error boundary.
    """
    site_service = _build_domain_service(InMemorySiteRegistryRepository())
    site = site_service.create_site(
        _build_registration(local_path=str(tmp_path), scan_source_strings=True)
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository()
        ),
        source_audit_workflows=SourceAuditWorkflowDependencies(
            audit_service=_FailingSourceAuditService(),
        ),
    )

    with pytest.raises(ControlledServiceError, match=r"source audit failed"):
        workflow.start_po_processing(site.id)


def test_workflow_service_wraps_enabled_source_scan_failure(tmp_path: Path) -> None:
    """Wrap source-generation failures raised during translation preflight.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate the controlled source-audit error boundary.
    """
    site_service = _build_domain_service(InMemorySiteRegistryRepository())
    site = site_service.create_site(
        _build_registration(
            local_path=str(tmp_path),
            scan_source_strings=True,
            generate_source_entries=True,
        )
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository()
        ),
        source_audit_workflows=SourceAuditWorkflowDependencies(
            catalog_generation_service=_FailingSourceCatalogGenerationService(),
        ),
    )

    with pytest.raises(ControlledServiceError, match=r"catalog generation failed"):
        workflow.start_po_processing(site.id)


def test_workflow_service_uses_settings_cache_path_for_po_processing(
    tmp_path: Path,
) -> None:
    """Verify workflow service passes configured cache path to PO processing.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """

    class _CapturingPOService:
        """Test helper for CapturingPOService.

        Attributes:
            cache_settings:
                Documented attribute exposed by this type.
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
            self.cache_settings: POProcessingCacheSettings | None = None

        def process_site(
            self,
            site: RegisteredSite,
            cache_settings: POProcessingCacheSettings | None = None,
            progress_callback: Callable[[POProcessingProgress], None] | None = None,
        ) -> POProcessingResult:
            """Capture cache settings and return an empty processing result.

            Args:
                self:
                    Value supplied to this callable.
                site:
                    Value supplied to this callable.
                cache_settings:
                    Value supplied to this callable.
                progress_callback:
                    Value supplied to this callable.

            Returns:
                value:
                    Empty processing result.
            """
            self.cache_settings = cache_settings
            return POProcessingResult(
                files_discovered=0,
                families_processed=0,
                entries_pending=0,
                entries_synchronized=0,
                entries_translated=0,
                entries_failed=0,
                files_written=0,
                mo_files_compiled=0,
                failures=(),
            )

    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(_build_registration(local_path=str(tmp_path)))
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    cache_path = tmp_path / "configured-cache"
    settings_service.save_settings(
        replace(
            build_default_app_settings(database_directory=str(tmp_path)),
            translation_cache_path=str(cache_path),
        )
    )
    po_service = _CapturingPOService()
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=cast(Any, po_service),
        settings_service=settings_service,
    )

    workflow.start_po_processing(site.id)

    assert po_service.cache_settings == POProcessingCacheSettings(
        enabled=True,
        cache_path=str(cache_path),
    )


def test_workflow_service_processes_po_variants_from_site_workspace(
    tmp_path: Path,
) -> None:
    """Verify workflow service processes po variants from site workspace.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    locale_dir = tmp_path / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po_file(locale_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po_file(locale_dir / "messages-es_AR.po", [("Hello", "")])

    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(
        SiteRegistrationInput(
            name="Marketing Site",
            framework_type="wordpress",
            local_path=str(tmp_path),
            default_locale="es_ES",
            remote_connection=RemoteConnectionConfigInput(
                connection_type="sftp",
                host="example.com",
                port=22,
                username="deploy",
                password="super-secret",
                remote_path="/srv/app",
            ),
            is_active=True,
        )
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository()
        ),
    )

    preview = workflow.start_po_processing(site.id)

    assert preview.status == "completed"
    assert preview.processed_families == 1
    assert preview.progress_current == 1
    assert preview.progress_total == 1
    assert "Families found: 1" in preview.summary
    assert "Completed from initial sync: 1" in preview.summary
    assert "Synchronized entries: 1" in preview.summary
    assert "Translated entries: 0" in preview.summary
    assert "Compiled MO files: 2" in preview.summary


def test_workflow_service_processes_po_variants_from_selected_locales(
    tmp_path: Path,
) -> None:
    """Verify workflow service processes po variants from selected locales.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    locale_dir = tmp_path / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po_file(locale_dir / "messages-pt_BR.po", [("Hello", "Ola")])
    _write_po_file(locale_dir / "messages-pt_PT.po", [("Hello", "")])

    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(
        SiteRegistrationInput(
            name="Marketing Site",
            framework_type="wordpress",
            local_path=str(tmp_path),
            default_locale="es_ES",
            remote_connection=RemoteConnectionConfigInput(
                connection_type="sftp",
                host="example.com",
                port=22,
                username="deploy",
                password="super-secret",
                remote_path="/srv/app",
            ),
            is_active=True,
        )
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository()
        ),
    )

    preview = workflow.start_po_processing(site.id, _request("pt_BR"))

    assert preview.status == "completed"
    assert preview.processed_families == 1
    assert preview.progress_current == 1
    assert preview.progress_total == 1
    assert "Families found: 1" in preview.summary
    assert "Completed from initial sync: 1" in preview.summary
    assert "Synchronized entries: 1" in preview.summary
    assert "Translated entries: 0" in preview.summary
    assert "Compiled MO files: 2" in preview.summary


def test_workflow_service_reports_translated_entries_when_provider_is_used(
    tmp_path: Path,
) -> None:
    """Verify workflow service reports translated entries when provider is used.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    locale_dir = tmp_path / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po_file(locale_dir / "messages-es_ES.po", [("Save", "")])
    _write_po_file(locale_dir / "messages-es_AR.po", [("Save", "")])

    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(
        SiteRegistrationInput(
            name="Marketing Site",
            framework_type="wordpress",
            local_path=str(tmp_path),
            default_locale="es_ES,es_AR",
            remote_connection=RemoteConnectionConfigInput(
                connection_type="sftp",
                host="example.com",
                port=22,
                username="deploy",
                password="super-secret",
                remote_path="/srv/app",
            ),
            is_active=True,
        )
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository(),
            translation_provider=_StubPOTranslationProvider(),
        ),
    )

    preview = workflow.start_po_processing(site.id)

    assert preview.status == "completed"
    assert "Completed from initial sync: 0" in preview.summary
    assert "Reused from other variant: 0" in preview.summary
    assert "Synchronized entries: 1" in preview.summary
    assert "Translated entries: 1" in preview.summary
    assert "Compiled MO files: 2" in preview.summary


def test_workflow_service_reports_partial_po_translation_failures(
    tmp_path: Path,
) -> None:
    """Verify workflow service reports partial po translation failures.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    locale_dir = tmp_path / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po_file(locale_dir / "messages-es_ES.po", [("Broken", ""), ("Save", "")])

    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(
        SiteRegistrationInput(
            name="Marketing Site",
            framework_type="wordpress",
            local_path=str(tmp_path),
            default_locale="es_ES",
            remote_connection=RemoteConnectionConfigInput(
                connection_type="sftp",
                host="example.com",
                port=22,
                username="deploy",
                password="super-secret",
                remote_path="/srv/app",
            ),
            is_active=True,
        )
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository(),
            translation_provider=_PartiallyFailingPOTranslationProvider(),
        ),
    )

    preview = workflow.start_po_processing(site.id)

    assert preview.status == "completed_with_errors"
    assert "Translated entries: 1" in preview.summary
    assert "Failed entries: 1" in preview.summary
    assert "Compiled MO files: 1" in preview.summary
    assert "locale/messages-es_ES.po" in preview.summary
    assert "Broken" in preview.summary


def test_workflow_service_reports_mo_compilation_failures_as_completed_with_errors(
    tmp_path: Path,
) -> None:
    """Verify workflow service reports mo compilation failures as completed with errors.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        POProcessingCompilationError:
            Raised when this callable hits the corresponding error path.
    """
    locale_dir = tmp_path / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po_file(locale_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po_file(locale_dir / "messages-es_AR.po", [("Hello", "")])

    class _FailingCompileRepository(PolibPOCatalogRepository):
        """Test helper for FailingCompileRepository.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        def compile_mo_file(self, file_data: POFileData) -> None:
            """Handle compile mo file.

            Args:
                self:
                    Value supplied to this callable.
                file_data:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                POProcessingCompilationError:
                    Raised when this callable hits the corresponding error path.
            """
            if file_data.locale == "es_AR":
                msg = "MO file compilation failed for es_AR."
                raise POProcessingCompilationError(msg)
            super().compile_mo_file(file_data)

    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(
        SiteRegistrationInput(
            name="Marketing Site",
            framework_type="wordpress",
            local_path=str(tmp_path),
            default_locale="es_ES",
            remote_connection=RemoteConnectionConfigInput(
                connection_type="sftp",
                host="example.com",
                port=22,
                username="deploy",
                password="super-secret",
                remote_path="/srv/app",
            ),
            is_active=True,
        )
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=_FailingCompileRepository()
        ),
    )

    preview = workflow.start_po_processing(site.id)

    assert preview.status == "completed_with_errors"
    assert "Compiled MO files: 1" in preview.summary
    assert "Failed MO files:" in preview.summary


def test_workflow_service_summarizes_dry_run_and_stats_only(tmp_path: Path) -> None:
    """Verify workflow service summarizes dry run and stats only.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    locale_dir = tmp_path / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po_file(locale_dir / "messages-es_ES.po", [("Save", "")])
    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(
        SiteRegistrationInput(
            name="Marketing Site",
            framework_type="wordpress",
            local_path=str(tmp_path),
            default_locale="es_ES",
            remote_connection=RemoteConnectionConfigInput(
                connection_type="sftp",
                host="example.com",
                port=22,
                username="deploy",
                password="super-secret",
                remote_path="/srv/app",
            ),
            is_active=True,
        )
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository(),
            translation_provider=_StubPOTranslationProvider(),
        ),
    )

    preview = workflow.start_po_processing(
        site.id,
        _request(
            site.default_locale,
            compile_mo=False,
            dry_run=True,
            stats_only=True,
        ),
    )

    assert "Dry-run: enabled" in preview.summary
    assert "Stats only: enabled" in preview.summary
    assert "Only fuzzy: disabled" in preview.summary
    assert "Skipped by sync-only: 0" in preview.summary
    assert "Written PO files: 0" in preview.summary


def test_workflow_service_summarizes_translation_inconsistencies(
    tmp_path: Path,
) -> None:
    """Verify workflow service summarizes translation inconsistencies.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    locale_dir = tmp_path / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po_file(locale_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po_file(locale_dir / "messages-es_AR.po", [("Hello", "Che hola")])
    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(
        SiteRegistrationInput(
            name="Marketing Site",
            framework_type="wordpress",
            local_path=str(tmp_path),
            default_locale="es_ES",
            remote_connection=RemoteConnectionConfigInput(
                connection_type="sftp",
                host="example.com",
                port=22,
                username="deploy",
                password="super-secret",
                remote_path="/srv/app",
            ),
            is_active=True,
        )
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository()
        ),
    )

    preview = workflow.start_po_processing(
        site.id,
        _request(site.default_locale, report_inconsistencies=True),
    )

    assert "Translation inconsistencies: 1" in preview.summary
    assert "Variant differences found: 1" in preview.summary
    assert "Variant difference details:" in preview.summary
    assert "Diferencia entre variantes:" in preview.summary
    assert "msgid='Hello'" in preview.summary


def test_workflow_service_reports_zero_translation_inconsistencies_when_enabled(
    tmp_path: Path,
) -> None:
    """Verify workflow service reports zero translation inconsistencies when enabled.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    locale_dir = tmp_path / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po_file(locale_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po_file(locale_dir / "messages-es_AR.po", [("Hello", "Hola")])
    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(
        SiteRegistrationInput(
            name="Marketing Site",
            framework_type="wordpress",
            local_path=str(tmp_path),
            default_locale="es_ES",
            remote_connection=RemoteConnectionConfigInput(
                connection_type="sftp",
                host="example.com",
                port=22,
                username="deploy",
                password="super-secret",
                remote_path="/srv/app",
            ),
            is_active=True,
        )
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository()
        ),
    )

    preview = workflow.start_po_processing(
        site.id,
        _request(site.default_locale, report_inconsistencies=True),
    )

    assert "Report inconsistencies: enabled" in preview.summary
    assert "Translation inconsistencies: 0" in preview.summary
    assert "Variant differences found: 0" in preview.summary
    assert "Variant difference details:" not in preview.summary


def test_workflow_service_reports_reused_translations_from_other_variants(
    tmp_path: Path,
) -> None:
    """Verify workflow service reports reused translations from other variants.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    first_dir = tmp_path / "plugin_a"
    second_dir = tmp_path / "plugin_b"
    first_dir.mkdir(parents=True, exist_ok=True)
    second_dir.mkdir(parents=True, exist_ok=True)
    _write_po_file(first_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po_file(first_dir / "messages-es_AR.po", [("Hello", "")])
    _write_po_file(second_dir / "checkout-es_ES.po", [("Hello", "")])
    _write_po_file(second_dir / "checkout-es_AR.po", [("Hello", "")])
    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(
        SiteRegistrationInput(
            name="Marketing Site",
            framework_type="wordpress",
            local_path=str(tmp_path),
            default_locale="es_ES,es_AR",
            remote_connection=RemoteConnectionConfigInput(
                connection_type="sftp",
                host="example.com",
                port=22,
                username="deploy",
                password="super-secret",
                remote_path="/srv/app",
            ),
            is_active=True,
        )
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository()
        ),
    )

    preview = workflow.start_po_processing(site.id)

    assert "Families found: 2" in preview.summary
    assert "Families processed: 2" in preview.summary
    assert "Reused from other variant: 1" in preview.summary


def test_workflow_service_wraps_po_processing_lookup_errors() -> None:
    """Verify workflow service wraps po processing lookup errors.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workflow = SiteRegistryPresentationWorkflowService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        project_sync_service=SyncStub(),
        po_processing_service=POProcessingService(
            repository=PolibPOCatalogRepository()
        ),
    )

    with pytest.raises(ControlledServiceError, match="Unknown site id: missing-site"):
        workflow.start_po_processing("missing-site")


def test_workflow_service_reports_unconfigured_po_processing_service() -> None:
    """Verify workflow service reports unconfigured po processing service.

    Returns:
        value:
            Structured value returned by this callable.
    """
    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(
        _build_registration(local_path="/workspace/marketing-site")
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=None,
    )

    preview = workflow.start_po_processing(site.id)

    assert preview.status == "completed"
    assert "PO processing service is not configured in this runtime." in preview.summary


def test_workflow_service_runs_sync_in_both_directions() -> None:
    """Verify workflow service runs sync in both directions.

    Returns:
        value:
            Structured value returned by this callable.
    """
    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(_build_registration())
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
    )

    remote_to_local = workflow.start_sync(site.id)
    local_to_remote = workflow.start_sync_to_remote(site.id)

    assert remote_to_local.status == "completed"
    assert local_to_remote.status == "completed"


def test_workflow_service_wraps_sync_lookup_errors_for_both_directions() -> None:
    """Verify workflow service wraps sync lookup errors for both directions.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workflow = SiteRegistryPresentationWorkflowService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        project_sync_service=SyncStub(),
    )

    with pytest.raises(ControlledServiceError, match="Unknown site id: missing-site"):
        workflow.start_sync("missing-site")

    with pytest.raises(ControlledServiceError, match="Unknown site id: missing-site"):
        workflow.start_sync_to_remote("missing-site")


def test_workflow_service_wraps_po_processing_service_errors() -> None:
    """Verify workflow service wraps po processing service errors.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        POProcessingTranslationError:
            Raised when this callable hits the corresponding error path.
    """

    class _ExplodingPOService:
        """Test helper for ExplodingPOService.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @staticmethod
        def process_site(
            site: RegisteredSite,
            cache_settings: POProcessingCacheSettings | None = None,
            progress_callback: Callable[[POProcessingProgress], None] | None = None,
        ) -> object:
            """Handle process site.

            Args:
                site:
                    Value supplied to this callable.
                cache_settings:
                    Value supplied to this callable.
                progress_callback:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                POProcessingTranslationError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "PO workflow exploded."
            raise POProcessingTranslationError(msg)

    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(
        _build_registration(local_path="/workspace/marketing-site")
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=cast(POProcessingService, _ExplodingPOService()),
    )

    with pytest.raises(ControlledServiceError, match=r"PO workflow exploded\."):
        workflow.start_po_processing(site.id)


def test_workflow_service_wraps_cache_settings_load_errors() -> None:
    """Verify workflow service wraps cache settings load errors.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        ControlledServiceError:
            Raised when this callable hits the corresponding error path.
    """

    class FailingSettingsService:
        """Test helper for FailingSettingsService.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @staticmethod
        def load_settings() -> SettingsStateViewModel:
            """Handle load settings.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                ControlledServiceError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = "Settings load failed."
            raise ControlledServiceError(msg)

    repository = InMemorySiteRegistryRepository()
    site_service = _build_domain_service(repository)
    site = site_service.create_site(
        _build_registration(local_path="/workspace/marketing-site")
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=site_service,
        project_sync_service=SyncStub(),
        po_processing_service=cast(POProcessingService, object()),
        settings_service=cast(TomlSettingsService, FailingSettingsService()),
    )

    with pytest.raises(ControlledServiceError, match=r"Settings load failed\."):
        workflow._build_po_processing_cache_settings(site)
    with pytest.raises(ControlledServiceError, match=r"Settings load failed\."):
        workflow._build_catalog_destination_settings()


def test_workflow_service_loads_catalog_destination_settings(tmp_path: Path) -> None:
    """Load explicit catalog destination defaults through presentation wiring.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate successful settings delegation.
    """
    settings_service = TomlSettingsService(tmp_path / "settings.toml")
    settings_service.reset_settings()
    workflow = SiteRegistryPresentationWorkflowService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        project_sync_service=SyncStub(),
        settings_service=settings_service,
    )

    destination_settings = workflow._build_catalog_destination_settings()

    assert destination_settings == POCatalogDestinationSettings()


def test_workflow_service_trusts_remote_host_key_with_explicit_confirmation() -> None:
    """Verify workflow service trusts remote host key with explicit confirmation.

    Returns:
        value:
            Structured value returned by this callable.
    """
    repository = InMemorySiteRegistryRepository()
    service = _build_domain_service(repository)
    created = service.create_site(_build_registration())
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
    )

    result = workflow.trust_remote_host_key(created.id)

    assert result.success is True
    assert result.message == "Connected successfully."


def test_workflow_service_wraps_host_key_trust_without_remote_connection() -> None:
    """Verify workflow service wraps host key trust without remote connection.

    Returns:
        value:
            Structured value returned by this callable.
    """
    repository = InMemorySiteRegistryRepository()
    service = _build_domain_service(repository)
    created = service.create_site(
        SiteRegistrationInput(
            name="Local Only",
            framework_type="wordpress",
            local_path="/workspace/local-only",
            default_locale="en_US",
            remote_connection=None,
            is_active=True,
        )
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
    )

    with pytest.raises(
        ControlledServiceError,
        match=r"Remote host-key trust requires a configured remote connection\.",
    ):
        workflow.trust_remote_host_key(created.id)


def test_workflow_service_raises_if_remote_connecti_di_312a(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify workflow service raises if remote connection disappears after host key.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    repository = InMemorySiteRegistryRepository()
    service = _build_domain_service(repository)
    created = service.create_site(_build_registration())
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
    )
    original_get_site = service.get_site

    def _site_without_remote(site_id: str) -> RegisteredSite:
        """Handle site without remote.

        Args:
            site_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return replace(original_get_site(site_id), remote_connection=None)

    monkeypatch.setattr(service, "get_site", _site_without_remote)
    monkeypatch.setattr(
        site_registry_services,
        "_require_remote_connection_for_host_key_trust",
        lambda site: None,
    )
    with pytest.raises(
        AssertionError,
        match=r"Remote connection unexpectedly missing after validation\.",
    ):
        workflow.trust_remote_host_key(created.id)


def test_framework_aware_workflow_service_builds_matched_audit_preview(
    tmp_path: Path,
) -> None:
    """Verify framework aware workflow service builds matched audit preview.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    project_path = tmp_path / "wordpress-site"
    project_path.mkdir()
    (project_path / "wp-config.php").write_text("<?php\n", encoding="utf-8")
    (project_path / "wp-content").mkdir()
    (project_path / "wp-includes").mkdir()
    repository = InMemorySiteRegistryRepository()
    service = SiteRegistryService(
        repository=repository,
        framework_detection_service=FrameworkDetectionService(
            registry=FrameworkAdapterRegistry.discover_installed()
        ),
        remote_connection_service=_build_remote_connection_service(),
    )
    created = service.create_site(
        _build_registration(framework_type="unknown", local_path=str(project_path))
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
    )

    audit = workflow.start_audit(created.id)

    assert audit.status == "completed"
    assert audit.findings_count > 0
    assert "wp-config.php" in audit.findings_summary


def test_workflow_service_maps_source_audit_summary(tmp_path: Path) -> None:
    """Verify workflow service maps source-audit results into audit view state.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    project_path = tmp_path / "django-source"
    project_path.mkdir()
    (project_path / "manage.py").write_text("print('manage')\n", encoding="utf-8")
    config_dir = project_path / "config"
    config_dir.mkdir()
    (config_dir / "settings.py").write_text("DEBUG = True\n", encoding="utf-8")
    models_path = project_path / "shop" / "models.py"
    models_path.parent.mkdir()
    models_path.write_text(
        "from django.utils.translation import gettext\n"
        "title = gettext('Missing source title')\n",
        encoding="utf-8",
    )
    po_path = project_path / "locale" / "es" / "LC_MESSAGES" / "django.po"
    po_path.parent.mkdir(parents=True)
    po_path.write_text(
        'msgid ""\nmsgstr ""\n"Language: es\\n"\n',
        encoding="utf-8",
    )
    repository = InMemorySiteRegistryRepository()
    service = SiteRegistryService(
        repository=repository,
        framework_detection_service=FrameworkDetectionService(
            registry=FrameworkAdapterRegistry.discover_installed()
        ),
        remote_connection_service=_build_remote_connection_service(),
    )
    created = service.create_site(
        _build_registration(framework_type="unknown", local_path=str(project_path))
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
        source_audit_workflows=SourceAuditWorkflowDependencies(
            audit_service=SourceAuditService(
                scanner_registry=SourceAuditScannerRegistry.default(),
                po_repository=PolibPOCatalogRepository(),
            ),
        ),
    )

    audit = workflow.start_audit(created.id)

    assert audit.status == "completed"
    assert audit.findings_count == 1
    assert "Source audit dry-run: enabled" in audit.findings_summary
    assert "Scanner origins: django" in audit.findings_summary
    assert "Missing PO entry: Missing source title" in audit.findings_summary


def test_workflow_service_maps_empty_source_audit_summary_for_matched_framework(
    tmp_path: Path,
) -> None:
    """Verify matched projects with no findings render an empty source summary.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    project_path = tmp_path / "django-empty"
    project_path.mkdir()
    (project_path / "manage.py").write_text("print('manage')\n", encoding="utf-8")
    config_dir = project_path / "config"
    config_dir.mkdir()
    (config_dir / "settings.py").write_text("DEBUG = True\n", encoding="utf-8")
    repository = InMemorySiteRegistryRepository()
    service = SiteRegistryService(
        repository=repository,
        framework_detection_service=FrameworkDetectionService(
            registry=FrameworkAdapterRegistry.discover_installed()
        ),
        remote_connection_service=_build_remote_connection_service(),
    )
    created = service.create_site(
        _build_registration(framework_type="unknown", local_path=str(project_path))
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
        source_audit_workflows=SourceAuditWorkflowDependencies(
            audit_service=SourceAuditService(
                scanner_registry=SourceAuditScannerRegistry.default(),
                po_repository=PolibPOCatalogRepository(),
            ),
        ),
    )

    audit = workflow.start_audit(created.id)

    assert audit.status == "completed"
    assert audit.findings_count == 0
    assert "Scanner origins: none" in audit.findings_summary
    assert "Findings:" not in audit.findings_summary


def test_workflow_service_uses_framework_preview_when_source_audit_has_no_findings(
    tmp_path: Path,
) -> None:
    """Verify unmatched projects with no source findings keep framework preview.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    project_path = tmp_path / "generic"
    project_path.mkdir()
    (project_path / "README.txt").write_text("generic\n", encoding="utf-8")
    repository = InMemorySiteRegistryRepository()
    service = SiteRegistryService(
        repository=repository,
        framework_detection_service=FrameworkDetectionService(
            registry=FrameworkAdapterRegistry.discover_installed()
        ),
        remote_connection_service=_build_remote_connection_service(),
    )
    created = service.create_site(
        _build_registration(framework_type="customapp", local_path=str(project_path))
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
        source_audit_workflows=SourceAuditWorkflowDependencies(
            audit_service=SourceAuditService(
                scanner_registry=SourceAuditScannerRegistry.default(),
                po_repository=PolibPOCatalogRepository(),
            ),
        ),
    )

    audit = workflow.start_audit(created.id)

    assert audit.status == "completed"
    assert audit.findings_count == 0
    assert "No supported framework was detected" in audit.findings_summary


def test_workflow_service_maps_unmatched_source_audit_findings(
    tmp_path: Path,
) -> None:
    """Verify unmatched projects can still report shared scanner findings.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    project_path = tmp_path / "generic-js"
    project_path.mkdir()
    (project_path / "checkout.js").write_text(
        "const label = 'Confirm order';\n",
        encoding="utf-8",
    )
    repository = InMemorySiteRegistryRepository()
    service = SiteRegistryService(
        repository=repository,
        framework_detection_service=FrameworkDetectionService(
            registry=FrameworkAdapterRegistry.discover_installed()
        ),
        remote_connection_service=_build_remote_connection_service(),
    )
    created = service.create_site(
        _build_registration(framework_type="customapp", local_path=str(project_path))
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
        source_audit_workflows=SourceAuditWorkflowDependencies(
            audit_service=SourceAuditService(
                scanner_registry=SourceAuditScannerRegistry.default(),
                po_repository=PolibPOCatalogRepository(),
            ),
        ),
    )

    audit = workflow.start_audit(created.id)

    assert audit.status == "completed"
    assert audit.findings_count == 1
    assert "Framework evidence:" not in audit.findings_summary
    assert "Hardcoded visible text: Confirm order" in audit.findings_summary


def test_workflow_service_uses_framework_preview_without_source_audit_service(
    tmp_path: Path,
) -> None:
    """Verify unmatched projects keep framework preview without source audit.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    project_path = tmp_path / "generic-no-source-audit"
    project_path.mkdir()
    repository = InMemorySiteRegistryRepository()
    service = SiteRegistryService(
        repository=repository,
        framework_detection_service=FrameworkDetectionService(
            registry=FrameworkAdapterRegistry.discover_installed()
        ),
        remote_connection_service=_build_remote_connection_service(),
    )
    created = service.create_site(
        _build_registration(framework_type="customapp", local_path=str(project_path))
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
    )

    audit = workflow.start_audit(created.id)

    assert audit.status == "completed"
    assert audit.findings_count == 0
    assert "No supported framework was detected" in audit.findings_summary


def test_workflow_service_wraps_source_audit_errors_for_unmatched_framework(
    tmp_path: Path,
) -> None:
    """Verify unmatched source-audit failures become controlled errors.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    project_path = tmp_path / "custom-broken-audit"
    project_path.mkdir()
    repository = InMemorySiteRegistryRepository()
    service = SiteRegistryService(
        repository=repository,
        framework_detection_service=FrameworkDetectionService(
            registry=FrameworkAdapterRegistry.discover_installed()
        ),
        remote_connection_service=_build_remote_connection_service(),
    )
    created = service.create_site(
        _build_registration(framework_type="customapp", local_path=str(project_path))
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
        source_audit_workflows=SourceAuditWorkflowDependencies(
            audit_service=_FailingSourceAuditService(),
        ),
    )

    with pytest.raises(ControlledServiceError, match=r"source audit failed"):
        workflow.start_audit(created.id)


def test_workflow_service_wraps_source_audit_errors_for_matched_framework(
    tmp_path: Path,
) -> None:
    """Verify matched source-audit service failures become controlled errors.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    project_path = tmp_path / "django-broken-audit"
    project_path.mkdir()
    (project_path / "manage.py").write_text("print('manage')\n", encoding="utf-8")
    config_dir = project_path / "config"
    config_dir.mkdir()
    (config_dir / "settings.py").write_text("DEBUG = True\n", encoding="utf-8")
    repository = InMemorySiteRegistryRepository()
    service = SiteRegistryService(
        repository=repository,
        framework_detection_service=FrameworkDetectionService(
            registry=FrameworkAdapterRegistry.discover_installed()
        ),
        remote_connection_service=_build_remote_connection_service(),
    )
    created = service.create_site(
        _build_registration(framework_type="unknown", local_path=str(project_path))
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
        source_audit_workflows=SourceAuditWorkflowDependencies(
            audit_service=_FailingSourceAuditService(),
        ),
    )

    with pytest.raises(ControlledServiceError, match=r"source audit failed"):
        workflow.start_audit(created.id)


def test_framework_aware_workflow_service_wraps_lookup_errors() -> None:
    """Verify framework aware workflow service wraps lookup errors.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workflow = SiteRegistryPresentationWorkflowService(
        service=SiteRegistryService(repository=InMemorySiteRegistryRepository()),
        project_sync_service=SyncStub(),
    )

    with pytest.raises(ControlledServiceError, match=r"Unknown site id: missing-site"):
        workflow.start_audit("missing-site")


def test_workflow_service_wraps_local_to_remote_lookup_errors() -> None:
    """Verify workflow service wraps local to remote lookup errors.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workflow = SiteRegistryPresentationWorkflowService(
        service=SiteRegistryService(repository=InMemorySiteRegistryRepository()),
        project_sync_service=SyncStub(),
    )

    with pytest.raises(ControlledServiceError, match=r"Unknown site id: missing-site"):
        workflow.start_sync_to_remote("missing-site")


def test_build_sync_status_covers_empty_upload_and_download_summaries() -> None:
    """Verify build sync status covers empty upload and download summaries.

    Returns:
        value:
            Structured value returned by this callable.
    """
    upload_status = _build_sync_status(
        SyncResult(
            direction=SyncDirection.LOCAL_TO_REMOTE,
            success=True,
            project_id="site-1",
            connection_type="sftp",
            local_path="/workspace/site-1",
            summary=SyncSummary(
                files_discovered=0,
                files_downloaded=0,
                directories_created=0,
                bytes_downloaded=0,
                files_uploaded=0,
                bytes_uploaded=0,
            ),
            error=None,
        )
    )
    download_status = _build_sync_status(
        SyncResult(
            direction=SyncDirection.REMOTE_TO_LOCAL,
            success=True,
            project_id="site-1",
            connection_type="sftp",
            local_path="/workspace/site-1",
            summary=SyncSummary(
                files_discovered=1,
                files_downloaded=1,
                directories_created=0,
                bytes_downloaded=10,
            ),
            error=None,
        )
    )

    assert upload_status.summary == "Local workspace is empty. No files were uploaded."
    assert download_status.summary == "Downloaded 1 files into /workspace/site-1."


def test_build_sync_status_covers_non_empty_upload_71ef() -> None:
    """Verify build sync status covers non empty upload empty download and failed.

    fallback.

    Returns:
        value:
            Structured value returned by this callable.
    """
    upload_status = _build_sync_status(
        SyncResult(
            direction=SyncDirection.LOCAL_TO_REMOTE,
            success=True,
            project_id="site-1",
            connection_type="sftp",
            local_path="/workspace/site-1",
            summary=SyncSummary(
                files_discovered=2,
                files_downloaded=0,
                directories_created=1,
                bytes_downloaded=0,
                files_uploaded=2,
                bytes_uploaded=12,
            ),
            error=None,
        )
    )
    empty_download_status = _build_sync_status(
        SyncResult(
            direction=SyncDirection.REMOTE_TO_LOCAL,
            success=True,
            project_id="site-1",
            connection_type="sftp",
            local_path="/workspace/site-1",
            summary=SyncSummary(
                files_discovered=0,
                files_downloaded=0,
                directories_created=0,
                bytes_downloaded=0,
            ),
            error=None,
        )
    )
    failed_status = _build_sync_status(
        SyncResult(
            direction=SyncDirection.REMOTE_TO_LOCAL,
            success=False,
            project_id="site-1",
            connection_type="sftp",
            local_path="/workspace/site-1",
            summary=SyncSummary(
                files_discovered=0,
                files_downloaded=0,
                directories_created=0,
                bytes_downloaded=0,
            ),
            error=None,
        )
    )

    assert (
        upload_status.summary
        == "Uploaded 2 files from /workspace/site-1 into the remote workspace."
    )
    assert (
        empty_download_status.summary
        == "Remote workspace is empty. No files were downloaded."
    )
    assert failed_status.error_code == "sync_failed"
    assert "but no detailed sync error was provided" in failed_status.summary


def test_build_sync_status_uses_explicit_error_details_when_present() -> None:
    """Verify build sync status uses explicit error details when present.

    Returns:
        value:
            Structured value returned by this callable.
    """
    failed_status = _build_sync_status(
        SyncResult(
            direction=SyncDirection.REMOTE_TO_LOCAL,
            success=False,
            project_id="site-1",
            connection_type="sftp",
            local_path="/workspace/site-1",
            summary=SyncSummary(
                files_discovered=0,
                files_downloaded=0,
                directories_created=0,
                bytes_downloaded=0,
            ),
            error=SyncError(code="transport_failed", message="Transport failed."),
        )
    )

    assert failed_status.error_code == "transport_failed"
    assert failed_status.summary == "Transport failed."


def test_build_project_detail_without_detection_keeps_base_metadata_only() -> None:
    """Verify build project detail without detection keeps base metadata only.

    Returns:
        value:
            Structured value returned by this callable.
    """
    detail = _build_project_detail(
        RegisteredSite(
            project=SiteProject(
                id="site-1",
                name="Marketing Site",
                framework_type="wordpress",
                local_path="/workspace/marketing-site",
                default_locale="en_US",
                is_active=True,
            ),
            remote_connection=RemoteConnectionConfig(
                id="remote-site-1",
                site_project_id="site-1",
                connection_type="ftp",
                host="ftp.example.com",
                port=21,
                username="deploy",
                password="secret",
                remote_path="/public_html",
            ),
        )
    )

    assert (
        detail.metadata_summary
        == "Framework: WordPress | Remote user: deploy | Connection type: ftp"
    )


def test_build_project_detail_without_remote_connection_is_explicit() -> None:
    """Verify build project detail without remote connection is explicit.

    Returns:
        value:
            Structured value returned by this callable.
    """
    detail = _build_project_detail(
        RegisteredSite(
            project=SiteProject(
                id="site-1",
                name="Local Only",
                framework_type="django",
                local_path="/workspace/local-only",
                default_locale="en_US",
                is_active=True,
            ),
            remote_connection=None,
        )
    )

    assert detail.default_locale == "en_US"
    assert detail.configuration_summary == (
        "Locale: en_US | Compile MO: enabled | External translator: enabled | "
        "Translation cache: enabled | Only fuzzy: disabled | "
        "Dry-run: disabled | Stats only: disabled | "
        "Report inconsistencies: disabled | "
        "Scan source strings: disabled | "
        "Generate source entries: disabled | "
        "Remote connection: None"
    )
    assert (
        detail.metadata_summary
        == "Framework: Django | Remote connection: none configured"
    )


def test_build_project_detail_includes_matched_framework_evidence() -> None:
    """Verify build project detail includes matched framework evidence.

    Returns:
        value:
            Structured value returned by this callable.
    """
    detail = _build_project_detail(
        RegisteredSite(
            project=SiteProject(
                id="site-1",
                name="Marketing Site",
                framework_type="wordpress",
                local_path="/workspace/marketing-site",
                default_locale="en_US",
                is_active=True,
            ),
            remote_connection=RemoteConnectionConfig(
                id="remote-site-1",
                site_project_id="site-1",
                connection_type="ftp",
                host="ftp.example.com",
                port=21,
                username="deploy",
                password="secret",
                remote_path="/public_html",
            ),
        ),
        FrameworkDetectionResult(
            matched=True,
            framework_type="wordpress",
            adapter_name="WordPress",
            confidence=100,
            evidence=["wp-config.php", "wp-content/languages"],
            relevant_paths=["/workspace/marketing-site"],
            config_files=["wp-config.php"],
            warnings=[],
        ),
    )

    assert "Framework detection: WordPress via WordPress" in detail.metadata_summary
    assert "wp-config.php; wp-content/languages" in detail.metadata_summary


def test_build_project_rule_overrides_backfills_missing_target_rule_key() -> None:
    """Verify build project rule overrides backfills missing target rule key.

    Returns:
        value:
            Structured value returned by this callable.
    """
    overrides = _build_project_rule_overrides(
        (
            SyncRuleEditorItemViewModel(
                rule_key="framework:locale|directory|include",
                target_rule_key=None,
                relative_path="locale",
                filter_type="directory",
                behavior="include",
                description="Keep framework locale sync.",
                source="framework",
                is_enabled=True,
                is_removable=False,
            ),
        )
    )

    assert overrides[0].target_rule_key == "framework:locale|directory|include"


def test_catalog_service_wraps_framework_detection_ambiguity() -> None:
    """Verify catalog service wraps framework detection ambiguity.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        FrameworkDetectionAmbiguityError:
            Raised when this callable hits the corresponding error path.
    """
    repository = InMemorySiteRegistryRepository()

    class AmbiguousDetectionService(SiteRegistryService):
        """Test helper for AmbiguousDetectionService.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        @override
        def detect_framework(self, project_path: str) -> FrameworkDetectionResult:
            """Handle detect framework.

            Args:
                self:
                    Value supplied to this callable.
                project_path:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.

            Raises:
                FrameworkDetectionAmbiguityError:
                    Raised when this callable hits the corresponding error path.
            """
            msg = (
                "Multiple framework adapters matched the project path with "
                "the same confidence."
            )
            raise FrameworkDetectionAmbiguityError(msg)

    service = AmbiguousDetectionService(repository=repository)
    created = service.create_site(_build_registration())
    catalog = SiteRegistryPresentationCatalogService(service)

    with pytest.raises(
        ControlledServiceError,
        match=(
            r"Multiple framework adapters matched the project path with "
            r"the same confidence\."
        ),
    ):
        catalog.get_project_detail(created.id)


def _build_domain_service(
    repository: InMemorySiteRegistryRepository,
) -> SiteRegistryService:
    """Handle build domain service.

    Args:
        repository:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return SiteRegistryService(
        repository=repository,
        framework_detection_service=FrameworkDetectionService(
            registry=FrameworkAdapterRegistry.discover_installed()
        ),
        remote_connection_service=_build_remote_connection_service(),
    )


def _build_framework_sync_scope_service() -> FrameworkSyncScopeService:
    """Handle build framework sync scope service.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return FrameworkSyncScopeService(
        registry=FrameworkAdapterRegistry.discover_installed()
    )


def _build_remote_connection_service() -> RemoteConnectionService:
    """Handle build remote connection service.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return RemoteConnectionService(
        registry=RemoteConnectionRegistry.default_registry(
            providers=[SuccessfulSFTPProvider()]
        )
    )


def test_workflow_service_generates_catalog_entries_for_detected_framework(
    tmp_path: Path,
) -> None:
    """Verify catalog generation receives the framework detected from the project.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate framework detection and presentation mapping.
    """
    project_path = tmp_path / "django-generation"
    project_path.mkdir()
    (project_path / "manage.py").write_text("print('manage')\n", encoding="utf-8")
    config_dir = project_path / "config"
    config_dir.mkdir()
    (config_dir / "settings.py").write_text("DEBUG = True\n", encoding="utf-8")
    service = _build_domain_service(InMemorySiteRegistryRepository())
    created = service.create_site(
        _build_registration(framework_type="unknown", local_path=str(project_path))
    )
    generation_service = _RecordingSourceCatalogGenerationService(
        _source_catalog_generation_result()
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
        source_audit_workflows=SourceAuditWorkflowDependencies(
            catalog_generation_service=generation_service,
        ),
    )

    summary = workflow.generate_source_audit_entries(created.id)

    assert summary.status == "completed"
    assert generation_service.sites[0].framework_type == "django"


def test_workflow_service_generates_catalog_entries_for_unmatched_framework(
    tmp_path: Path,
) -> None:
    """Verify unmatched projects preserve their configured framework for generation.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate the unmatched detection branch.
    """
    project_path = tmp_path / "generic-generation"
    project_path.mkdir()
    (project_path / "README.txt").write_text("generic\n", encoding="utf-8")
    service = _build_domain_service(InMemorySiteRegistryRepository())
    created = service.create_site(
        _build_registration(framework_type="customapp", local_path=str(project_path))
    )
    generation_service = _RecordingSourceCatalogGenerationService(
        _source_catalog_generation_result()
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
        source_audit_workflows=SourceAuditWorkflowDependencies(
            catalog_generation_service=generation_service,
        ),
    )

    workflow.generate_source_audit_entries(created.id)

    assert generation_service.sites[0].framework_type == "customapp"


def test_workflow_service_applies_source_generation_execution_overrides(
    tmp_path: Path,
) -> None:
    """Verify source generation applies per-run translation and cache overrides.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate effective run settings passed to generation.
    """
    project_path = tmp_path / "override-generation"
    project_path.mkdir()
    service = _build_domain_service(InMemorySiteRegistryRepository())
    created = service.create_site(
        _build_registration(framework_type="customapp", local_path=str(project_path))
    )
    generation_service = _RecordingSourceCatalogGenerationService(
        _source_catalog_generation_result()
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
        source_audit_workflows=SourceAuditWorkflowDependencies(
            catalog_generation_service=generation_service,
        ),
    )

    workflow.generate_source_audit_entries(
        created.id,
        request=_request(
            "es",
            compile_mo=False,
            use_external_translator=False,
            use_translation_cache=False,
            stats_only=True,
        ),
    )

    generation_site = generation_service.sites[0]
    assert generation_site.default_locale == "es"
    assert generation_site.compile_mo is False
    assert generation_site.use_external_translator is False
    assert generation_site.stats_only is True
    assert generation_service.cache_settings[0].enabled is False


def test_workflow_service_reports_unavailable_catalog_generation() -> None:
    """Verify missing catalog-generation wiring surfaces a controlled error.

    Returns:
        None:
            Assertions validate the presentation error boundary.
    """
    workflow = SiteRegistryPresentationWorkflowService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        project_sync_service=SyncStub(),
    )

    with pytest.raises(
        ControlledServiceError,
        match=r"Source catalog generation is unavailable\.",
    ):
        workflow.generate_source_audit_entries("missing")


def test_workflow_service_wraps_catalog_generation_lookup_failure() -> None:
    """Verify missing projects surface a controlled generation lookup error.

    Returns:
        None:
            Assertions validate the site-registry error boundary.
    """
    generation_service = _RecordingSourceCatalogGenerationService(
        _source_catalog_generation_result()
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=_build_domain_service(InMemorySiteRegistryRepository()),
        project_sync_service=SyncStub(),
        source_audit_workflows=SourceAuditWorkflowDependencies(
            catalog_generation_service=generation_service,
        ),
    )

    with pytest.raises(ControlledServiceError, match=r"missing"):
        workflow.generate_source_audit_entries("missing")


def test_workflow_service_wraps_catalog_generation_domain_failure(
    tmp_path: Path,
) -> None:
    """Verify source-catalog domain failures surface as controlled UI errors.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate the source-audit error boundary.
    """
    project_path = tmp_path / "failing-generation"
    project_path.mkdir()
    service = _build_domain_service(InMemorySiteRegistryRepository())
    created = service.create_site(
        _build_registration(framework_type="customapp", local_path=str(project_path))
    )
    workflow = SiteRegistryPresentationWorkflowService(
        service=service,
        project_sync_service=SyncStub(),
        source_audit_workflows=SourceAuditWorkflowDependencies(
            catalog_generation_service=_FailingSourceCatalogGenerationService(),
        ),
    )

    with pytest.raises(
        ControlledServiceError,
        match=rf"catalog generation failed for {created.id} with configured cache",
    ):
        workflow.generate_source_audit_entries(created.id)


def test_source_catalog_generation_summary_maps_success_and_command_output() -> None:
    """Verify catalog generation success becomes operator-facing audit state.

    Returns:
        None:
            Assertions validate generated, skipped, compiled, and command text.
    """
    result = _source_catalog_generation_result(
        catalog_destinations=(
            POCatalogDestination(
                locale="es",
                domain="django",
                layout="existing",
                relative_path="locale/es/LC_MESSAGES/django.po",
                source=POCatalogDestinationSource.EXISTING_CATALOG,
                create_required=False,
            ),
        ),
        command_results=(
            SourceCatalogCommandResult(
                locale="es",
                domain="django",
                command=("python", "manage.py", "makemessages"),
                succeeded=True,
                detail="stdout=processing locale es",
            ),
        ),
    )

    summary = build_source_catalog_generation_summary_view_model(result)

    assert summary.status == "completed"
    assert summary.findings_count == 0
    assert "Generated entries: 1" in summary.findings_summary
    assert "Skipped entries: 2" in summary.findings_summary
    assert "Compiled MO files: 1" in summary.findings_summary
    assert "makemessages commands: 1" in summary.findings_summary
    assert "Translated entries: 1" in summary.findings_summary
    assert "Translated from cache: 1" in summary.findings_summary
    assert "Translated via provider: 0" in summary.findings_summary
    assert "Catalog destination: locale/es/LC_MESSAGES/django.po" in (
        summary.findings_summary
    )


def test_source_catalog_generation_summary_maps_failures() -> None:
    """Verify catalog and MO failures become visible summary state.

    Returns:
        None:
            Assertions validate controlled failure rendering.
    """
    result = _source_catalog_generation_result(
        failures=(
            SourceCatalogGenerationFailure(
                stage="makemessages",
                target="es",
                error_message="stderr=django unavailable",
            ),
        ),
        compilation_failures=(
            POCompilationFailure(
                relative_path="locale/es/LC_MESSAGES/django.po",
                locale="es",
                mo_path="locale/es/LC_MESSAGES/django.mo",
                error_message="compile failed",
            ),
        ),
        translation_failures=(
            POProcessingFailure(
                relative_path="locale/es/LC_MESSAGES/django.po",
                locale="es",
                msgid="Missing title",
                error_message="provider unavailable",
            ),
        ),
    )

    summary = build_source_catalog_generation_summary_view_model(result)

    assert summary.status == "completed_with_errors"
    assert summary.findings_count == 3
    assert "Generation failures:" in summary.findings_summary
    assert "MO compilation failures:" in summary.findings_summary
    assert "Translation failures:" in summary.findings_summary
    assert "msgid 'Missing title'" in summary.findings_summary


def _source_catalog_generation_result(
    *,
    failures: tuple[SourceCatalogGenerationFailure, ...] = (),
    command_results: tuple[SourceCatalogCommandResult, ...] = (),
    compilation_failures: tuple[POCompilationFailure, ...] = (),
    translation_failures: tuple[POProcessingFailure, ...] = (),
    catalog_destinations: tuple[POCatalogDestination, ...] = (),
    **translation_metrics: int,
) -> SourceCatalogGenerationResult:
    """Build one typed catalog-generation result for presentation mapping.

    Args:
        failures:
            Controlled source catalog failures.
        command_results:
            Framework preparation outcomes.
        compilation_failures:
            Existing MO compilation failures.
        translation_failures:
            Existing shared item-level translation failures.
        catalog_destinations:
            Explicit catalogs selected by destination resolution.
        **translation_metrics:
            Optional automatic-translation metric overrides.

    Returns:
        SourceCatalogGenerationResult:
            Typed presentation mapper fixture.
    """
    audit = SourceAuditResult(
        candidates=(),
        findings=(),
        missing_entries=(),
        summary=SourceAuditSummary.from_findings(
            candidates=(),
            findings=(),
            dry_run=True,
        ),
        dry_run=True,
    )
    return SourceCatalogGenerationResult(
        audit=audit,
        planned_entries=3,
        generated_entries=1,
        skipped_entries=2,
        failed_entries=len(failures) + len(translation_failures),
        files_written=1,
        mo_files_compiled=1,
        failures=failures,
        command_results=command_results,
        compilation_failures=compilation_failures,
        translation_failures=translation_failures,
        catalog_destinations=catalog_destinations,
        dry_run=False,
        translated_entries=translation_metrics.get("translated_entries", 1),
        entries_translated_from_cache=translation_metrics.get(
            "entries_translated_from_cache",
            1,
        ),
        entries_translated_from_provider=translation_metrics.get(
            "entries_translated_from_provider",
            0,
        ),
    )


def _build_registration(
    *,
    framework_type: str = "wordpress",
    local_path: str = "/workspace/marketing-site",
    scan_source_strings: bool = False,
    generate_source_entries: bool = False,
) -> SiteRegistrationInput:
    """Handle build registration.

    Args:
        framework_type:
            Value supplied to this callable.
        local_path:
            Value supplied to this callable.
        scan_source_strings:
            Whether translation runs source generation before PO processing.
        generate_source_entries:
            Whether translation persists findings before PO processing.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return SiteRegistrationInput(
        name="Marketing Site",
        framework_type=framework_type,
        local_path=local_path,
        default_locale="en_US",
        remote_connection=RemoteConnectionConfigInput(
            connection_type="sftp",
            host="example.com",
            port=22,
            username="deploy",
            password="super-secret",
            remote_path="/srv/app",
        ),
        is_active=True,
        scan_source_strings=scan_source_strings,
        generate_source_entries=generate_source_entries,
    )


def _build_editor() -> SiteEditorViewModel:
    """Handle build editor.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return SiteEditorViewModel(
        site_id=None,
        name="Marketing Site",
        framework_type="wordpress",
        local_path="/workspace/marketing-site",
        default_locale="en_US",
        connection_type="sftp",
        remote_host="example.com",
        remote_port="22",
        remote_username="deploy",
        remote_password="super-secret",
        remote_path="/srv/app",
        is_active=True,
        use_adapter_sync_filters=False,
    )


def _write_po_file(path: Path, entries: list[tuple[str, str]]) -> None:
    """Handle write po file.

    Args:
        path:
            Value supplied to this callable.
        entries:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    po_file = polib.POFile()
    po_file.metadata = {"Language": path.stem.split("-")[-1]}
    for msgid, msgstr in entries:
        po_file.append(polib.POEntry(msgid=msgid, msgstr=msgstr))
    po_file.save(str(path))
