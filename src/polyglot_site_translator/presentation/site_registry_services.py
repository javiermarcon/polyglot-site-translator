"""Presentation adapters for the real site registry service."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Protocol

from polyglot_site_translator.domain.framework_detection.errors import (
    FrameworkDetectionError,
)
from polyglot_site_translator.domain.framework_detection.models import (
    FrameworkDetectionResult,
)
from polyglot_site_translator.domain.po_processing.errors import POProcessingError
from polyglot_site_translator.domain.po_processing.models import (
    POProcessingCacheSettings,
    POProcessingProgress,
    POProcessingResult,
)
from polyglot_site_translator.domain.remote_connections.models import (
    NO_REMOTE_CONNECTION_VALUE,
    RemoteConnectionConfigInput,
    RemoteConnectionFlags,
    RemoteConnectionTestResult,
)
from polyglot_site_translator.domain.site_registry.errors import (
    SiteRegistryConfigurationError,
    SiteRegistryConflictError,
    SiteRegistryNotFoundError,
    SiteRegistryPersistenceError,
    SiteRegistryValidationError,
)
from polyglot_site_translator.domain.site_registry.models import (
    RegisteredSite,
    SiteRegistrationInput,
)
from polyglot_site_translator.domain.source_audit.catalog_destinations import (
    POCatalogDestinationSettings,
)
from polyglot_site_translator.domain.source_audit.errors import SourceAuditError
from polyglot_site_translator.domain.source_audit.models import (
    SourceAuditProgress,
    SourceAuditResult,
    SourceCatalogGenerationResult,
)
from polyglot_site_translator.domain.sync.errors import (
    SYNC_SCOPE_RESOLUTION_ERRORS,
    SyncConfigurationError,
    SyncScopePersistenceError,
)
from polyglot_site_translator.domain.sync.models import (
    SyncDirection,
    SyncProgressEvent,
    SyncResult,
)
from polyglot_site_translator.domain.sync.scope import (
    ProjectSyncRuleOverride,
    ResolvedSyncRule,
    ResolvedSyncScope,
    SyncFilterType,
    SyncRuleBehavior,
    SyncRuleSource,
    build_sync_rule_key,
)
from polyglot_site_translator.infrastructure.database_location import (
    resolve_sqlite_database_location,
)
from polyglot_site_translator.infrastructure.settings import TomlSettingsService
from polyglot_site_translator.presentation.contracts import (
    ProjectCatalogService,
    ProjectRegistryManagementService,
    ProjectWorkflowService,
)
from polyglot_site_translator.presentation.errors import ControlledServiceError
from polyglot_site_translator.presentation.view_models import (
    AuditSummaryViewModel,
    POProcessingSummaryViewModel,
    ProjectDetailViewModel,
    ProjectEditorStateViewModel,
    ProjectSummaryViewModel,
    RemoteConnectionTestResultViewModel,
    SettingsStateViewModel,
    SiteEditorViewModel,
    SyncRuleEditorItemViewModel,
    SyncStatusViewModel,
    TranslationWorkflowRequestViewModel,
    build_connection_type_options,
    build_default_site_editor,
    build_framework_type_options_from_descriptors,
    build_project_editor_state,
    build_sync_rule_behavior_options,
    build_sync_rule_filter_type_options,
    build_translation_options,
    no_remote_editor_values,
    translation_option_values,
)
from polyglot_site_translator.services.framework_sync_scope import (
    FrameworkSyncScopeService,
)
from polyglot_site_translator.services.site_registry import SiteRegistryService


class SiteRegistryWorkflowService(Protocol):
    """Subset of site-registry behavior required by workflow presentation adapters.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def get_site(self, site_id: str) -> RegisteredSite:
        """Return a persisted site registry record.

        Args:
            self:
                Value supplied to this callable.
            site_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """

    def detect_framework(self, project_path: str) -> FrameworkDetectionResult:
        """Return framework detection data for a local path.

        Args:
            self:
                Value supplied to this callable.
            project_path:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """

    def test_remote_connection(
        self,
        registration: SiteRegistrationInput,
    ) -> RemoteConnectionTestResult:
        """Test a remote connection from site registration input.

        Args:
            self:
                Value supplied to this callable.
            registration:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """


class ProjectSyncWorkflowService(Protocol):
    """Sync orchestration contract consumed by workflow presentation adapters.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def sync_remote_to_local(
        self,
        site: RegisteredSite,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
    ) -> SyncResult:
        """Synchronize the remote project into the local workspace.

        Args:
            self:
                Value supplied to this callable.
            site:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """

    def sync_local_to_remote(
        self,
        site: RegisteredSite,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
    ) -> SyncResult:
        """Synchronize the local workspace into the remote project.

        Args:
            self:
                Value supplied to this callable.
            site:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """


class POProcessingWorkflowService(Protocol):
    """PO processing contract consumed by workflow presentation adapters.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def process_site(
        self,
        site: RegisteredSite,
        cache_settings: POProcessingCacheSettings | None = None,
        progress_callback: Callable[[POProcessingProgress], None] | None = None,
    ) -> POProcessingResult:
        """Run PO processing for a site workspace.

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
                Structured value returned by this callable.
        """


class SourceAuditWorkflowService(Protocol):
    """Source-audit workflow behavior consumed by presentation adapters.

    Attributes:
        None:
            This protocol declares behavior only.
    """

    def audit_site(
        self,
        site: RegisteredSite,
        progress_callback: Callable[[SourceAuditProgress], None] | None = None,
    ) -> SourceAuditResult:
        """Run a dry-run source audit for one registered site.

        Args:
            self:
                Source-audit workflow service.
            site:
                Registered site whose local workspace should be scanned.
            progress_callback:
                Optional observer receiving source-discovery and file progress.

        Returns:
            SourceAuditResult:
                Dry-run source-audit result ready for presentation mapping.
        """


class SourceCatalogGenerationWorkflowService(Protocol):
    """Source-catalog generation behavior consumed by presentation adapters.

    Attributes:
        None:
            This protocol declares behavior only.
    """

    def generate_missing_entries(
        self,
        site: RegisteredSite,
        cache_settings: POProcessingCacheSettings | None = None,
        destination_settings: POCatalogDestinationSettings | None = None,
        progress_callback: Callable[[SourceAuditProgress], None] | None = None,
    ) -> SourceCatalogGenerationResult:
        """Apply source-audit findings to project PO catalogs.

        Args:
            self:
                Workflow implementation.
            site:
                Registered site receiving generated PO entries.
            cache_settings:
                Effective translation-cache settings for optional translation.
            destination_settings:
                Effective global and framework PO destination defaults.
            progress_callback:
                Optional observer receiving source-audit preflight progress.

        Returns:
            SourceCatalogGenerationResult:
                Typed generation result for summary rendering.
        """


@dataclass(frozen=True)
class SourceAuditWorkflowDependencies:
    """Group source-audit preview and generation workflow dependencies.

    Attributes:
        audit_service:
            Read-only source-audit workflow service.
        catalog_generation_service:
            Side-effecting PO catalog generation workflow service.
    """

    audit_service: SourceAuditWorkflowService | None = None
    catalog_generation_service: SourceCatalogGenerationWorkflowService | None = None


class SiteRegistryPresentationCatalogService(ProjectCatalogService):
    """Expose real site registry records as project summary/detail view models.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(self, service: SiteRegistryService) -> None:
        """Bind the presentation catalog adapter to the real registry service.

        Args:
            self:
                Value supplied to this callable.
            service:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._service = service

    def list_projects(self) -> list[ProjectSummaryViewModel]:
        """Return project summaries backed by SQLite.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ControlledServiceError:
                Raised when this callable hits the corresponding error path.
        """
        try:
            sites = self._service.list_sites()
        except (
            SiteRegistryConfigurationError,
            SiteRegistryPersistenceError,
        ) as error:
            raise ControlledServiceError(str(error)) from error
        return [_build_project_summary(site) for site in sites]

    def get_project_detail(self, project_id: str) -> ProjectDetailViewModel:
        """Return project detail information backed by SQLite.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ControlledServiceError:
                Raised when this callable hits the corresponding error path.
        """
        try:
            site = self._service.get_site(project_id)
            detection_result = self._service.detect_framework(site.local_path)
        except (
            SiteRegistryNotFoundError,
            SiteRegistryPersistenceError,
            SiteRegistryConfigurationError,
            FrameworkDetectionError,
        ) as error:
            raise ControlledServiceError(str(error)) from error
        return _build_project_detail(site, detection_result)


class SiteRegistryPresentationManagementService(ProjectRegistryManagementService):
    """Expose create and update site registry workflows to the UI.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(
        self,
        *,
        service: SiteRegistryService,
        settings_service: TomlSettingsService,
        framework_sync_scope_service: FrameworkSyncScopeService | None = None,
    ) -> None:
        """Store registry, settings, and sync-scope services used by editor workflows.

        Args:
            self:
                Value supplied to this callable.
            service:
                Value supplied to this callable.
            settings_service:
                Value supplied to this callable.
            framework_sync_scope_service:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._service = service
        self._settings_service = settings_service
        self._framework_sync_scope_service = framework_sync_scope_service

    def build_create_project_editor(self) -> ProjectEditorStateViewModel:
        """Return the initial create-project editor state.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        settings_state = self._load_settings_state()
        editor = replace(
            build_default_site_editor(
                default_locale=settings_state.app_settings.default_project_locale,
                translation_options=build_translation_options(
                    compile_mo=settings_state.app_settings.default_compile_mo,
                    use_external_translator=(
                        settings_state.app_settings.default_use_external_translator
                    ),
                    use_translation_cache=(
                        settings_state.app_settings.default_use_translation_cache
                    ),
                    only_fuzzy=settings_state.app_settings.default_only_fuzzy,
                    dry_run=settings_state.app_settings.default_dry_run,
                    stats_only=settings_state.app_settings.default_stats_only,
                    report_inconsistencies=(
                        settings_state.app_settings.default_report_inconsistencies
                    ),
                    scan_source_strings=(
                        settings_state.app_settings.default_scan_source_strings
                    ),
                    generate_source_entries=(
                        settings_state.app_settings.default_generate_source_entries
                    ),
                ),
            ),
            local_path=str(self._default_workspace_root() / "site"),
        )
        return _build_editor_state(
            service=self._service,
            framework_sync_scope_service=self._framework_sync_scope_service,
            mode="create",
            editor=editor,
            status="editing",
            status_message="Provide the project metadata to register a new site.",
            connection_test_result=None,
        )

    def build_edit_project_editor(self, project_id: str) -> ProjectEditorStateViewModel:
        """Return the initial edit-project editor state.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ControlledServiceError:
                Raised when this callable hits the corresponding error path.
        """
        try:
            site = self._service.get_site(project_id)
        except (
            SiteRegistryNotFoundError,
            SiteRegistryPersistenceError,
            SiteRegistryConfigurationError,
            SyncConfigurationError,
            SyncScopePersistenceError,
        ) as error:
            raise ControlledServiceError(str(error)) from error
        return _build_editor_state(
            service=self._service,
            framework_sync_scope_service=self._framework_sync_scope_service,
            mode="edit",
            editor=_build_site_editor(site),
            status="editing",
            status_message="Update the persisted site registry record.",
            connection_test_result=None,
        )

    def create_project(self, editor: SiteEditorViewModel) -> ProjectDetailViewModel:
        """Create a site registry record from the editor state.

        Args:
            self:
                Value supplied to this callable.
            editor:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ControlledServiceError:
                Raised when this callable hits the corresponding error path.
        """
        try:
            site = self._service.create_site(_build_service_payload(editor))
            detection_result = self._service.detect_framework(site.local_path)
        except (
            ValueError,
            FrameworkDetectionError,
            SiteRegistryValidationError,
            SiteRegistryConflictError,
            SiteRegistryConfigurationError,
            SiteRegistryPersistenceError,
        ) as error:
            raise ControlledServiceError(str(error)) from error
        return _build_project_detail(site, detection_result)

    def update_project(
        self,
        project_id: str,
        editor: SiteEditorViewModel,
    ) -> ProjectDetailViewModel:
        """Update a site registry record from the editor state.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.
            editor:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ControlledServiceError:
                Raised when this callable hits the corresponding error path.
        """
        try:
            site = self._service.update_site(
                site_id=project_id,
                registration=_build_service_payload(editor),
            )
            detection_result = self._service.detect_framework(site.local_path)
        except (
            ValueError,
            FrameworkDetectionError,
            SiteRegistryValidationError,
            SiteRegistryConflictError,
            SiteRegistryNotFoundError,
            SiteRegistryConfigurationError,
            SiteRegistryPersistenceError,
        ) as error:
            raise ControlledServiceError(str(error)) from error
        return _build_project_detail(site, detection_result)

    def delete_project(self, project_id: str) -> None:
        """Delete a persisted project registry record.

        Args:
            self:
                Presentation management adapter.
            project_id:
                Persisted site/project identifier selected by the operator.

        Returns:
            None:
                The backing site registry no longer contains the project.

        Raises:
            ControlledServiceError:
                Raised when persistence or lookup errors occur.
        """
        try:
            self._service.delete_site(project_id)
        except (
            SiteRegistryNotFoundError,
            SiteRegistryConfigurationError,
            SiteRegistryPersistenceError,
        ) as error:
            raise ControlledServiceError(str(error)) from error

    def test_remote_connection(
        self,
        editor: SiteEditorViewModel,
    ) -> RemoteConnectionTestResultViewModel:
        """Test the current remote connection draft from the editor.

        Args:
            self:
                Value supplied to this callable.
            editor:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ControlledServiceError:
                Raised when this callable hits the corresponding error path.
        """
        try:
            result = self._service.test_remote_connection(
                _build_service_payload(editor)
            )
        except (
            ValueError,
            SiteRegistryValidationError,
            SiteRegistryConfigurationError,
            SiteRegistryPersistenceError,
        ) as error:
            raise ControlledServiceError(str(error)) from error
        return RemoteConnectionTestResultViewModel(
            success=result.success,
            message=result.message,
            error_code=result.error_code,
        )

    def preview_project_editor(
        self,
        editor: SiteEditorViewModel,
        *,
        mode: str,
    ) -> ProjectEditorStateViewModel:
        """Rebuild the editor state for the current draft without persisting changes.

        Args:
            self:
                Value supplied to this callable.
            editor:
                Value supplied to this callable.
            mode:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ControlledServiceError:
                Raised when this callable hits the corresponding error path.
        """
        try:
            return _build_editor_state(
                service=self._service,
                framework_sync_scope_service=self._framework_sync_scope_service,
                mode=mode,
                editor=editor,
                status="editing",
                status_message="Project editor draft updated.",
                connection_test_result=None,
            )
        except (
            ValueError,
            SyncConfigurationError,
            SyncScopePersistenceError,
        ) as error:
            raise ControlledServiceError(str(error)) from error

    def _default_workspace_root(self) -> Path:
        """Handle default workspace root.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ControlledServiceError:
                Raised when this callable hits the corresponding error path.
        """
        settings_state = self._load_settings_state()
        try:
            location = resolve_sqlite_database_location(settings_state.app_settings)
        except (
            SiteRegistryConfigurationError,
            SiteRegistryPersistenceError,
        ) as error:
            raise ControlledServiceError(str(error)) from error
        return location.directory

    def _load_settings_state(self) -> SettingsStateViewModel:
        """Load settings state.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ControlledServiceError:
                Raised when this callable hits the corresponding error path.
        """
        try:
            return self._settings_service.load_settings()
        except (
            ControlledServiceError,
            SiteRegistryConfigurationError,
            SiteRegistryPersistenceError,
        ) as error:
            raise ControlledServiceError(str(error)) from error


class SiteRegistryPresentationWorkflowService(ProjectWorkflowService):
    """Expose runtime workflow previews backed by persisted project context.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(
        self,
        *,
        service: SiteRegistryWorkflowService,
        project_sync_service: ProjectSyncWorkflowService,
        po_processing_service: POProcessingWorkflowService | None = None,
        source_audit_workflows: SourceAuditWorkflowDependencies | None = None,
        settings_service: TomlSettingsService | None = None,
    ) -> None:
        """Store the workflow services required by sync, audit, and translation actions.

        Args:
            self:
                Value supplied to this callable.
            service:
                Value supplied to this callable.
            project_sync_service:
                Value supplied to this callable.
            po_processing_service:
                Value supplied to this callable.
            source_audit_workflows:
                Read-only and mutating source-audit workflow dependencies.
            settings_service:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._service = service
        self._project_sync_service = project_sync_service
        self._po_processing_service = po_processing_service
        audit_workflows = source_audit_workflows or SourceAuditWorkflowDependencies()
        self._source_audit_service = audit_workflows.audit_service
        self._source_catalog_generation_service = (
            audit_workflows.catalog_generation_service
        )
        self._settings_service = settings_service

    def start_sync(
        self,
        project_id: str,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
    ) -> SyncStatusViewModel:
        """Run remote-to-local sync for the selected project.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ControlledServiceError:
                Raised when this callable hits the corresponding error path.
        """
        try:
            site = self._service.get_site(project_id)
        except (
            SiteRegistryNotFoundError,
            SiteRegistryPersistenceError,
            SiteRegistryConfigurationError,
            SyncConfigurationError,
            SyncScopePersistenceError,
        ) as error:
            raise ControlledServiceError(str(error)) from error
        result = self._project_sync_service.sync_remote_to_local(
            site,
            progress_callback=progress_callback,
        )
        return _build_sync_status(result)

    def start_sync_to_remote(
        self,
        project_id: str,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
    ) -> SyncStatusViewModel:
        """Run local-to-remote sync for the selected project.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ControlledServiceError:
                Raised when this callable hits the corresponding error path.
        """
        try:
            site = self._service.get_site(project_id)
        except (
            SiteRegistryNotFoundError,
            SiteRegistryPersistenceError,
            SiteRegistryConfigurationError,
            SyncConfigurationError,
            SyncScopePersistenceError,
        ) as error:
            raise ControlledServiceError(str(error)) from error
        result = self._project_sync_service.sync_local_to_remote(
            site,
            progress_callback=progress_callback,
        )
        return _build_sync_status(result)

    def trust_remote_host_key(
        self, project_id: str
    ) -> RemoteConnectionTestResultViewModel:
        """Trust a selected project's SSH host key after explicit UI confirmation.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            AssertionError:
                Raised when this callable hits the corresponding error path.
            ControlledServiceError:
                Raised when this callable hits the corresponding error path.
        """
        try:
            site = self._service.get_site(project_id)
            _require_remote_connection_for_host_key_trust(site)
            remote_connection = site.remote_connection
            if remote_connection is None:
                msg = "Remote connection unexpectedly missing after validation."
                raise AssertionError(msg)
            result = self._service.test_remote_connection(
                SiteRegistrationInput(
                    name=site.name,
                    framework_type=site.framework_type,
                    local_path=site.local_path,
                    default_locale=site.default_locale,
                    remote_connection=RemoteConnectionConfigInput(
                        connection_type=remote_connection.connection_type,
                        host=remote_connection.host,
                        port=remote_connection.port,
                        username=remote_connection.username,
                        password=remote_connection.password,
                        remote_path=remote_connection.remote_path,
                        flags=replace(remote_connection.flags, verify_host=False),
                    ),
                    is_active=site.is_active,
                )
            )
        except (
            ValueError,
            SiteRegistryValidationError,
            SiteRegistryNotFoundError,
            SiteRegistryPersistenceError,
            SiteRegistryConfigurationError,
        ) as error:
            raise ControlledServiceError(str(error)) from error
        return RemoteConnectionTestResultViewModel(
            success=result.success,
            message=result.message,
            error_code=result.error_code,
        )

    def start_audit(self, project_id: str) -> AuditSummaryViewModel:
        """Return a framework-aware audit preview for the selected project.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ControlledServiceError:
                Raised when this callable hits the corresponding error path.
        """
        try:
            site = self._service.get_site(project_id)
            detection_result = self._service.detect_framework(site.local_path)
        except (
            SiteRegistryNotFoundError,
            SiteRegistryPersistenceError,
            SiteRegistryConfigurationError,
            FrameworkDetectionError,
        ) as error:
            raise ControlledServiceError(str(error)) from error
        source_audit_service = self._source_audit_service
        if source_audit_service is None:
            return _build_framework_audit_preview(detection_result)
        if not detection_result.matched:
            return self._build_unmatched_source_audit_or_preview(
                site=site,
                detection_result=detection_result,
                source_audit_service=source_audit_service,
            )
        audit_site = _site_with_framework(site, detection_result.framework_type)
        try:
            result = source_audit_service.audit_site(audit_site)
        except SourceAuditError as error:
            raise ControlledServiceError(str(error)) from error
        return _build_source_audit_summary_view_model(
            result=result,
            detection_result=detection_result,
        )

    @staticmethod
    def _build_unmatched_source_audit_or_preview(
        *,
        site: RegisteredSite,
        detection_result: FrameworkDetectionResult,
        source_audit_service: SourceAuditWorkflowService,
    ) -> AuditSummaryViewModel:
        """Run shared scanners for unmatched projects or return framework preview.

        Args:
            site:
                Registered site whose original framework type is preserved.
            detection_result:
                Unmatched framework detection result.
            source_audit_service:
                Source-audit workflow service already checked by the caller.

        Returns:
            AuditSummaryViewModel:
                Source-audit summary when shared scanners find issues,
                otherwise the legacy no-framework preview.

        Raises:
            ControlledServiceError:
                Raised when the source-audit service cannot complete.
        """
        try:
            result = source_audit_service.audit_site(site)
        except SourceAuditError as error:
            raise ControlledServiceError(str(error)) from error
        if result.summary.total_findings == 0:
            return _build_framework_audit_preview(detection_result)
        return _build_source_audit_summary_view_model(
            result=result,
            detection_result=detection_result,
        )

    def start_po_processing(
        self,
        project_id: str,
        request: TranslationWorkflowRequestViewModel | None = None,
        progress_callback: Callable[[POProcessingProgress], None] | None = None,
    ) -> POProcessingSummaryViewModel:
        """Run PO processing and return a typed workflow summary.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.
            request:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ControlledServiceError:
                Raised when this callable hits the corresponding error path.
        """
        try:
            site = self._service.get_site(project_id)
        except (
            SiteRegistryNotFoundError,
            SiteRegistryPersistenceError,
            SiteRegistryConfigurationError,
        ) as error:
            raise ControlledServiceError(str(error)) from error
        if self._po_processing_service is None:
            return POProcessingSummaryViewModel(
                status="completed",
                processed_families=0,
                progress_current=0,
                progress_total=0,
                progress_is_indeterminate=False,
                summary=(
                    "PO processing service is not configured in this runtime. "
                    "Families processed: 0 | Synchronized entries: 0 | "
                    "Translated entries: 0 | Failed entries: 0 | Compiled MO files: 0"
                ),
                current_file=None,
                current_entry=None,
            )
        processing_site = _site_with_translation_request(site, request)
        cache_settings = self._build_po_processing_cache_settings(processing_site)
        source_preflight_summary = self._run_source_catalog_preflight(
            processing_site,
            cache_settings=cache_settings,
            progress_callback=progress_callback,
        )
        try:
            result = self._po_processing_service.process_site(
                processing_site,
                cache_settings=cache_settings,
                progress_callback=progress_callback,
            )
        except POProcessingError as error:
            raise ControlledServiceError(str(error)) from error
        summary_lines = [
            f"Files found: {result.files_found}",
            f"Families found: {result.families_found}",
            f"Families processed: {result.families_processed}",
            f"PO files discovered: {result.files_discovered}",
            f"Total entries: {result.entries_total}",
            f"Missing entries: {result.entries_missing}",
            f"Fuzzy entries: {result.entries_fuzzy}",
            f"Completed from initial sync: {result.entries_completed_from_sync}",
            f"Reused from other variant: {result.entries_reused_from_other_variant}",
            f"Synchronized entries: {result.entries_synchronized}",
            f"Translated entries: {result.entries_translated}",
            f"Translated from cache: {result.entries_translated_from_cache}",
            f"Translated via provider: {result.entries_translated_from_provider}",
            f"Skipped by sync-only: {result.entries_skipped_sync_only}",
            f"Failed entries: {result.entries_failed}",
            f"Written PO files: {result.files_written}",
            f"Compiled MO files: {result.mo_files_compiled}",
            f"Translation cache: {'enabled' if result.cache_enabled else 'disabled'}",
            f"Translation cache path: {cache_settings.cache_path}",
            f"Only fuzzy: {'enabled' if processing_site.only_fuzzy else 'disabled'}",
            f"Dry-run: {'enabled' if processing_site.dry_run else 'disabled'}",
            f"Stats only: {'enabled' if processing_site.stats_only else 'disabled'}",
            "Report inconsistencies: "
            f"{'enabled' if processing_site.report_inconsistencies else 'disabled'}",
            "Scan source strings: "
            f"{'enabled' if processing_site.scan_source_strings else 'disabled'}",
            "Generate source entries: "
            f"{'enabled' if processing_site.generate_source_entries else 'disabled'}",
        ]
        summary_lines.extend(source_preflight_summary)
        if processing_site.report_inconsistencies:
            summary_lines.append(
                f"Translation inconsistencies: {result.variant_inconsistencies_found}"
            )
            summary_lines.append(
                f"Variant differences found: {result.variant_differences_found}"
            )
        if result.variant_differences_found > 0:
            summary_lines.append("Variant difference details:")
            summary_lines.extend(result.variant_inconsistency_details)
        if result.failures:
            summary_lines.extend(
                [
                    "Failed items:",
                    *[
                        (
                            f"- {failure.relative_path} | locale {failure.locale} | "
                            f"msgid '{failure.msgid}' | {failure.error_message}"
                        )
                        for failure in result.failures
                    ],
                ]
            )
        if result.compilation_failures:
            summary_lines.extend(
                [
                    "Failed MO files:",
                    *[
                        (
                            f"- {failure.relative_path} | locale {failure.locale} | "
                            f"mo '{failure.mo_path}' | {failure.error_message}"
                        )
                        for failure in result.compilation_failures
                    ],
                ]
            )
        return POProcessingSummaryViewModel(
            status=(
                "completed_with_errors"
                if result.entries_failed > 0 or result.compilation_failures
                else "completed"
            ),
            processed_families=result.families_processed,
            progress_current=result.entries_synchronized + result.entries_translated,
            progress_total=result.entries_pending,
            progress_is_indeterminate=False,
            summary="\n".join(summary_lines),
            current_file=None,
            current_entry=None,
        )

    def _run_source_catalog_preflight(
        self,
        site: RegisteredSite,
        *,
        cache_settings: POProcessingCacheSettings,
        progress_callback: Callable[[POProcessingProgress], None] | None,
    ) -> list[str]:
        """Run optional read-only or mutating source preflight before translation.

        Args:
            self:
                Workflow adapter holding source-generation dependencies.
            site:
                Effective translation site including per-run overrides.
            cache_settings:
                Shared cache settings retained for the generation contract.
            progress_callback:
                Optional translation observer receiving source-scan snapshots.

        Returns:
            list[str]:
                Operator-facing source-preflight summary lines.

        Raises:
            ControlledServiceError:
                Raised when an enabled source preflight is unavailable or fails.
        """
        if site.generate_source_entries and not site.scan_source_strings:
            msg = "Source PO entry generation requires source scanning."
            raise ControlledServiceError(msg)
        if not site.scan_source_strings:
            return []
        if not site.generate_source_entries:
            audit_service = self._source_audit_service
            if audit_service is None:
                msg = "Source audit is unavailable."
                raise ControlledServiceError(msg)
            try:
                audit_result = audit_service.audit_site(
                    site,
                    progress_callback=_source_audit_progress_adapter(progress_callback),
                )
            except SourceAuditError as error:
                raise ControlledServiceError(str(error)) from error
            return [
                f"Source scan findings: {audit_result.summary.total_findings}",
                "Generate source entries: disabled",
            ]
        generation_service = self._source_catalog_generation_service
        if generation_service is None:
            msg = "Source catalog generation is unavailable."
            raise ControlledServiceError(msg)
        try:
            generation_result = generation_service.generate_missing_entries(
                _site_for_source_catalog_preflight(site),
                cache_settings=cache_settings,
                destination_settings=self._build_catalog_destination_settings(),
                progress_callback=_source_audit_progress_adapter(progress_callback),
            )
        except SourceAuditError as error:
            raise ControlledServiceError(str(error)) from error
        return _build_source_catalog_preflight_summary(generation_result)

    def generate_source_audit_entries(
        self,
        project_id: str,
        request: TranslationWorkflowRequestViewModel | None = None,
    ) -> AuditSummaryViewModel:
        """Generate missing PO entries from the selected project's source audit.

        Args:
            self:
                Workflow presentation adapter.
            project_id:
                Persisted project identifier.
            request:
                Optional per-run translation option overrides.

        Returns:
            AuditSummaryViewModel:
                UI-facing generation summary.

        Raises:
            ControlledServiceError:
                Raised when lookup or generation cannot start.
        """
        if self._source_catalog_generation_service is None:
            msg = "Source catalog generation is unavailable."
            raise ControlledServiceError(msg)
        try:
            site = self._service.get_site(project_id)
            detection_result = self._service.detect_framework(site.local_path)
        except (
            SiteRegistryNotFoundError,
            SiteRegistryPersistenceError,
            SiteRegistryConfigurationError,
            FrameworkDetectionError,
        ) as error:
            raise ControlledServiceError(str(error)) from error
        generation_site = (
            _site_with_framework(site, detection_result.framework_type)
            if detection_result.matched
            else site
        )
        generation_site = _site_with_translation_request(generation_site, request)
        cache_settings = self._build_po_processing_cache_settings(generation_site)
        destination_settings = self._build_catalog_destination_settings()
        try:
            result = self._source_catalog_generation_service.generate_missing_entries(
                generation_site,
                cache_settings=cache_settings,
                destination_settings=destination_settings,
            )
        except SourceAuditError as error:
            raise ControlledServiceError(str(error)) from error
        return _build_source_catalog_generation_summary_view_model(result)

    def _build_po_processing_cache_settings(
        self,
        site: RegisteredSite,
    ) -> POProcessingCacheSettings:
        """Build po processing cache settings.

        Args:
            self:
                Value supplied to this callable.
            site:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            ControlledServiceError:
                Raised when this callable hits the corresponding error path.
        """
        if self._settings_service is None:
            return POProcessingCacheSettings(
                enabled=site.use_translation_cache,
                cache_path=str(Path(site.local_path) / ".po_translation_cache"),
            )
        try:
            settings_state = self._settings_service.load_settings()
        except ControlledServiceError as error:
            raise ControlledServiceError(str(error)) from error
        return POProcessingCacheSettings(
            enabled=site.use_translation_cache,
            cache_path=settings_state.app_settings.translation_cache_path,
        )

    def _build_catalog_destination_settings(self) -> POCatalogDestinationSettings:
        """Return configured global and framework PO destination defaults.

        Returns:
            POCatalogDestinationSettings:
                Explicit defaults loaded from settings or an empty policy set.

        Raises:
            ControlledServiceError:
                Raised when persisted settings cannot be loaded.
        """
        if self._settings_service is None:
            return POCatalogDestinationSettings()
        try:
            settings_state = self._settings_service.load_settings()
        except ControlledServiceError as error:
            raise ControlledServiceError(str(error)) from error
        return settings_state.app_settings.source_catalog_destination_settings


def _build_framework_audit_preview(
    detection_result: FrameworkDetectionResult,
) -> AuditSummaryViewModel:
    """Build the legacy framework-detection audit preview.

    Args:
        detection_result:
            Framework-detection outcome for the selected project.

    Returns:
        AuditSummaryViewModel:
            Completed preview summary when source audit is unavailable or no
            supported framework was detected.
    """
    if detection_result.matched:
        return AuditSummaryViewModel(
            status="completed",
            findings_count=len(detection_result.evidence),
            findings_summary="; ".join(detection_result.evidence),
        )
    warning_text = "; ".join(detection_result.warnings)
    if not warning_text:
        warning_text = "No supported framework markers were detected."
    return AuditSummaryViewModel(
        status="completed",
        findings_count=0,
        findings_summary=(
            f"No supported framework was detected for this project. {warning_text}"
        ),
    )


def _site_with_framework(site: RegisteredSite, framework_type: str) -> RegisteredSite:
    """Return a site copy with a resolved framework type.

    Args:
        site:
            Persisted site aggregate.
        framework_type:
            Framework type resolved by detection.

    Returns:
        RegisteredSite:
            Site copy used for framework-specific source scanner selection.
    """
    return replace(
        site,
        project=replace(
            site.project,
            framework_type=framework_type,
        ),
    )


def _site_with_translation_request(
    site: RegisteredSite,
    request: TranslationWorkflowRequestViewModel | None,
) -> RegisteredSite:
    """Apply optional per-run translation options to one registered site.

    Args:
        site:
            Persisted site aggregate with project-level translation settings.
        request:
            Optional execution override from a presentation workflow.

    Returns:
        RegisteredSite:
            Site copy with effective run settings, or the original site.
    """
    if request is None:
        return site
    return replace(
        site,
        project=replace(
            site.project,
            default_locale=request.locales,
            compile_mo=request.options.compile_mo,
            use_external_translator=request.options.use_external_translator,
            use_translation_cache=request.options.use_translation_cache,
            only_fuzzy=request.options.only_fuzzy,
            dry_run=request.options.dry_run,
            stats_only=request.options.stats_only,
            report_inconsistencies=request.options.report_inconsistencies,
            scan_source_strings=request.options.scan_source_strings,
            generate_source_entries=request.options.generate_source_entries,
        ),
    )


def _site_for_source_catalog_preflight(site: RegisteredSite) -> RegisteredSite:
    """Disable duplicate side effects while generating source entries.

    Args:
        site:
            Effective translation site whose source strings should be scanned.

    Returns:
        RegisteredSite:
            Site copy that writes missing entries but leaves translation and MO
            compilation to the regular PO workflow.
    """
    return replace(
        site,
        project=replace(
            site.project,
            compile_mo=False,
            use_external_translator=False,
            use_translation_cache=False,
        ),
    )


def _build_source_catalog_preflight_summary(
    result: SourceCatalogGenerationResult,
) -> list[str]:
    """Return translation-summary lines for one source-generation preflight.

    Args:
        result:
            Typed source-catalog generation result.

    Returns:
        list[str]:
            Operator-facing source-scan metrics appended to translation output.
    """
    return [
        "Generate source entries: enabled",
        f"Source scan findings: {result.audit.summary.total_findings}",
        f"Source PO entries generated: {result.generated_entries}",
        f"Source PO entries planned: {result.planned_entries}",
        f"Source generation failures: {len(result.failures)}",
    ]


def _build_source_audit_summary_view_model(
    *,
    result: SourceAuditResult,
    detection_result: FrameworkDetectionResult,
) -> AuditSummaryViewModel:
    """Map a source-audit result into the existing audit panel view model.

    Args:
        result:
            Dry-run source-audit result.
        detection_result:
            Framework detection result used to select scanner strategy.

    Returns:
        AuditSummaryViewModel:
            UI-facing audit summary with no parsing logic in the Kivy layer.
    """
    summary_lines = [
        f"Source audit dry-run: {'enabled' if result.dry_run else 'disabled'}",
        f"Framework: {detection_result.framework_type}",
        f"Scanner origins: {_format_scanner_origins(result)}",
        f"Candidates detected: {result.summary.total_candidates}",
        f"Hardcoded strings: {result.summary.hardcoded_strings}",
        f"Missing PO entries: {result.summary.missing_po_entries}",
    ]
    if detection_result.evidence:
        framework_evidence = "; ".join(detection_result.evidence)
        summary_lines.append(f"Framework evidence: {framework_evidence}")
    if result.findings:
        summary_lines.append("Findings:")
        summary_lines.extend(_format_source_findings(result))
    return AuditSummaryViewModel(
        status="completed",
        findings_count=result.summary.total_findings,
        findings_summary="\n".join(summary_lines),
    )


def _build_source_catalog_generation_summary_view_model(
    result: SourceCatalogGenerationResult,
) -> AuditSummaryViewModel:
    """Map catalog generation results into the existing audit panel model.

    Args:
        result:
            Typed shared and framework-specific generation outcome.

    Returns:
        AuditSummaryViewModel:
            UI-facing generation summary without parsing or persistence logic.
    """
    summary_lines = [
        f"Source catalog dry-run: {'enabled' if result.dry_run else 'disabled'}",
        f"Source catalog stats only: {'enabled' if result.stats_only else 'disabled'}",
        f"Planned entries: {result.planned_entries}",
        f"Generated entries: {result.generated_entries}",
        f"Skipped entries: {result.skipped_entries}",
        f"Failed entries: {result.failed_entries}",
        f"Translated entries: {result.translated_entries}",
        f"Translated from cache: {result.entries_translated_from_cache}",
        f"Translated via provider: {result.entries_translated_from_provider}",
        f"Written PO files: {result.files_written}",
        f"Compiled MO files: {result.mo_files_compiled}",
    ]
    if result.command_results:
        summary_lines.append(f"makemessages commands: {len(result.command_results)}")
        summary_lines.extend(
            (
                f"- {command.locale} | {command.domain} | "
                f"{'completed' if command.succeeded else 'failed'} | "
                f"{command.detail}"
            )
            for command in result.command_results
        )
    if result.catalog_destinations:
        summary_lines.append("Catalog destinations:")
        summary_lines.extend(
            (
                f"- Catalog destination: {destination.relative_path} | "
                f"{destination.source.value} | "
                f"{'create' if destination.create_required else 'existing'}"
            )
            for destination in result.catalog_destinations
        )
    if result.failures:
        summary_lines.append("Generation failures:")
        summary_lines.extend(
            (f"- {failure.stage} | {failure.target} | {failure.error_message}")
            for failure in result.failures
        )
    if result.compilation_failures:
        summary_lines.append("MO compilation failures:")
        summary_lines.extend(
            (f"- {failure.relative_path} | {failure.locale} | {failure.error_message}")
            for failure in result.compilation_failures
        )
    if result.translation_failures:
        summary_lines.append("Translation failures:")
        summary_lines.extend(
            (
                f"- {failure.relative_path} | locale {failure.locale} | "
                f"msgid '{failure.msgid}' | {failure.error_message}"
            )
            for failure in result.translation_failures
        )
    failed_items = result.failed_entries + len(result.compilation_failures)
    return AuditSummaryViewModel(
        status="completed_with_errors" if failed_items else "completed",
        findings_count=failed_items,
        findings_summary="\n".join(summary_lines),
    )


def _format_scanner_origins(result: SourceAuditResult) -> str:
    """Return scanner framework keys included in a source-audit result.

    Args:
        result:
            Dry-run source-audit result.

    Returns:
        str:
            Comma-separated scanner framework keys, or ``none`` when empty.
    """
    origins = [item.key for item in result.summary.by_framework]
    if not origins:
        return "none"
    return ", ".join(origins)


def _format_source_findings(result: SourceAuditResult) -> list[str]:
    """Format source-audit findings as concise summary lines.

    Args:
        result:
            Dry-run source-audit result.

    Returns:
        list[str]:
            Human-readable finding lines with path, line, kind, and message.
    """
    return [
        (
            f"- {finding.candidate.location.relative_path}:"
            f"{finding.candidate.location.line} | "
            f"{finding.candidate.framework} | {finding.kind.value} | "
            f"{finding.message}"
        )
        for finding in result.findings
    ]


def _build_editor_state(  # noqa: PLR0913
    *,
    service: SiteRegistryService,
    framework_sync_scope_service: FrameworkSyncScopeService | None,
    mode: str,
    editor: SiteEditorViewModel,
    status: str,
    status_message: str | None,
    connection_test_result: RemoteConnectionTestResultViewModel | None,
) -> ProjectEditorStateViewModel:
    """Build editor state.

    Args:
        service:
            Value supplied to this callable.
        framework_sync_scope_service:
            Value supplied to this callable.
        mode:
            Value supplied to this callable.
        editor:
            Value supplied to this callable.
        status:
            Value supplied to this callable.
        status_message:
            Value supplied to this callable.
        connection_test_result:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    resolved_scope = _resolve_editor_sync_scope(
        framework_sync_scope_service=framework_sync_scope_service,
        editor=editor,
    )
    editor_with_scope = _apply_resolved_scope_to_editor(editor, resolved_scope)
    return build_project_editor_state(
        mode=mode,
        editor=editor_with_scope,
        framework_options=build_framework_type_options_from_descriptors(
            service.list_supported_frameworks()
        ),
        connection_type_options=build_connection_type_options(
            descriptors=service.list_supported_connection_types()
        ),
        sync_rule_filter_type_options=build_sync_rule_filter_type_options(),
        sync_rule_behavior_options=build_sync_rule_behavior_options(),
        connection_test_enabled=service.can_test_remote_connection(
            _build_service_payload(editor_with_scope)
        ),
        connection_test_result=connection_test_result,
        sync_scope_status=resolved_scope.status.value,
        sync_scope_message=resolved_scope.message,
        status=status,
        status_message=status_message,
    )


def _require_remote_connection_for_host_key_trust(site: RegisteredSite) -> None:
    """Validate and return remote connection for host key trust.

    Args:
        site:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        SiteRegistryValidationError:
            Raised when this callable hits the corresponding error path.
    """
    if site.remote_connection is not None:
        return
    msg = "Remote host-key trust requires a configured remote connection."
    raise SiteRegistryValidationError(msg)


def _build_service_payload(editor: SiteEditorViewModel) -> SiteRegistrationInput:
    """Build service payload.

    Args:
        editor:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    remote_connection: RemoteConnectionConfigInput | None = None
    if editor.connection_type != NO_REMOTE_CONNECTION_VALUE:
        remote_connection = RemoteConnectionConfigInput(
            connection_type=editor.connection_type,
            host=editor.remote_host,
            port=int(editor.remote_port),
            username=editor.remote_username,
            password=editor.remote_password,
            remote_path=editor.remote_path,
            flags=RemoteConnectionFlags(
                verify_host=editor.remote_verify_host,
                use_adapter_sync_filters=editor.use_adapter_sync_filters,
                sync_rule_overrides=_build_project_rule_overrides(
                    editor.sync_rule_items
                ),
            ),
        )
    return SiteRegistrationInput(
        name=editor.name,
        framework_type=editor.framework_type,
        local_path=editor.local_path,
        default_locale=editor.default_locale,
        **translation_option_values(editor.translation_options),
        remote_connection=remote_connection,
        is_active=editor.is_active,
        catalog_destination_override=editor.catalog_destination_override,
    )


def _build_project_summary(site: RegisteredSite) -> ProjectSummaryViewModel:
    """Build project summary.

    Args:
        site:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return ProjectSummaryViewModel(
        id=site.id,
        name=site.name,
        framework=_format_framework_name(site.framework_type),
        local_path=site.local_path,
        status="Active" if site.is_active else "Inactive",
    )


def _build_project_detail(
    site: RegisteredSite,
    detection_result: FrameworkDetectionResult | None = None,
) -> ProjectDetailViewModel:
    """Build project detail.

    Args:
        site:
            Value supplied to this callable.
        detection_result:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return ProjectDetailViewModel(
        project=_build_project_summary(site),
        default_locale=site.default_locale,
        compile_mo=site.compile_mo,
        use_external_translator=site.use_external_translator,
        use_translation_cache=site.use_translation_cache,
        only_fuzzy=site.only_fuzzy,
        dry_run=site.dry_run,
        stats_only=site.stats_only,
        report_inconsistencies=site.report_inconsistencies,
        scan_source_strings=site.scan_source_strings,
        generate_source_entries=site.generate_source_entries,
        configuration_summary=_build_configuration_summary(site),
        metadata_summary=_build_metadata_summary(site, detection_result),
        actions=[],
    )


def _build_site_editor(site: RegisteredSite) -> SiteEditorViewModel:
    """Build site editor.

    Args:
        site:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    remote_connection = site.remote_connection
    if remote_connection is None:
        return SiteEditorViewModel(
            site_id=site.id,
            name=site.name,
            framework_type=site.framework_type,
            local_path=site.local_path,
            default_locale=site.default_locale,
            compile_mo=site.compile_mo,
            use_external_translator=site.use_external_translator,
            use_translation_cache=site.use_translation_cache,
            only_fuzzy=site.only_fuzzy,
            dry_run=site.dry_run,
            stats_only=site.stats_only,
            report_inconsistencies=site.report_inconsistencies,
            scan_source_strings=site.scan_source_strings,
            generate_source_entries=site.generate_source_entries,
            **no_remote_editor_values(),
            is_active=site.is_active,
            remote_verify_host=True,
            use_adapter_sync_filters=False,
            sync_rule_items=(),
            catalog_destination_override=site.catalog_destination_override,
        )
    return SiteEditorViewModel(
        site_id=site.id,
        name=site.name,
        framework_type=site.framework_type,
        local_path=site.local_path,
        default_locale=site.default_locale,
        compile_mo=site.compile_mo,
        use_external_translator=site.use_external_translator,
        use_translation_cache=site.use_translation_cache,
        only_fuzzy=site.only_fuzzy,
        dry_run=site.dry_run,
        stats_only=site.stats_only,
        report_inconsistencies=site.report_inconsistencies,
        scan_source_strings=site.scan_source_strings,
        generate_source_entries=site.generate_source_entries,
        connection_type=remote_connection.connection_type,
        remote_host=remote_connection.host,
        remote_port=str(remote_connection.port),
        remote_username=remote_connection.username,
        remote_password=remote_connection.password,
        remote_path=remote_connection.remote_path,
        is_active=site.is_active,
        remote_verify_host=remote_connection.flags.verify_host,
        use_adapter_sync_filters=remote_connection.flags.use_adapter_sync_filters,
        sync_rule_items=_build_override_editor_items(
            remote_connection.flags.sync_rule_overrides
        ),
        catalog_destination_override=site.catalog_destination_override,
    )


def _format_framework_name(framework_type: str) -> str:
    """Format framework name.

    Args:
        framework_type:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    framework_map = {
        "wordpress": "WordPress",
        "django": "Django",
        "flask": "Flask",
    }
    return framework_map.get(framework_type, framework_type.title())


def _build_configuration_summary(site: RegisteredSite) -> str:
    """Build configuration summary.

    Args:
        site:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    if site.remote_connection is None:
        compile_summary = "enabled" if site.compile_mo else "disabled"
        translator_summary = "enabled" if site.use_external_translator else "disabled"
        cache_summary = "enabled" if site.use_translation_cache else "disabled"
        only_fuzzy_summary = "enabled" if site.only_fuzzy else "disabled"
        dry_run_summary = "enabled" if site.dry_run else "disabled"
        stats_only_summary = "enabled" if site.stats_only else "disabled"
        inconsistency_summary = "enabled" if site.report_inconsistencies else "disabled"
        source_scan_summary = "enabled" if site.scan_source_strings else "disabled"
        source_generation_summary = (
            "enabled" if site.generate_source_entries else "disabled"
        )
        return (
            f"Locale: {site.default_locale} | Compile MO: {compile_summary} | "
            f"External translator: {translator_summary} | "
            f"Translation cache: {cache_summary} | Only fuzzy: {only_fuzzy_summary} | "
            f"Dry-run: {dry_run_summary} | Stats only: {stats_only_summary} | "
            f"Report inconsistencies: {inconsistency_summary} | "
            f"Scan source strings: {source_scan_summary} | "
            f"Generate source entries: {source_generation_summary} | "
            "Remote connection: None"
        )
    sync_mode = (
        "filtered" if site.remote_connection.flags.use_adapter_sync_filters else "full"
    )
    compile_summary = "enabled" if site.compile_mo else "disabled"
    translator_summary = "enabled" if site.use_external_translator else "disabled"
    cache_summary = "enabled" if site.use_translation_cache else "disabled"
    only_fuzzy_summary = "enabled" if site.only_fuzzy else "disabled"
    dry_run_summary = "enabled" if site.dry_run else "disabled"
    stats_only_summary = "enabled" if site.stats_only else "disabled"
    inconsistency_summary = "enabled" if site.report_inconsistencies else "disabled"
    source_scan_summary = "enabled" if site.scan_source_strings else "disabled"
    source_generation_summary = (
        "enabled" if site.generate_source_entries else "disabled"
    )
    return (
        f"Locale: {site.default_locale} | Compile MO: {compile_summary} | "
        f"External translator: {translator_summary} | "
        f"Translation cache: {cache_summary} | Only fuzzy: {only_fuzzy_summary} | "
        f"Dry-run: {dry_run_summary} | Stats only: {stats_only_summary} | "
        f"Report inconsistencies: {inconsistency_summary} | "
        f"Scan source strings: {source_scan_summary} | "
        f"Generate source entries: {source_generation_summary} | "
        f"Remote: {site.remote_connection.connection_type} "
        f"{site.remote_connection.host}:{site.remote_connection.port} "
        f"| Path: {site.remote_connection.remote_path} | Sync mode: {sync_mode}"
    )


def _build_metadata_summary(
    site: RegisteredSite,
    detection_result: FrameworkDetectionResult | None,
) -> str:
    """Build metadata summary.

    Args:
        site:
            Value supplied to this callable.
        detection_result:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    remote_summary = "Remote connection: none configured"
    if site.remote_connection is not None:
        remote_summary = (
            f"Remote user: {site.remote_connection.username} | "
            f"Connection type: {site.remote_connection.connection_type}"
        )
    summary = (
        f"Framework: {_format_framework_name(site.framework_type)} | {remote_summary}"
    )
    if detection_result is None:
        return summary
    if detection_result.matched:
        evidence = "; ".join(detection_result.evidence)
        return (
            f"{summary} | Framework detection: "
            f"{_format_framework_name(detection_result.framework_type)} via "
            f"{detection_result.adapter_name} ({evidence})"
        )
    warning_text = "; ".join(detection_result.warnings) or (
        "No supported framework markers were detected."
    )
    return f"{summary} | No framework detected. {warning_text}"


def _build_sync_status(result: SyncResult) -> SyncStatusViewModel:
    """Build sync status.

    Args:
        result:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    if result.success:
        if result.direction is SyncDirection.LOCAL_TO_REMOTE:
            if result.summary.files_uploaded == 0:
                summary = "Local workspace is empty. No files were uploaded."
            else:
                summary = (
                    f"Uploaded {result.summary.files_uploaded} files from "
                    f"{result.local_path} into the remote workspace."
                )
        elif result.summary.files_downloaded == 0:
            summary = "Remote workspace is empty. No files were downloaded."
        else:
            summary = (
                f"Downloaded {result.summary.files_downloaded} files into "
                f"{result.local_path}."
            )
        return SyncStatusViewModel(
            status="completed",
            files_synced=(
                result.summary.files_uploaded
                if result.direction is SyncDirection.LOCAL_TO_REMOTE
                else result.summary.files_downloaded
            ),
            summary=summary,
            error_code=None,
        )
    error = result.error
    error_message = (
        f"Remote sync failed for project '{result.project_id}' using "
        f"{result.connection_type} into '{result.local_path}', but no detailed sync "
        "error was provided."
    )
    error_code = "sync_failed"
    if error is not None:
        error_message = error.message
        error_code = error.code
    return SyncStatusViewModel(
        status="failed",
        files_synced=(
            result.summary.files_uploaded
            if result.direction is SyncDirection.LOCAL_TO_REMOTE
            else result.summary.files_downloaded
        ),
        summary=error_message,
        error_code=error_code,
    )


def _resolve_editor_sync_scope(
    *,
    framework_sync_scope_service: FrameworkSyncScopeService | None,
    editor: SiteEditorViewModel,
) -> ResolvedSyncScope:
    """Resolve editor sync scope.

    Args:
        framework_sync_scope_service:
            Value supplied to this callable.
        editor:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    framework_type = editor.framework_type.strip().lower()
    if framework_sync_scope_service is None:
        return ResolvedSyncScope.adapter_unavailable(
            framework_type=framework_type or "unknown",
            message=(
                "Framework sync scope service is not available in this "
                "frontend runtime."
            ),
            catalog_rules=_build_resolved_rules_from_editor_items(
                editor.sync_rule_items
            ),
        )
    try:
        return framework_sync_scope_service.resolve_for_framework(
            framework_type=framework_type,
            project_path=editor.local_path,
            project_rule_overrides=_build_project_rule_overrides(
                editor.sync_rule_items
            ),
        )
    except SYNC_SCOPE_RESOLUTION_ERRORS as error:
        return ResolvedSyncScope.adapter_unavailable(
            framework_type=framework_type or "unknown",
            message=f"Framework sync scope resolution failed. Cause: {error}",
            catalog_rules=_build_resolved_rules_from_editor_items(
                editor.sync_rule_items
            ),
        )


def _apply_resolved_scope_to_editor(
    editor: SiteEditorViewModel,
    resolved_scope: ResolvedSyncScope,
) -> SiteEditorViewModel:
    """Apply resolved scope to editor.

    Args:
        editor:
            Value supplied to this callable.
        resolved_scope:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    if resolved_scope.catalog_rules == ():
        return replace(editor, sync_rule_items=())
    return replace(
        editor,
        sync_rule_items=_build_editor_sync_rule_items(resolved_scope),
    )


def _build_editor_sync_rule_items(
    resolved_scope: ResolvedSyncScope,
) -> tuple[SyncRuleEditorItemViewModel, ...]:
    """Build editor sync rule items.

    Args:
        resolved_scope:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    sorted_rules = sorted(
        resolved_scope.catalog_rules,
        key=lambda rule: (
            0 if rule.source is SyncRuleSource.ADAPTER else 1,
            0 if rule.behavior is SyncRuleBehavior.INCLUDE else 1,
            rule.relative_path,
        ),
    )
    return tuple(
        SyncRuleEditorItemViewModel(
            rule_key=rule.rule_key,
            target_rule_key=(
                rule.rule_key if rule.source is SyncRuleSource.ADAPTER else None
            ),
            relative_path=rule.relative_path,
            filter_type=rule.filter_type.value,
            behavior=rule.behavior.value,
            description=rule.description,
            source=rule.source.value,
            is_enabled=rule.is_enabled,
            is_removable=rule.source is SyncRuleSource.PROJECT,
        )
        for rule in sorted_rules
    )


def _build_override_editor_items(
    overrides: tuple[ProjectSyncRuleOverride, ...],
) -> tuple[SyncRuleEditorItemViewModel, ...]:
    """Build override editor items.

    Args:
        overrides:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return tuple(
        SyncRuleEditorItemViewModel(
            rule_key=override.rule_key,
            target_rule_key=override.target_rule_key,
            relative_path=override.relative_path,
            filter_type=override.filter_type.value,
            behavior=override.behavior.value,
            description=override.description,
            source=(
                SyncRuleSource.PROJECT.value
                if override.is_custom
                else SyncRuleSource.ADAPTER.value
            ),
            is_enabled=override.is_enabled,
            is_removable=override.is_custom,
        )
        for override in overrides
    )


def _build_project_rule_overrides(
    items: tuple[SyncRuleEditorItemViewModel, ...],
) -> tuple[ProjectSyncRuleOverride, ...]:
    """Build project rule overrides.

    Args:
        items:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        ValueError:
            Raised when this callable hits the corresponding error path.
    """
    overrides: list[ProjectSyncRuleOverride] = []
    seen_rule_keys: set[str] = set()
    for item in items:
        relative_path = item.relative_path.strip().strip("/")
        if relative_path == "":
            msg = "Sync rule paths must not be blank."
            raise ValueError(msg)
        filter_type = SyncFilterType(item.filter_type)
        behavior = SyncRuleBehavior(item.behavior)
        source = SyncRuleSource(item.source)
        rule_key = item.rule_key
        target_rule_key = item.target_rule_key
        if source is SyncRuleSource.PROJECT:
            rule_key = build_sync_rule_key(
                relative_path=relative_path,
                filter_type=filter_type,
                behavior=behavior,
            )
            target_rule_key = None
        elif target_rule_key is None:
            target_rule_key = rule_key
        if rule_key in seen_rule_keys:
            msg = f"Duplicate sync rule detected for '{relative_path}'."
            raise ValueError(msg)
        seen_rule_keys.add(rule_key)
        overrides.append(
            ProjectSyncRuleOverride(
                rule_key=rule_key,
                target_rule_key=target_rule_key,
                relative_path=relative_path,
                filter_type=filter_type,
                behavior=behavior,
                is_enabled=item.is_enabled,
                description=item.description,
            )
        )
    return tuple(overrides)


def _source_audit_progress_adapter(
    progress_callback: Callable[[POProcessingProgress], None] | None,
) -> Callable[[SourceAuditProgress], None] | None:
    """Adapt source-file snapshots to the existing Translation progress contract.

    Args:
        progress_callback:
            Optional Translation observer receiving PO-processing snapshots.

    Returns:
        Callable[[SourceAuditProgress], None] | None:
            Source-audit observer or ``None`` when progress is not requested.
    """
    if progress_callback is None:
        return None

    def report_source_progress(progress: SourceAuditProgress) -> None:
        """Publish one source-file snapshot through Translation progress state.

        Args:
            progress:
                Source-audit progress snapshot to expose in Translation.

        Returns:
            None:
                The adapted snapshot is forwarded to the outer observer.
        """
        progress_callback(
            POProcessingProgress(
                processed_families=0,
                completed_entries=progress.scanned_files,
                total_entries=progress.total_files,
                files_discovered=0,
                entries_synchronized=0,
                entries_translated=0,
                entries_failed=0,
                message=progress.message,
                current_file=progress.current_file,
                progress_label="Source files scanned",
            )
        )

    return report_source_progress


def _build_resolved_rules_from_editor_items(
    items: tuple[SyncRuleEditorItemViewModel, ...],
) -> tuple[ResolvedSyncRule, ...]:
    """Build resolved rules from editor items.

    Args:
        items:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return tuple(
        ResolvedSyncRule(
            rule_key=item.rule_key,
            relative_path=item.relative_path,
            filter_type=SyncFilterType(item.filter_type),
            behavior=SyncRuleBehavior(item.behavior),
            description=item.description,
            source=SyncRuleSource(item.source),
            is_enabled=item.is_enabled,
        )
        for item in items
    )
