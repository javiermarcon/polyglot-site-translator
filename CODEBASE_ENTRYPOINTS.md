# CODEBASE_ENTRYPOINTS.md

## Purpose

This document identifies the main entrypoints and execution paths of the codebase.
Update it whenever execution paths or module wiring changes.

---

## Operational workflow entrypoint rules

Runtime entrypoints that start long-running work must:

- expose observable progress
- surface partial failures
- avoid silent retries
- preserve deterministic state transitions
- avoid hidden global mutable state
- define cancellation or timeout behavior when practical

Service entrypoints that perform sync, scan, translation, upload, download,
report generation, or persistence-heavy work must own the operational boundary
for that workflow.

Presentation entrypoints may trigger workflows, but must not hide loops,
network retries, filesystem traversal, or destructive actions inside rendering
callbacks.
Entrypoint and widget constructors must avoid `shell=` call keywords; use
specific names such as `frontend_shell` so dependency injection cannot be
misclassified as subprocess shell execution.

## Main runtime entrypoints

### Graphical application entrypoint

The repository should have one clear Kivy application entrypoint under `src/`.

Its responsibilities should be limited to:

- bootstrapping the app
- wiring screens
- initializing high-level services/configuration
- starting the event loop

It must not contain:

- raw SQL
- FTP logic
- scanning heuristics
- PO synchronization rules
- framework-specific extraction internals
- report formatting internals

Current entrypoints:

- `polyglot_site_translator.app:create_kivy_app`
- `polyglot_site_translator.__main__:main`
- `run_app.py`
- `tests/run_docstring_audit.py`
- `polyglot_site_translator.presentation.kivy.app.PolyglotSiteTranslatorApp.apply_runtime_settings`
- `polyglot_site_translator.presentation.kivy.app.PolyglotSiteTranslatorApp._install_runtime_error_handlers`

Default runtime wiring:

- `polyglot_site_translator.presentation.runtime_wiring:build_default_frontend_services`
  composes the default TOML + SQLite-backed `FrontendServices` bundle for the
  graphical entrypoint.
- `polyglot_site_translator.app:create_kivy_app` must boot the graphical app with the real TOML settings service and SQLite-backed site registry services unless a test/development bundle is injected explicitly.
- `polyglot_site_translator.app:create_kivy_app` must set the safe Kivy
  file-log default during factory execution, before lazily importing
  Kivy-heavy runtime modules. Importing the entrypoint module must not mutate
  process configuration.
- `PolyglotSiteTranslatorApp` owns the installation of global exception routing for uncaught main-thread exceptions, worker-thread exceptions, and Kivy callback failures.
- `PolyglotSiteTranslatorApp.shell` exposes the wired `FrontendShell` for integration tests and BDD steps without reaching into protected attributes.
- Workflow summary screens expose `summary_text` for sync, audit, and PO processing observation.
- `ProjectDetailScreen.trigger_start_sync` and `trigger_start_sync_to_remote` expose operator actions for tests without calling protected handlers directly.

---

## Service-level entrypoints

The application should expose use-case-oriented services such as:

- site/project registration and CRUD
- remote connection catalog and test orchestration
- remote synchronization
- PO audit/sync/translation
- source audit
- report generation
- adapter selection/dispatch

These services are the correct integration layer for the UI.

Current frontend-facing service entrypoints:

- `ProjectCatalogService.list_projects`
- `ProjectCatalogService.get_project_detail`
- `ProjectRegistryManagementService.build_create_project_editor`
- `ProjectRegistryManagementService.build_edit_project_editor`
- `ProjectRegistryManagementService.preview_project_editor`
- `ProjectRegistryManagementService.create_project`
- `ProjectRegistryManagementService.update_project`
- `ProjectRegistryManagementService.test_remote_connection`
- `ProjectWorkflowService.start_sync`
- `ProjectWorkflowService.start_sync_to_remote`
- `FrontendShell.start_sync_async`
- `FrontendShell.start_sync_to_remote_async`
- `ProjectWorkflowService.start_audit`
  Runs the source-audit dry-run workflow when source-audit services are wired;
  unmatched projects with no shared-language findings keep the framework
  detection preview.
- `ProjectWorkflowService.generate_source_audit_entries`
- `FrontendShell.start_audit(generate_entries=True)`
- `polyglot_site_translator.services.source_catalog_generation.SourceCatalogGenerationService.generate_missing_entries`
  Applies reviewed missing gettext findings through shared PO insertion,
  honors dry-run and stats-only, and delegates opt-in automatic translation to
  the existing shared PO workflow so cache, provider, partial-failure, and
  optional framework-aware MO-compilation behavior stay centralized.
- `polyglot_site_translator.services.po_catalog_destination.POCatalogDestinationResolver.resolve`
  Selects compatible existing catalogs or explicit project/framework/global
  defaults without filesystem mutation.
- `polyglot_site_translator.infrastructure.po_generation.FrameworkSourceCatalogGenerationStrategyResolver.resolve`
- `polyglot_site_translator.infrastructure.po_generation.DjangoMakeMessagesStrategy.prepare_catalogs`
  Runs bounded locale-specific `manage.py makemessages` extraction for Django
  projects before shared insertion.
- `ProjectWorkflowService.start_po_processing`
  Runs optional read-only source scanning when `scan_source_strings` is
  enabled, persists findings only when `generate_source_entries` is also
  enabled, then delegates regular PO synchronization, provider translation,
  and MO compilation once. Kivy starts this path through the existing
  background Translate entrypoint.
- `polyglot_site_translator.services.po_processing.POProcessingService.process_site`
  Returns the typed PO workflow result, including legacy-equivalent processing metrics mirrored from `ProcessStats`.
- `polyglot_site_translator.services.source_audit.SourceAuditService.audit_site`
  Runs framework-specific scanners plus shared JavaScript scanning, compares
  gettext-wrapped candidates against discovered PO msgids, and returns typed
  dry-run findings without writing catalogs. Its optional callback publishes
  source-discovery and per-file scanning progress for background Translation
  rendering. JavaScript literal scanning is incremental and cooperative so
  long accepted assets remain observable without being skipped.
- `polyglot_site_translator.infrastructure.po_compilation.FrameworkMOCompilationStrategyResolver.resolve`
- `polyglot_site_translator.infrastructure.po_compilation.DjangoCompileMessagesStrategy.compile_mo_files`
- `polyglot_site_translator.infrastructure.po_files.PolibPOCatalogRepository.discover_po_files`
  Recursively discovers PO catalogs and normalizes suffix-based,
  `LC_MESSAGES`, WordPress text-domain, and locale-only layout variants into
  typed PO files.
- `polyglot_site_translator.infrastructure.po_files.PolibPOCatalogRepository.save_po_files`
- `polyglot_site_translator.infrastructure.po_files.PolibPOCatalogRepository.add_entries`
- `polyglot_site_translator.infrastructure.po_files.PolibPOCatalogRepository.create_catalog`
  Creates an empty PO catalog only for a validated resolver destination that
  explicitly authorizes creation.
- `polyglot_site_translator.infrastructure.po_files.PolibPOCatalogRepository.compile_mo_file`
- `polyglot_site_translator.infrastructure.po_translation_cache_shelve.build_shelve_translation_cache`
- `polyglot_site_translator.presentation.kivy.widgets.po_locale_selection_popup.POLocaleSelectionPopup`
- `SettingsService.load_settings`
- `SettingsService.save_settings`
- `SettingsService.reset_settings`
- `polyglot_site_translator.infrastructure.settings.build_default_settings_service`
- `polyglot_site_translator.infrastructure.settings.TomlSettingsService`
- `polyglot_site_translator.services.framework_sync_scope.FrameworkSyncScopeService.resolve_for_site`
- `polyglot_site_translator.services.framework_sync_scope.FrameworkSyncScopeService.resolve_for_framework`
- `polyglot_site_translator.services.framework_sync_scope.SyncScopeResolutionService`
- `polyglot_site_translator.services.framework_detection.FrameworkDetectionService.detect_project`
- `polyglot_site_translator.services.framework_detection.FrameworkDetectionService.list_supported_frameworks`
- `polyglot_site_translator.services.project_sync.ProjectSyncService.sync_remote_to_local`
- `polyglot_site_translator.services.project_sync.ProjectSyncService.sync_local_to_remote`
- `polyglot_site_translator.services.remote_connections.RemoteConnectionService.list_supported_connection_types`
- `polyglot_site_translator.services.remote_connections.RemoteConnectionService.test_connection`
- `polyglot_site_translator.infrastructure.site_secrets.LocalKeySiteSecretCipher.decrypt`
- `polyglot_site_translator.infrastructure.site_registry_sqlite.SqliteSiteRegistryRepository.fetch_encrypted_password`
- `polyglot_site_translator.infrastructure.remote_connections.base.RemoteConnectionOperationError`

---

## Adapter/plugin entrypoints

The codebase should expose a clear registration or discovery mechanism for framework adapters/plugins.

Examples:

- adapter registry
- framework resolver
- plugin loader
- adapter factory

Framework adapters are responsible for target-specific discovery or extraction, not the shared orchestration flow.

Current adapter entrypoints:

- `polyglot_site_translator.adapters.base.BaseFrameworkAdapter`
- `polyglot_site_translator.adapters.base.BaseFrameworkAdapter.get_sync_filters`
- `polyglot_site_translator.adapters.base.BaseFrameworkAdapter.get_sync_scope`
- `polyglot_site_translator.adapters.framework_registry.FrameworkAdapterRegistry`
- `polyglot_site_translator.adapters.framework_registry.FrameworkAdapterRegistry.discover_installed`
- `polyglot_site_translator.adapters.framework_registry.FrameworkAdapterRegistry.list_framework_descriptors`
- `polyglot_site_translator.adapters.wordpress.WordPressFrameworkAdapter`
- `polyglot_site_translator.adapters.django.DjangoFrameworkAdapter`
- `polyglot_site_translator.adapters.flask.FlaskFrameworkAdapter`
- `polyglot_site_translator.adapters.source_audit_registry.SourceAuditScannerRegistry`
- `polyglot_site_translator.adapters.django_source_audit.DjangoSourceAuditScanner`
- `polyglot_site_translator.adapters.flask_source_audit.FlaskSourceAuditScanner`
- `polyglot_site_translator.adapters.wordpress_source_audit.WordPressSourceAuditScanner`
- `polyglot_site_translator.adapters.javascript_source_audit.JavaScriptSourceAuditScanner`
- `polyglot_site_translator.services.framework_detection.FrameworkDetectionService.detect_project`
- `polyglot_site_translator.services.framework_detection.FrameworkDetectionService.list_supported_frameworks`

Current presentation registry entrypoints:

- `polyglot_site_translator.presentation.contracts.ProjectRegistryManagementService.delete_project`
- `polyglot_site_translator.presentation.frontend_shell.FrontendShell.delete_project`
- `polyglot_site_translator.presentation.site_registry_services.SiteRegistryPresentationManagementService.delete_project`
- `polyglot_site_translator.presentation.kivy.widgets.confirmation_dialog.open_confirmation_dialog`

---

## Domain entrypoints

Domain logic should be reachable through well-defined service or module interfaces, not through scattered helpers.

Examples of domain entrypoints:

- PO processing orchestrator
- PO translation provider contract
- source scan orchestrator
- finding classifier
- report summary builder
- framework adapter contract definitions

Current presentation orchestration entrypoint:

- `polyglot_site_translator.bootstrap:create_frontend_shell`

Current navigation entrypoint:

- `polyglot_site_translator.presentation.frontend_shell.FrontendShell`

Current settings orchestration entrypoints:

- `FrontendShell.open_settings`
- `FrontendShell.open_application_menu`
- `FrontendShell.open_route_from_menu`
- `FrontendShell.set_settings_ui_language`
- `FrontendShell.set_settings_default_project_locale`
- `FrontendShell.set_settings_default_compile_mo`
- `FrontendShell.set_settings_default_use_external_translator`
- `FrontendShell.set_settings_default_use_translation_cache`
- `FrontendShell.set_settings_translation_cache_path`
- `FrontendShell.set_settings_default_dry_run`
- `FrontendShell.set_settings_default_stats_only`
- `FrontendShell.set_settings_default_report_inconsistencies`
- `FrontendShell.set_settings_database_directory`
- `FrontendShell.set_settings_database_filename`
- `FrontendShell.select_settings_section`
- `FrontendShell.update_settings_draft`
- `FrontendShell.save_settings`
- `FrontendShell.restore_default_settings`
- `polyglot_site_translator.presentation.kivy.screens.settings.SettingsScreen`
- `FrontendShell.start_sync_async` resolves the configured sync command-log limit before opening progress state for the popup
- `FrontendShell.start_sync_to_remote_async` resolves the same limit before starting the upload popup state

Current UI localization entrypoints:

- `polyglot_site_translator.presentation.ui_localization.available_ui_language_options`
- `polyglot_site_translator.presentation.ui_localization.set_active_ui_language`
- `polyglot_site_translator.presentation.ui_localization.tr`
- `polyglot_site_translator.presentation.ui_localization.tr_ui_text`
- `polyglot_site_translator.presentation.locale`

Current project-registry orchestration entrypoints:

- `FrontendShell.open_project_editor_create`
- `FrontendShell.open_project_editor_edit`
- `FrontendShell.select_project_editor_section`
- `FrontendShell.save_new_project`
- `FrontendShell.save_project_edits`
- `FrontendShell.test_project_connection`
- `FrontendShell.start_po_processing_async`
- `polyglot_site_translator.presentation.view_models.TranslationWorkflowRequestViewModel`
- `FrontendShell.start_sync_async`
- `FrontendShell.start_sync_to_remote_async`
- `polyglot_site_translator.presentation.site_registry_services.SiteRegistryPresentationWorkflowService.start_sync`
- `polyglot_site_translator.presentation.site_registry_services.SiteRegistryPresentationWorkflowService.start_sync_to_remote`
- `polyglot_site_translator.presentation.site_registry_services.SiteRegistryPresentationManagementService._build_service_payload`
- `polyglot_site_translator.presentation.site_registry_services.SiteRegistryPresentationManagementService._build_site_editor`
- `polyglot_site_translator.presentation.kivy.screens.project_editor.ProjectEditorScreen._select_project_editor_section` preserves the current draft before switching tabs so the sectioned editor behaves like one logical form
- `polyglot_site_translator.services.project_sync.ProjectSyncService.sync_remote_to_local`
- `polyglot_site_translator.services.project_sync.ProjectSyncService.sync_local_to_remote`
- `polyglot_site_translator.domain.remote_connections.contracts.RemoteConnectionProvider.open_session`

Current project-detail enrichment entrypoints:

- `polyglot_site_translator.services.site_registry.SiteRegistryService.detect_framework`
- `polyglot_site_translator.services.framework_detection.FrameworkDetectionService.detect_project`

Current static validation entrypoints:

- `python -m ruff check .`
- `python -m ruff check --preview --select PLR6301 .`
- `python -m pylint --generated-members=bind,setter src tests features/steps`
- `python -m mypy .`
- `python tests/run_docstring_audit.py`
- `polyglot_site_translator.presentation.site_registry_services.SiteRegistryPresentationCatalogService.get_project_detail`
- `polyglot_site_translator.presentation.site_registry_services.SiteRegistryPresentationManagementService.create_project`
- `polyglot_site_translator.presentation.site_registry_services.SiteRegistryPresentationManagementService.update_project`

Current Kivy settings layout entrypoint:

- `polyglot_site_translator.presentation.kivy.settings_layout.build_settings_layout_spec`

Current Kivy sync-progress entrypoint:

- `polyglot_site_translator.presentation.kivy.widgets.sync_progress_popup.SyncProgressPopup`

Current Kivy local path picker entrypoint:

- `polyglot_site_translator.presentation.kivy.widgets.path_picker.show_path_picker_popup`

---

## Persistence entrypoints

SQLite access should be centralized behind repositories or persistence services.

Possible examples:

- site repository
- settings repository
- scan history repository if added later

Current frontend settings persistence entrypoints:

- `polyglot_site_translator.infrastructure.settings.resolve_user_config_dir`
- `polyglot_site_translator.infrastructure.settings.build_default_settings_service`
- `polyglot_site_translator.infrastructure.settings.TomlSettingsService.load_settings`
- `polyglot_site_translator.infrastructure.settings.TomlSettingsService.save_settings`
- `polyglot_site_translator.infrastructure.settings.TomlSettingsService.reset_settings`
- `polyglot_site_translator.infrastructure.sync_gitignore.load_gitignore_sync_rules`

Current shared sync-scope persistence entrypoints:

- `polyglot_site_translator.infrastructure.database_location.resolve_sqlite_database_location`
- `polyglot_site_translator.infrastructure.sync_scope_sqlite.SqliteSyncScopeRepository`
- `polyglot_site_translator.infrastructure.sync_scope_sqlite.ConfiguredSqliteSyncScopeRepository`

Current site-registry persistence entrypoints:

- `polyglot_site_translator.infrastructure.database_location.resolve_sqlite_database_location`
- `polyglot_site_translator.infrastructure.site_registry_sqlite.SqliteSiteRegistryRepository`
- `polyglot_site_translator.infrastructure.site_registry_sqlite.ConfiguredSqliteSiteRegistryRepository`
- `polyglot_site_translator.infrastructure.site_secrets.LocalKeySiteSecretCipher`
- `polyglot_site_translator.infrastructure.remote_connections.registry.RemoteConnectionRegistry`
- `polyglot_site_translator.infrastructure.remote_connections.registry.RemoteConnectionRegistry.discover_installed`
- `polyglot_site_translator.infrastructure.sync_local.LocalSyncWorkspace`
- `polyglot_site_translator.infrastructure.site_registry_sqlite.SqliteSiteRegistryRepository._ensure_remote_table`

---

## Infrastructure entrypoints

Infrastructure adapters should expose narrow interfaces for:

- FTP operations
- translation provider integration
- filesystem operations that need abstraction
- export writing

Current PO-processing entrypoints:

- `polyglot_site_translator.services.po_processing.POProcessingService.process_site`
- `polyglot_site_translator.infrastructure.po_files.PolibPOCatalogRepository.discover_po_files`
- `polyglot_site_translator.infrastructure.po_files.PolibPOCatalogRepository.save_po_files`
- `polyglot_site_translator.infrastructure.po_translator_googletrans.GoogleTransPOTranslationProvider.translate_text`
- `polyglot_site_translator.domain.po_processing.errors.POProcessingTranslationError`

---

## Reporting entrypoints

Report generation should have explicit entrypoints per format or strategy, for example:

- Markdown report writer
- CSV report writer
- JSON report writer
- generated fallback snippet writer

---

## Test entrypoints

Important test-covered entrypoints should include:

- service orchestration
- adapter registration/dispatch
- scanner APIs
- repository APIs
- report writers
- CLI commands if present

Current frontend test-covered entrypoints:

- `polyglot_site_translator.app:create_kivy_app` import-time and
  initialization-time runtime configuration behavior
- `FrontendShell.open_dashboard`
- `FrontendShell.open_projects`
- `FrontendShell.select_project`
- `FrontendShell.start_sync`
- `FrontendShell.start_audit`
- `FrontendShell.start_po_processing`
- `SiteRegistryPresentationWorkflowService.start_po_processing`
- `FrontendShell.open_settings`
- `FrontendShell.open_application_menu`
- `FrontendShell.open_route_from_menu`
- `FrontendShell.open_project_editor_create`
- `FrontendShell.open_project_editor_edit`
- `FrontendShell.save_new_project`
- `FrontendShell.save_project_edits`
- `FrontendShell.set_settings_theme_mode`
- `FrontendShell.set_settings_ui_language`
- `FrontendShell.set_settings_database_directory`
- `FrontendShell.set_settings_database_filename`
- `FrontendShell.toggle_remember_last_screen`
- `FrontendShell.toggle_developer_mode`
- `FrontendShell.select_settings_section`
- `FrontendShell.save_settings`
- `FrontendShell.restore_default_settings`
- `FrontendShell.start_sync_async`

---

## CLI entrypoints

If the repository includes a CLI alongside the GUI, document commands and their owning modules here.
If no CLI exists yet, update this document when one is introduced.

---

## Maintenance rule

If a new screen, service, adapter, command, or major subsystem is introduced, update this file in the same patch.

---

## Workflow ownership rules

Presentation entrypoints:

- validate user intent
- collect input
- trigger workflows
- display progress and results
- surface controlled errors

Service entrypoints:

- orchestrate workflows
- coordinate adapters and infrastructure
- normalize operational results
- keep long-running workflows explicit and observable

Infrastructure entrypoints:

- expose typed operational capabilities
- avoid presentation coupling
- normalize dependency, transport, persistence, and filesystem failures

---

## Background workflow rules

Background workflows must:

- expose observable progress
- surface partial failures
- avoid silent retries
- preserve deterministic state transitions
- avoid hidden global mutable state
- document retry/idempotency behavior when duplicate execution is possible
