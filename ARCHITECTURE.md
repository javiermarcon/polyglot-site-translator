# ARCHITECTURE.md

## Project purpose

This repository contains a Kivy-based graphical application for managing translation and localization workflows across multiple frameworks and site/application types.

The application is expected to support:

- registration of sites/projects in SQLite
- optional remote connection management per project
- FTP/SFTP/SCP-based site download/synchronization
- auditing of source trees
- processing and synchronization of `.po/.mo`
- detection of untranslated or hardcoded strings
- generation of reports
- framework-specific extraction and discovery logic
- future cross-platform packaging considerations

---

## High-level architecture

The codebase should be organized around these layers:

1. **Presentation**
   - Kivy app
   - presentation shell / UI orchestrator
   - typed view models for screens and workflow panels
   - typed settings state and editable draft settings
   - translation defaults persisted in a dedicated settings section and reused by create-project flows
   - Kivy runtime settings applier for theme and window behavior
   - gettext-backed UI localization with packaged `.po` and `.mo` catalogs
   - dynamic UI-language options discovered from packaged presentation catalogs
   - presentation-time translation of visible workflow summaries, adapter
     evidence, and status messages before Kivy renders them
   - pure workflow summary builders for mapping typed domain results into typed
     presentation view models without service orchestration
   - runtime theme palette tokens for light and dark frontend modes
   - responsive layout rules for compact and desktop settings screens
   - navigation router and selected-project context
   - screens
   - widgets
   - user interaction
   - progress and feedback display
   - dedicated sync progress popups for long-running remote transfers
   - runtime exception routing for main thread, worker threads, and Kivy callbacks when the app can continue safely
   - reusable visual design primitives for cards, banners, form rows, action bars, and empty states
   - centralized spacing, typography, radius, and color tokens for Kivy screens

2. **Application services**
   - orchestrate workflows
   - coordinate repositories, scanners, translators, reporters, and adapters
   - expose use cases to the UI
   - validate and orchestrate site registry CRUD through explicit service contracts
   - orchestrate framework detection through a registry-backed detection service
   - validate optional remote connection configs and test them through discoverable providers
   - orchestrate bidirectional sync through the existing discoverable remote provider registry
   - start downloading files incrementally as providers discover them, instead of waiting for a full remote-tree listing
   - upload local files incrementally through the same reusable remote-session lifecycle

3. **Domain logic**
   - shared PO processing
   - finding detection
   - report-ready normalization
   - site/project models
   - adapter contracts
   - typed framework detection results and ambiguity errors
   - typed site registry records and domain errors
   - typed remote connection descriptors, configs, and test results
   - typed sync direction, remote file descriptors, sync summaries, sync results, and sync errors

4. **Framework adapters / plugins**
   - WordPress-specific discovery and extraction
   - Django-specific discovery and extraction
   - Flask-specific discovery and extraction
   - future target-specific behavior

5. **Infrastructure**
   - SQLite persistence
   - SQLite database-path resolution from frontend settings
   - local reversible encryption for persisted remote passwords
   - TOML-backed frontend settings persistence
   - discoverable remote connection providers
   - FTP/FTPS/SFTP/SCP access
   - local workspace preparation, local file discovery, and downloaded-file persistence for sync
   - filesystem IO
   - optional translation providers
   - serialization/export

---

## Operational Safety Architecture

Operational safety is part of the architecture, not only style.

Long-running workflows must:

- expose structured progress
- surface partial failures explicitly
- preserve deterministic state transitions
- avoid hidden background mutations
- support cancellation or timeout handling when practical
- tolerate interruption safely when feasible

Remote synchronization, translation-provider calls, source scanning, report
generation, and filesystem-heavy workflows must prefer incremental or streaming
behavior when possible.
Presentation mappers and service workflow entrypoints must remain decomposed
into cohesive helpers before static analyzers classify them as high-risk
cyclomatic complexity.

Forbidden architectural patterns:

- hidden background threads/tasks started from UI callbacks
- orphaned asyncio tasks
- unbounded polling in services or presentation code
- hidden IO inside property accessors or render helpers
- destructive workflows without explicit service-level ownership
- infrastructure code that mutates presentation state directly
- Python call keywords named `shell`, because they resemble subprocess shell
  execution and trigger security analyzers even when used for UI dependencies

Required architectural patterns:

- services orchestrate long-running workflows
- infrastructure exposes typed operational capabilities
- presentation consumes prepared state and progress snapshots
- failures cross boundaries as typed errors or structured results
- retries preserve idempotency and operational visibility

## Main domains

### 1. Site registry

Stores user-managed site or project definitions and related metadata in SQLite.

Examples:

- site/project name
- local working directory
- framework type
- optional remote connection settings
- preferred locales
- audit/translation options
- active/inactive status
- encrypted remote password at rest

Current first real implementation:

- `domain/site_registry/` defines typed models, contracts, and explicit errors
- `domain/site_registry/validation.py` centralizes mandatory text validation
  shared by registry and remote-configuration application services
- `domain/remote_connections/` defines typed descriptors, configs, provider/session contracts, session state, and test results
- `domain/remote_connections/` also persists per-project remote flags such as the filtered-vs-full sync preference
- `domain/sync/` defines sync direction, remote/local file descriptors, summaries, results, and explicit sync errors
- `domain/sync/scope.py` defines typed adapter-owned sync include/exclude rules, global/framework settings-level sync rules, resolved rule catalogs, and persisted project-level overrides
- `services/site_registry.py` validates and orchestrates CRUD use cases
- `services/remote_connections.py` validates optional remote configs, exposes the discoverable catalog, and dispatches connection tests
- `services/framework_sync_scope.py` resolves adapter-defined sync scopes from the persisted framework type, shared settings-level rules, optional `.gitignore` exclusions, and project-specific overrides
- `services/project_sync.py` orchestrates remote-to-local listing/download and local-to-remote upload, plus structured sync results and typed sync-scope resolution failures
- `infrastructure/sync_scope_sqlite.py` owns schema creation, row mapping, and SQLite persistence for shared global/framework sync rules and the optional `.gitignore` setting
- `infrastructure/site_registry_sqlite.py` owns schema creation, row mapping, SQLite access, and explicit wrapping of corrupted encrypted-secret reads
- `infrastructure/site_secrets.py` and `infrastructure/site_registry_sqlite.py` treat corrupted encrypted secrets as explicit persistence failures rather than leaking decoding errors
- `infrastructure/remote_connections/` owns discoverable remote connection providers, transport-specific connectivity checks, and typed operation errors for dependency, transport, listing, download, directory, and upload failures
- `infrastructure/sync_local.py` owns local workspace directory creation, local file discovery, reads, and file writes for synchronized content
- `presentation/site_registry_services.py` adapts the real service into
  UI-facing catalog/editor workflows, including confirmed project deletion from
  the registry without deleting workspace files

Current framework detection implementation:

- `domain/framework_detection/` defines typed adapter contracts, detection results, and ambiguity errors
- `adapters/base.py` defines the discoverable adapter base class
- `adapters/framework_registry.py` auto-discovers ordered adapters from the package and handles explicit ambiguity
- `adapters/wordpress.py`, `adapters/django.py`, and `adapters/flask.py` own target-specific detection heuristics
- `services/framework_detection.py` validates local paths, delegates to the adapter registry, exposes framework catalog metadata, and wraps adapter-registry runtime failures into typed detection errors
- `services/framework_detection.py` wraps adapter-registry runtime failures into typed framework-detection errors before presentation consumes them
- `services/site_registry.py` can enrich persisted `framework_type` through the detection service without embedding heuristics itself

### 2. Remote connections and synchronization

Stores, validates, tests, and later synchronizes optional remote sources into a local workspace suitable for scanning/auditing.

Current implemented sync stage:

- real remote-to-local download
- real local-to-remote upload
- adapter-defined sync include/exclude rules reusable by both sync directions
- persisted per-project selection between adapter-filtered sync and full sync
- reuses persisted `RemoteConnectionConfig`
- reuses the existing discoverable remote provider registry
- opens one reusable remote session per sync run, so listing/download or mkdir/upload share the same connection lifecycle
- returns typed sync results with structured success/failure details
- FTP/FTPS/SFTP/SCP providers normalize operational failures into `RemoteConnectionOperationError` subtypes before sync orchestration consumes them
- prepares the local workspace automatically when directories are missing
- prepares missing remote directories automatically before upload

Current UI behavior for sync mode:

- the project editor persists a per-project remote setting that selects adapter-filtered sync or full sync
- `ProjectSyncService` reads that persisted preference and resolves the effective sync scope outside the Kivy layer
- `FrameworkSyncScopeService` wraps adapter, `.gitignore`, and persisted-settings failures into typed sync-configuration errors before returning to presentation workflows
- if adapter, `.gitignore`, or persisted sync-scope settings resolution fails, `ProjectSyncService` returns a structured sync failure and the project editor keeps a usable fallback state with an explicit message
- the resolved scope can include localization-relevant paths and exclude framework-specific artifacts such as virtualenvs or bytecode caches
- the project editor renders the resolved rule catalog, allows enabling/disabling individual rules, and persists additional project-specific include/exclude overrides without moving scope logic into Kivy
- shared global sync rules, framework sync rules and the optional `use_gitignore_rules` toggle are persisted in SQLite for runtime sync scope resolution while the UI remains a typed editor of that persisted state
- general application settings persist `default_project_locale`, `default_compile_mo`, `default_use_external_translator`, `default_use_translation_cache`, `translation_cache_path`, `default_only_fuzzy`, `default_dry_run`, `default_stats_only`, `default_report_inconsistencies`, `default_scan_source_strings`, and `default_generate_source_entries` in a dedicated translation section; create-project flows seed their initial translation draft from those persisted values; the project editor keeps general-only fields separate from translation/remote/sync sections while preserving the draft across tab switches; and the pre-run translation popup can override `.mo` compilation, external-translator usage, translation-cache usage, source scanning, source-catalog generation, `only_fuzzy`, and execution-mode flags for the current execution

Not yet implemented in this stage:

- more granular selective-sync controls beyond the current filtered-vs-full project setting

Current concrete connection types:

- FTP
- explicit FTPS
- implicit FTPS
- SFTP
- SCP

Extension rule:

- new remote connection providers should be added as discoverable modules/classes in `infrastructure/remote_connections/`
- the runtime registry should discover them automatically instead of requiring manual registration lists

### 3. Shared PO processing

Responsible for:

- discovering `.po`
- extracting locales
- grouping families
- synchronizing existing translations
- reusing known translations
- optionally translating missing values
- optionally compiling `.mo`

This logic must remain reusable across framework adapters.

Current implemented PO stage:

- real PO discovery from a project workspace (`*.po` recursive)
- locale-family grouping by shared relative path, locale suffix, or canonical
  gettext locale directory
- gettext package layouts such as `locale/es/LC_MESSAGES/django.po`,
  `translations/es/LC_MESSAGES/messages.po`, and other
  `<locale>/LC_MESSAGES/<domain>.po` trees are normalized by using the locale
  directory as the locale and by grouping family keys across sibling locale
  directories
- WordPress language-pack layouts such as `text-domain-es_ES.po`,
  `text-domain-de_DE_formal.po`, and locale-only `es_ES.po` files are
  normalized with stable family keys so sibling locale variants are processed
  together
- exact selected-locale filtering when multiple locales are configured or chosen in the popup
- base-language expansion when only one locale is configured, so sibling regional variants are still processed together
- synchronization of missing entries between locale variants
- translation memory reuse across families for sibling variants of the same base language
- external translation provider integration through an infrastructure adapter
- optional persistent translation cache integration through an infrastructure adapter backed by `shelve`
- optional `only_fuzzy` mode that restricts external translation attempts to fuzzy gettext entries
- per-entry external-translation failures are collected with file/msgid attribution so processing can continue for the remaining PO entries
- cache open/read/write failures are wrapped into typed PO-processing cache errors before they reach the shared service boundary
- provider-level transport/protocol failures are wrapped into controlled PO translation errors before they reach the shared service
- provider configuration, transport/protocol, and invalid response failures use specific `POProcessingTranslationError` subtypes while remaining compatible with the shared PO workflow
- synchronization supports gettext identity by `msgctxt + msgid + msgid_plural`
- plural translations are synchronized when available in sibling variants
- plural translations can be generated by the external provider using the PO `nplurals` metadata
- hashtag-like slug tokens are skipped before external translation to avoid sending non-linguistic values such as `#tag1`
- persisted write-back to the same PO files after synchronization
- sibling `.mo` compilation after each persisted `.po` only when the effective project/run preference enables it
- framework-specific MO compilation strategy resolution after PO persistence; Django projects attempt `manage.py compilemessages` first and fall back to the shared `polib` compiler when Django compilation is unavailable, times out, or exits with an error
- optional `dry-run` mode that computes translation results without writing `.po` or `.mo`
- optional `stats-only` mode that computes workflow statistics without writing `.po` or `.mo`
- optional inconsistency reporting across locale variants during the same family run
- cache-hit versus provider-translation counters in the typed result so presentation can report where translations came from
- per-file MO compilation failures are collected with file/locale attribution so the workflow can finish without dropping the rest of the compiled catalogs
- typed service result with legacy-equivalent processing metrics: discovered files, found/processed families, total/missing/fuzzy entries, entries completed from initial sync, reused-from-other-variant count, cache/provider translation counts, sync-only skipped count, synchronized/translated/failing counts, compiled MO count, variant-difference details, failed-entry details, and failed-compilation details
- progress events expose completed-vs-total untranslated entries so the UI progress bar reflects resolved gettext lines instead of processed families
- UI workflow wiring through `ProjectWorkflowService.start_po_processing` without embedding PO logic in Kivy screens
- the visible Kivy action is now a generic `Translate` flow; the pre-run popup can override the selected locales and all effective translation toggles for that execution
- translation behavior is configured at three levels: general settings defaults, persisted project settings, and per-run popup overrides, including `only_fuzzy`, opt-in source scanning, and separate opt-in source-catalog generation

### 4. Framework adapters / plugins

Responsible for target-specific behavior such as:

- how to identify project type
- how to emit structured evidence and warnings for detection
- where to scan
- how to infer source roots
- how to extract database configuration
- how to discover framework conventions
- how to enrich findings with target-specific meaning

Examples:

- WordPress may parse `wp-config.php`
- Django may inspect `settings.py`, settings modules, or environment-backed settings
- Flask may rely on config modules, app factories, or environment conventions

Current concrete detection heuristics:

- WordPress: `wp-config.php`, `wp-content/`, `wp-includes/`, optional `wp-admin/`
- Django: `manage.py` plus `settings.py`, `wsgi.py`, or `asgi.py`, with optional `locale/`
- Flask: `app.py`, `wsgi.py`, factory markers, `babel.cfg`, and `translations/`

Extension rule:

- new adapters should be added as discoverable modules/classes in `adapters/`
- the runtime registry should discover them automatically instead of requiring manual registration lists

### 5. Source auditing

Responsible for dry-run scanning and PO comparison over source files such as:

- `.php`
- `.py`
- `.js`
- `.json`
- `.twig`
- `.tpl`
- `.html`
- `.jinja`
- other supported formats

for:

- hardcoded strings
- gettext/i18n calls missing from discovered `.po` catalogs
- localization candidates that are visible in source but not reflected in PO
  catalogs

Current implemented source-audit slice:

- source scanning is presented inside the Translation workflow; the
  `scan_source_strings` and `generate_source_entries` options are inherited
  from general settings into project settings and may be overridden by the
  pre-run Translate popup
- `domain/source_audit/` defines typed source locations, candidates, findings,
  missing-translation entries, summaries, and explicit scan errors
- `services/source_audit.py` orchestrates scanners and the shared PO repository
  without writing `.po`, translating entries, or compiling `.mo`
- `services/source_catalog_generation.py` applies reviewed missing entries
  through shared PO persistence, preserves existing translations, honors
  dry-run and stats-only, then delegates opt-in automatic translation to the
  existing shared PO-processing service so cache, provider, partial-failure,
  token-skip, and MO-compilation behavior remain centralized
- `services/po_catalog_destination.py` resolves one typed PO destination per
  locale: compatible existing catalogs win, followed by project override,
  framework default, and global default; missing catalogs are created only
  from an explicit policy with `allow_create`
- `infrastructure/settings.py` persists global and framework destination
  defaults in TOML, while `infrastructure/site_registry_sqlite.py` persists
  the optional project override
- `infrastructure/po_generation.py` isolates Django catalog preparation behind
  a strategy: Django runs bounded per-locale `manage.py makemessages` commands
  from the project root, while WordPress and Flask use shared PO insertion only
- `adapters/django_source_audit.py` detects Django gettext/gettext_lazy/`_`
  calls, `verbose_name`, `help_text`, and hardcoded template text
- `adapters/wordpress_source_audit.py` detects common WordPress gettext
  helpers and hardcoded PHP/template text
- `adapters/flask_source_audit.py` detects Flask/Babel gettext helpers and
  hardcoded Jinja text
- `adapters/javascript_source_audit.py` detects visible JavaScript strings
  while the shared false-positive policy skips URLs, selectors, slugs, IDs,
  class names, import paths, environment variable names, numbers, empty
  strings, tokens, and technical placeholders
- `ProjectWorkflowService.start_audit` maps the dry-run result into the
  source-scan summary rendered by Translation; Kivy screens still only render
  prepared state
- the background Translate entrypoint selects read-only scanning or typed
  generation; Kivy owns no parsing, persistence, subprocess, or compilation
  logic
- source scanning emits per-file progress snapshots through the
  background Translate callback; the WordPress scanner traverses and reads
  each accepted PHP/template source once before publishing its snapshot
- shared JavaScript source scanning uses cooperative incremental literal
  parsing for long assets, avoiding whole-line regex stalls without omitting
  accepted source files

### 6. Reporting

Responsible for rendering normalized findings and summaries into:

- Markdown
- JSON
- CSV
- optional generated fallback snippets

---

## Architectural boundaries

### Presentation must not own domain logic

Kivy screens/widgets should never directly implement:

- remote transport workflows
- SQLite queries
- parsing heuristics
- source scanners
- report formatting
- translation synchronization rules
- framework-specific extraction rules

The presentation layer may contain:

- typed screen state and workflow summaries
- typed settings sections and draft frontend settings
- Kivy-only runtime behavior such as applying theme palette tokens and window size
- a thin router for navigation state
- a presentation shell/controller that coordinates service contracts
- fake or mockable service bundles for local UI development and tests
- Kivy Garden `FileBrowser` wrappers for local filesystem path entry (directory listings for folder pickers use `filter_dirs` plus a directory-only filter; no SQL or transport logic in those widgets)

Frontend settings persistence remains behind the `SettingsService` contract and is now implemented at runtime through a TOML-backed infrastructure service. Kivy screens still edit typed drafts and delegate save/load/reset operations through the presentation shell.

The general settings flow now also owns:

- `database_directory`
- `database_filename`
- `sync_progress_log_limit`
- global sync rules shared by every project
- framework sync rules reused by projects of the same framework type
- the opt-in `.gitignore` exclusion toggle

The final SQLite path is resolved in infrastructure from typed settings. Widgets never compose the database path manually.
The final filtered sync scope is also resolved outside widgets by composing settings-level rules, adapter rules, `.gitignore` exclusions, and project overrides.

The project editor now also owns:

- a discoverable remote connection-type combo with an explicit "No Remote Connection" option
- an optional remote connection draft separate from the persisted site/project identity
- a "Test Connection" action that delegates to application services and renders structured results without opening network sessions from widgets; when SFTP/SCP reports `unknown_ssh_host_key`, the same host-key trust confirmation popup used by sync can be shown before re-testing with TOFU `known_hosts` handling
- a visible sync-scope catalog driven by typed presentation state
- project-level sync rule rows with enable/disable toggles and add/remove actions, while rule resolution and persistence stay behind services

The sync screen now also owns:

- rendering the structured result of real remote-to-local and local-to-remote sync workflows
- showing the synchronized file count and controlled error code when sync fails
- opening a dedicated progress window from Project Detail while either sync direction runs in background
- rendering the command log emitted by remote providers and local workspace operations
- truncating that command log to the latest configured `N` operations so large remote listings do not grow presentation state without bound
- showing an explicit SSH host-key trust confirmation popup when SFTP/SCP fails because the host is absent from `known_hosts`; strict verification remains the default, and trust-on-first-use host-key addition only runs after that confirmation
- staying presentation-only while services/providers own remote listing, download, and local filesystem writes
- surfacing remote connection and sync failures with operation, project, protocol, host, port, path, stable error-code, and transport-cause context instead of raw library messages such as generic SFTP `Failure`

The remote-provider contract now distinguishes clearly between:

- `open_session()` for a reusable connection lifecycle with state, listing, download, close, and controlled connect retry behavior
- `iter_remote_files()` for full incremental traversal
- `list_remote_files()` for bounded materialization only

Sync services must use `open_session()` for multi-file remote workflows. Provider-level `iter_remote_files()`, `list_remote_files()`, `download_file()`, `ensure_remote_directory()`, and `upload_file()` are compatibility/convenience paths for bounded or one-off calls, not the orchestration model for a full sync run. That keeps sync workflows stream-oriented, prevents accidental full-tree materialization from protocol-specific helper paths, and avoids reconnecting once per file.

SSH-backed providers must only yield regular files for download. Symlinks, sockets, device nodes, and other special remote entries are skipped with explicit progress log entries so sync does not fail later with opaque server responses for non-downloadable paths.

### Shared services must remain target-agnostic where feasible

Common services must not hardcode WordPress, Django, or Flask assumptions when those belong in adapters/plugins.

### Adapters must isolate framework behavior

Framework-specific discovery, config parsing, and conventions belong in adapter/plugin modules.

### Infrastructure must not format UI

Repositories, FTP clients, and scanner backends must return structured data rather than UI-ready text.

### Reporting must not discover data

Report modules must render findings produced by scanners/services, not scan files directly.

---

## Typical workflow: audit

1. User selects a site/project from the UI.
2. The presentation shell resolves the selected project context and invokes an application service contract.
3. The service resolves site configuration from SQLite.
4. The service loads the appropriate framework adapter/plugin.
5. The service scans the local working directory or synchronized copy.
6. Domain scanners and the adapter produce normalized findings.
7. Report services aggregate and export findings.
8. UI displays summary and export location.

---

## Typical workflow: PO sync/translation

1. User selects a site/project and locales.
2. The presentation shell invokes a PO processing service contract.
3. The service optionally asks the adapter for relevant scan roots or conventions.
4. The service discovers relevant `.po` files.
5. Files are grouped by family and locale.
6. Existing translations are synchronized across variants.
7. Missing entries are reused or translated through configured providers.
8. `.po` and optionally `.mo` outputs are written.
9. UI presents stats and outputs.

---

## Typical workflow: target-specific extraction

1. User selects a site/project.
2. UI or service resolves the project framework type.
3. `FrameworkDetectionService` asks the registry for the best adapter match and returns a typed result with evidence, relevant paths, config files, and warnings.
4. The matching adapter/plugin runs extraction logic.
5. Adapter returns normalized data for use by shared services.
6. Shared services continue from normalized contracts rather than raw framework-specific structures.

---

## Future-oriented architectural expectations

The repository should be able to evolve toward:

- multiple translation providers
- multiple storage backends if needed
- background job execution
- richer site/project metadata
- platform-aware packaging workflows
- additional framework adapters/plugins
- additional scanners

Any such change must preserve existing boundaries.

---

## Current frontend base

The current repository baseline includes a first Kivy frontend shell under `src/polyglot_site_translator/`.

Key responsibilities:

- `app.py` and `__main__.py` expose the graphical entrypoint.
- `app.py` applies safe runtime defaults only inside `create_kivy_app()`,
  before lazily importing Kivy-heavy modules; importing the public factory
  module itself does not mutate process configuration.
- `bootstrap.py` wires the presentation shell with injectable service contracts.
- `presentation/contracts.py` defines UI-facing protocols for project catalog and workflow actions.
- `presentation/view_models.py` defines typed dataclasses for dashboard, projects, project detail, sync, audit, and PO processing states.
- `presentation/frontend_shell.py` centralizes navigation-safe orchestration without embedding infrastructure logic in widgets.
- `presentation/frontend_shell.py` also surfaces recoverable unhandled runtime failures into typed UI state.
- `presentation/frontend_shell.py` now also owns the grouped application menu state and contextual route enabling.
- `presentation/runtime_wiring.py` is now limited to real runtime wiring for the graphical entrypoint.
- test doubles for implemented frontend workflows live in test-only support modules, not in production bundles under `src/`.
- `presentation/kivy/` contains thin `ScreenManager` wiring and screen classes that render already-prepared state.
- `presentation/kivy/app.py` installs runtime exception routing so uncaught foreground/background failures are converted into visible shell state whenever possible.
- `presentation/kivy/assets/fonts/` ships third-party icon fonts (for example **Material Icons**, Apache 2.0) inside the Python package so glyphs such as password visibility icons render consistently without relying on system emoji fonts; see `NOTICE.txt` in that directory.
- `presentation/contracts.py` now also defines a settings contract for frontend configuration workflows.
- `presentation/contracts.py` now also defines a project-registry management contract for create/edit flows.
- `presentation/view_models.py` now includes extensible settings sections and typed app/UI/Kivy settings.
- `presentation/view_models.py` now also includes typed project-editor section state plus SQLite location and translation-default settings fields.
- `presentation/kivy/screens/settings.py` exposes the initial configuration screen for frontend behavior using a sectioned layout and typed field metadata.
- `presentation/kivy/screens/project_editor.py` exposes a thin create/edit screen for site registry records, organized by project-setting sections while keeping orchestration in the shell.

Current site registry runtime flow:

1. `app.py` builds the default frontend services with TOML settings and a configured SQLite repository.
2. `ConfiguredSqliteSiteRegistryRepository` resolves the database location from persisted general settings.
3. `SqliteSiteRegistryRepository` ensures the schema and persists typed `RegisteredSite` records.
4. `SiteRegistryPresentationCatalogService` and `SiteRegistryPresentationManagementService` adapt CRUD use cases to UI-facing view models.
5. Kivy screens invoke the presentation shell only; they do not import or execute SQL.

---

## Dependency direction

Allowed:

Presentation -> Services -> Domain -> Infrastructure

Forbidden:

Infrastructure -> Presentation
Adapters -> Kivy UI
Kivy widgets -> Infrastructure internals
Domain models -> Presentation state
Infrastructure -> Kivy runtime types

---

## Workflow orchestration rules

Long-running workflows must:

- expose structured progress
- surface partial failures explicitly
- preserve deterministic state transitions
- avoid hidden background mutations
- tolerate interruption safely when possible
- avoid silent retries that mask operational failures

Remote synchronization and translation workflows should prefer resumable,
incremental, or bounded behavior when feasible.

---

## Infrastructure boundaries

Infrastructure modules must not:

- render UI state
- format user-facing summaries
- contain presentation workflow orchestration
- own adapter selection decisions
- depend on Kivy types or widgets

Infrastructure modules should:

- expose typed contracts
- normalize operational failures
- remain independently testable
- make resource lifecycles explicit with context managers or equivalent contracts

---

## Runtime and transaction-style consistency

Workflows that mutate multiple persistent resources or combine local persistence
with external side effects must define their consistency boundary explicitly.

Required:

- use atomic persistence patterns where partial writes would corrupt state
- keep irreversible external side effects outside persistence-critical sections
  unless an idempotency or compensation strategy exists
- document idempotency guards for sync, upload, translation-provider, and
  persistence workflows that may be retried
