"""Runtime service wiring for the frontend shell."""

from __future__ import annotations

from polyglot_site_translator.adapters.framework_registry import (
    FrameworkAdapterRegistry,
)
from polyglot_site_translator.adapters.source_audit_registry import (
    SourceAuditScannerRegistry,
)
from polyglot_site_translator.domain.po_processing.contracts import (
    POTranslationProvider,
)
from polyglot_site_translator.infrastructure.po_files import PolibPOCatalogRepository
from polyglot_site_translator.infrastructure.po_translator_googletrans import (
    GoogleTransPOTranslationProvider,
)
from polyglot_site_translator.infrastructure.remote_connections.registry import (
    RemoteConnectionRegistry,
)
from polyglot_site_translator.infrastructure.settings import TomlSettingsService
from polyglot_site_translator.infrastructure.site_registry_sqlite import (
    ConfiguredSqliteSiteRegistryRepository,
)
from polyglot_site_translator.infrastructure.sync_scope_sqlite import (
    ConfiguredSqliteSyncScopeRepository,
)
from polyglot_site_translator.presentation.contracts import FrontendServices
from polyglot_site_translator.presentation.site_registry_services import (
    SiteRegistryPresentationCatalogService,
    SiteRegistryPresentationManagementService,
    SiteRegistryPresentationWorkflowService,
    SourceAuditWorkflowDependencies,
)
from polyglot_site_translator.services.framework_detection import (
    FrameworkDetectionService,
)
from polyglot_site_translator.services.framework_sync_scope import (
    FrameworkSyncScopeService,
)
from polyglot_site_translator.services.po_processing import POProcessingService
from polyglot_site_translator.services.project_sync import ProjectSyncService
from polyglot_site_translator.services.remote_connections import RemoteConnectionService
from polyglot_site_translator.services.site_registry import SiteRegistryService
from polyglot_site_translator.services.source_audit import SourceAuditService
from polyglot_site_translator.services.source_catalog_generation import (
    SourceCatalogGenerationService,
)


def build_default_frontend_services(
    *,
    settings_service: TomlSettingsService,
    remote_connection_service: RemoteConnectionService | None = None,
    project_sync_service: ProjectSyncService | None = None,
    translation_provider: POTranslationProvider | None = None,
) -> FrontendServices:
    """Return the default runtime services with real SQLite site registry persistence.

    Args:
        settings_service:
            Value supplied to this callable.
        remote_connection_service:
            Value supplied to this callable.
        project_sync_service:
            Value supplied to this callable.
        translation_provider:
            Optional external PO translation provider override.

    Returns:
        value:
            Structured value returned by this callable.
    """
    repository = ConfiguredSqliteSiteRegistryRepository(settings_service)
    framework_registry = FrameworkAdapterRegistry.discover_installed()
    framework_detection_service = FrameworkDetectionService(registry=framework_registry)
    resolved_remote_connection_service = (
        remote_connection_service
        or RemoteConnectionService(
            registry=RemoteConnectionRegistry.discover_installed()
        )
    )
    sync_scope_repository = ConfiguredSqliteSyncScopeRepository(settings_service)
    site_registry_service = SiteRegistryService(
        repository=repository,
        framework_detection_service=framework_detection_service,
        remote_connection_service=resolved_remote_connection_service,
    )
    resolved_project_sync_service = project_sync_service or ProjectSyncService(
        registry=RemoteConnectionRegistry.discover_installed(),
        framework_sync_scope_service=FrameworkSyncScopeService(
            registry=framework_registry,
            sync_scope_settings_provider=sync_scope_repository.load_sync_scope_settings,
        ),
    )
    framework_sync_scope_service = FrameworkSyncScopeService(
        registry=framework_registry,
        sync_scope_settings_provider=sync_scope_repository.load_sync_scope_settings,
    )
    po_repository = PolibPOCatalogRepository()
    source_audit_service = SourceAuditService(
        scanner_registry=SourceAuditScannerRegistry.default(),
        po_repository=po_repository,
    )
    resolved_translation_provider = (
        translation_provider or GoogleTransPOTranslationProvider()
    )
    po_processing_service = POProcessingService(
        repository=po_repository,
        translation_provider=resolved_translation_provider,
    )
    return FrontendServices(
        catalog=SiteRegistryPresentationCatalogService(site_registry_service),
        workflows=SiteRegistryPresentationWorkflowService(
            service=site_registry_service,
            project_sync_service=resolved_project_sync_service,
            po_processing_service=po_processing_service,
            source_audit_workflows=SourceAuditWorkflowDependencies(
                audit_service=source_audit_service,
                catalog_generation_service=SourceCatalogGenerationService(
                    source_audit_service=source_audit_service,
                    po_repository=po_repository,
                    po_processing_service=po_processing_service,
                ),
            ),
            settings_service=settings_service,
        ),
        settings=settings_service,
        registry=SiteRegistryPresentationManagementService(
            service=site_registry_service,
            settings_service=settings_service,
            framework_sync_scope_service=framework_sync_scope_service,
        ),
    )
