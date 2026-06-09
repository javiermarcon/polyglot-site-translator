# REPO_MAP.md

## Repository purpose

This repository hosts a Kivy-based application for translation auditing, source scanning, site/project management, optional remote connections, framework-aware extraction, and report generation.

---

## Operational safety ownership

Operationally risky workflows must be easy to locate in the repository.

Relevant workflow owners:

- remote/session providers live under infrastructure remote-connection modules
- local workspace traversal and writes live under infrastructure sync modules
- sync orchestration lives under service modules
- PO processing orchestration lives under service/domain modules
- UI progress and rendering live under presentation modules

Test-support boundaries:

- dangerous workflow doubles, fakes, fixtures, and stubs must remain under
  tests, tests/support, features/steps, or equivalent test-only locations
- production runtime packages under src must not retain fake implementations
  once real workflows exist

Repository maps must be updated when a new operationally risky entrypoint is
added, including long-running tasks, background workflows, sync providers,
destructive maintenance scripts, or new external integrations.

## Expected top-level structure

This map describes the intended repository layout.
Update it whenever the structure changes.

### Root

- `src/`
  Main Python package(s) for the application.
  Current package: `polyglot_site_translator/`

- `tests/`
  Automated tests.
  Also contains repository-level quality scripts such as `run_docstring_audit.py` used to enforce
  structured docstrings across public and private symbols.

- `requirements/`
  Canonical dependency declaration directory.
  Runtime dependencies belong in `requirements/base.txt`.
  Dev/test-only dependencies belong in `requirements/dev.txt`.
  Optional Django compilemessages support is declared in
  `requirements/django.txt`.
  New third-party dependencies must not be introduced outside this strategy.

- `.github/`
  CI, automation, dependabot, repository workflows.

- `.gitignore`
  Ignore rules for Python, Kivy, build artifacts, caches, and local files.

- `pyproject.toml`
  Tooling configuration for linting, formatting, typing, and test integration.

- `LICENSE`
  Repository license.

- `README.md`
  English user/developer-facing operational documentation.

- `README_es.md`
  Spanish user/developer-facing operational documentation. Update this file
  alongside `README.md` whenever README alignment is required.

- `AGENTS.md`
  Operational rules for agents and contributors, including mandatory documentation alignment and dependency-declaration policy.

- `run_app.py`
  Local launcher for the src-layout application package without requiring editable installation.

---

## Expected `src/` responsibilities

Actual package naming may evolve, but responsibilities should remain clear.

Possible areas under `src/`:

- `app/` or equivalent
  - Kivy application bootstrap
  - screen registration
  - UI entrypoints

- `ui/`
  - Kivy screens
  - widgets
  - presentation glue only

Current frontend base:

- `polyglot_site_translator/app.py`
  Public Kivy app factory; factory execution applies safe Kivy runtime
  defaults before lazily importing Kivy-heavy modules, without import-time
  configuration mutation.

- `polyglot_site_translator/__main__.py`
  Executable GUI module.

- `polyglot_site_translator/bootstrap.py`
  Presentation-shell wiring and injectable service bundle assembly.

- `polyglot_site_translator/infrastructure/settings.py`
  TOML-backed settings persistence, validation, per-user config-path resolution, and persistence of general app settings such as the SQLite location plus translation defaults (`default_project_locale`, `default_compile_mo`, `default_use_external_translator`, `default_dry_run`, `default_stats_only`, `default_report_inconsistencies`, `default_scan_source_strings`, `default_generate_source_entries`) for new projects.

- `polyglot_site_translator/infrastructure/sync_scope_sqlite.py`
  SQLite-backed persistence for shared global/framework sync rules and the `use_gitignore_rules` toggle used by sync scope resolution.

- `polyglot_site_translator/infrastructure/sync_gitignore.py`
  Supported translation of `.gitignore` patterns into sync exclusions.

- `polyglot_site_translator/infrastructure/remote_connections/base.py`
  Shared provider and reusable-session base classes, structured remote-operation errors and subtypes, controlled connect retry behavior, bounded `list_remote_files()` materialization, and incremental traversal helpers.

- `polyglot_site_translator/infrastructure/database_location.py`
  Resolution and validation of the configured SQLite directory/filename into a final database path.

- `polyglot_site_translator/infrastructure/site_registry_sqlite.py`
  Real SQLite repository for the site registry, including schema setup, legacy FTP migration, related remote-connection persistence, persisted filtered-vs-full sync preference, persisted project sync-rule overrides, configured runtime wiring from settings, and typed wrapping for corrupted encrypted-secret reads.

- `polyglot_site_translator/infrastructure/site_secrets.py`
  Local reversible encryption helper used to store remote passwords encrypted at rest, with explicit decode/integrity failures mapped to typed persistence errors.

- `polyglot_site_translator/domain/remote_connections/`
  Typed remote-connection descriptors, configs, session state, test results, and provider/session contracts.

- `polyglot_site_translator/domain/sync/`
  Typed sync direction, remote/local file descriptors, summaries, results, and explicit sync errors.

- `polyglot_site_translator/domain/sync/scope.py`
  Typed adapter-owned sync include/exclude specs, project-level override models, resolved rule catalogs, filter matching rules, and explicit resolved-scope outcomes.

- `polyglot_site_translator/domain/framework_detection/`
  Typed framework-detection contracts, result models, and explicit ambiguity errors.

- `polyglot_site_translator/domain/site_registry/`
  Typed records, errors, locale handling, and mandatory text validation shared
  by registry and remote-configuration application services.
  Typed site registry models, repository contracts, and explicit domain errors.

- `polyglot_site_translator/adapters/`
  Discoverable adapter base class, dynamic adapter registry, and concrete WordPress, Django, and Flask project detectors.

- `polyglot_site_translator/services/framework_detection.py`
  Registry-backed framework detection orchestration with path validation, framework catalog exposure, and typed wrapping of adapter-registry runtime failures.

- `polyglot_site_translator/services/framework_sync_scope.py`
  Explicit resolution of global sync rules, framework-level settings rules, adapter-defined include/exclude rules, optional `.gitignore` exclusions, and persisted project overrides from the current framework type, without hardcoding framework paths in generic sync services or Kivy UI modules; failures in those external inputs are wrapped into typed sync-configuration errors.

- `polyglot_site_translator/services/site_registry.py`
  Site registry CRUD orchestration and validation independent from Kivy or SQLite details, with optional remote-connection integration and optional framework detection integration.

- `polyglot_site_translator/services/remote_connections.py`
  Validation, discoverable catalog exposure, and connection-test orchestration for remote connection providers.

- `polyglot_site_translator/services/project_sync.py`
  Bidirectional sync orchestration over the existing remote provider registry, including one reusable remote session per sync run, optional adapter-resolved sync scopes, typed results, controlled failures, and explicit handling of sync-scope resolution failures.

- `polyglot_site_translator/domain/po_processing/`
  Typed PO processing models, contracts, and explicit domain/infrastructure errors.

- `polyglot_site_translator/domain/source_audit/`
  Typed source-audit locations, candidates, missing entries, findings,
  summaries, explicit PO destination policies/results, contracts, and errors.

- `polyglot_site_translator/services/po_processing.py`
  Shared PO workflow orchestration for discovery, locale-family grouping, translation-memory reuse across families, optional persistent translation-cache reuse, cross-variant synchronization, optional external translation, optional `only_fuzzy`, optional `dry-run` / `stats-only` execution, optional inconsistency reporting, controlled `.mo` compilation with per-file failure collection, and legacy-equivalent processing metrics such as fuzzy counts, initial-sync completions, reused-from-other-variant counts, sync-only skips, and variant-difference details.

- `polyglot_site_translator/services/source_audit.py`
  Shared dry-run source-audit orchestration that delegates framework-specific
  scanning to adapter scanners, reuses PO discovery read-only, compares
  gettext-wrapped candidates against discovered PO entries, and returns typed
  hardcoded/missing-entry findings without modifying `.po` or `.mo` files.
  Its callback publishes source-discovery and per-file progress to the
  background Translate surface.

- `polyglot_site_translator/services/source_catalog_generation.py`
  Explicit second-stage source-audit mutation workflow. It appends reviewed
  missing gettext entries through shared PO persistence, honors dry-run and
  stats-only, and delegates opt-in automatic translation to shared PO
  processing for cache, provider, partial-failure, and framework-aware
  MO-compilation reuse.

- `polyglot_site_translator/services/po_catalog_destination.py`
  Side-effect-free PO destination resolution with existing-catalog reuse,
  explicit project/framework/global precedence, and structured failures.

- `polyglot_site_translator/adapters/*_source_audit.py`
  Django, Flask, WordPress, and shared JavaScript source-audit scanners plus
  a scanner registry and common false-positive policy for technical strings.
  WordPress scans each accepted PHP/template source with one traversal and one
  read. JavaScript literal parsing is incremental and cooperative so long
  assets do not starve the UI while Translate runs in the background.

- `polyglot_site_translator/infrastructure/po_compilation.py`
  Framework-aware PO-to-MO compilation strategies. The default strategy delegates
  to the shared repository compiler, while Django projects first execute
  `manage.py compilemessages` through a bounded argument-list subprocess and
  fall back to the shared `polib` compiler if the Django command cannot
  complete.

- `polyglot_site_translator/infrastructure/po_generation.py`
  Framework-aware catalog preparation strategies. Django executes bounded
  locale-specific `manage.py makemessages` commands from the project root;
  WordPress and Flask continue directly to shared PO insertion.

- `polyglot_site_translator/infrastructure/subprocess_commands.py`
  Shared bounded argument-vector subprocess execution with explicit working
  directory, timeout, and captured output for infrastructure strategies.

- `polyglot_site_translator/infrastructure/po_files.py`
  Real PO repository based on `polib` for reading/writing project PO catalogs,
  normalizing suffix-based, gettext `LC_MESSAGES`, WordPress text-domain, and
  locale-only PO layouts, creating explicitly authorized missing catalogs, and
  compiling sibling `.mo` files.

- `polyglot_site_translator/infrastructure/po_translation_cache_shelve.py`
  Persistent translation-cache adapter backed by the Python standard-library `shelve` store, isolated behind the shared PO translation-cache contract.

- `polyglot_site_translator/infrastructure/po_translator_googletrans.py`
  External translation-provider adapter for PO processing, isolated behind the shared PO translation contract, with typed wrapping of configuration, HTTP/protocol, and invalid-response failures.

- `polyglot_site_translator/infrastructure/remote_connections/`
  Discoverable FTP/FTPS/SFTP/SCP provider implementations, reusable transport sessions, typed operation failure normalization, and the runtime provider registry.

- `polyglot_site_translator/infrastructure/sync_local.py`
  Local workspace directory creation, local file discovery/reads, and downloaded-file persistence for sync workflows.

- `polyglot_site_translator/presentation/contracts.py`
  UI-facing service protocols, including frontend settings operations and project-registry create/edit flows.

- `polyglot_site_translator/presentation/view_models.py`
  Typed dataclasses for dashboard, project list/detail, sync, audit, translation workflow state, settings, translation defaults, translation-run option payloads, and project-editor section/sync-rule state.

- `polyglot_site_translator/presentation/workflow_summary_builders.py`
  Pure presentation mappers for PO-processing and source-catalog generation
  summaries. These helpers keep service orchestration modules below high-risk
  complexity.

- `polyglot_site_translator/presentation/ui_localization.py`
  Gettext-backed presentation localization helpers, including packaged catalog
  discovery, dynamic UI-language option building, validation of supported
  language codes, the active translation used by Kivy widgets, and
  presentation-boundary translation of visible dynamic UI summaries.

- `polyglot_site_translator/presentation/locale/`
  Packaged UI gettext catalogs. Each language lives under
  `<language>/LC_MESSAGES/polyglot_site_translator.po` with a compiled sibling
  `.mo`; adding a new language there makes it available in the UI-language
  selector after packaging.

- `polyglot_site_translator/presentation/frontend_shell.py`
  Navigation menu state, settings editing, project editor orchestration, project-editor preview refreshes, sync background execution state, route-safe CRUD wiring, and visible surfacing of recoverable unhandled runtime failures independent from Kivy rendering.

- `polyglot_site_translator/presentation/runtime_wiring.py`
  Default runtime wiring for the real TOML + SQLite-backed frontend services. This module must not keep fake bundles for workflows that already have production implementations.

- `tests/support/frontend_doubles.py`
  Test-only frontend stubs/in-memory doubles for shell navigation, settings, and still-unfinished workflow behavior. Use these from tests and BDD steps instead of shipping fake bundles in `src/`.

- `polyglot_site_translator/presentation/kivy/`
  Thin Kivy `ScreenManager`, screens, and reusable widget area.

- `polyglot_site_translator/presentation/kivy/app.py`
  Thin Kivy `App` wrapper that applies runtime settings and installs global exception routing for main thread, worker threads, and Kivy callbacks.

- `polyglot_site_translator/presentation/kivy/theme.py`
  Runtime theme palette tokens and active theme selection for the Kivy frontend.

- `polyglot_site_translator/presentation/kivy/design_tokens.py`
  Centralized spacing, typography, radius, elevation, and component-size constants.

- `polyglot_site_translator/presentation/kivy/widgets/surfaces.py`
  Reusable card, panel, section, and status-surface widgets.

- `polyglot_site_translator/presentation/kivy/widgets/actions.py`
  Reusable primary, secondary, destructive, and icon-button styling helpers.

- `polyglot_site_translator/presentation/kivy/widgets/confirmation_dialog.py`
  Reusable Kivy confirmation popup for destructive actions such as removing a
  project from the local registry.

- `polyglot_site_translator/presentation/kivy/widgets/forms.py`
  Reusable labeled field rows, help text, validation messages, and grouped form sections.

- `polyglot_site_translator/presentation/kivy/settings_layout.py`
  Responsive layout rules for the settings screen so compact windows switch to a usable stacked layout.

- `polyglot_site_translator/presentation/kivy/screens/settings.py`
  Extensible settings screen with editable App / UI / Kivy settings, a real `Translation Settings` section for default locale plus default `.mo` compilation, external-translator usage, translation-cache defaults/path, read-only source scanning, separate source-catalog generation, `only_fuzzy`, `dry-run`, `stats-only`, and inconsistency reporting inheritance, and general sync-rule administration for global rules, framework rules, and `.gitignore` integration.

- `polyglot_site_translator/presentation/kivy/screens/project_editor.py`
  Thin create/edit screen for site registry records driven entirely by typed presentation state, including sectioned project settings where `General` only owns non-translation/non-remote/non-sync fields, inherited translation defaults for create flows, the persisted per-project `Compile MO Files`, `Use External Translator`, `Use Translation Cache`, `Only Fuzzy Entries`, `Dry-run`, `Stats Only`, and `Report Inconsistencies` preferences, draft preservation while switching sections, the discoverable remote connection selector, the persisted "Use Adapter Sync Filters" switch, the visible sync-scope catalog, per-rule toggles, project-level rule editing, and the "Test Connection" action. Labeled inputs, spinners, and the remote password row are built via `site_editor_form.py` so create and edit stay aligned.

- `polyglot_site_translator/presentation/kivy/site_editor_form.py`
  Shared Kivy helpers for the project editor form (create and edit use the same screen): text inputs, spinners, field cards, remote password with visibility toggle, and `find_option_label` / `find_option_value` for spinner option lists (also used by the settings screen).

- `polyglot_site_translator/presentation/kivy/widgets/sync_progress_popup.py`
  Dedicated Kivy popup that renders background sync progress and a bounded command-log output without moving remote work into widgets.

- `polyglot_site_translator/presentation/kivy/widgets/path_picker.py`
  Kivy Garden `FileBrowser`-backed modal picker and path-input rows for local filesystem paths (for example project `local_path` and SQLite directory/filename fields). Directory pickers use a filter so listings show folders only, plus disabled filename/filter fields to keep that mode consistent.

- `polyglot_site_translator/presentation/kivy/widgets/ssh_host_key_trust_dialog.py`
  Shared confirmation popup for trusting an unknown SSH host key (`known_hosts` TOFU), used by the sync progress window and the project editor connection test.

- `polyglot_site_translator/presentation/kivy/assets/fonts/`
  Bundled **Material Icons** font (Apache 2.0, see ``NOTICE.txt`` in that folder) so icon glyphs render the same on every platform without relying on system emoji fonts.

- `polyglot_site_translator/presentation/kivy/widgets/password_visibility.py`
  Horizontal layout that pairs a masked ``TextInput`` with a Material Icons toggle (visibility / visibility_off codepoints) using the packaged ``MaterialIcons-Regular.ttf``.

- `services/`
  - use-case orchestration
  - audit flows
  - translation flows
  - FTP sync flows
  - site/project management flows
  - workflow mappers split into cohesive helpers before high-risk complexity

- `domain/`
  - models
  - findings
  - PO grouping/sync concepts
  - classification logic
  - shared contracts

- `adapters/` or `plugins/`
  - WordPress-specific behavior
  - Django-specific behavior
  - Flask-specific behavior
  - future framework-specific modules

- `infrastructure/`
  - SQLite repositories
  - FTP client adapters
  - filesystem access
  - translation provider adapters

- `reporting/`
  - Markdown output
  - JSON output
  - CSV output
  - generated snippets

- `config/`
  - settings
  - constants
  - tool wiring as needed

---

## `tests/` layout

Recommended structure:

- `tests/unit/`
- `tests/integration/`
- `tests/fixtures/`

Current frontend coverage:

- `tests/unit/presentation/`
- `tests/integration/presentation/`
- `tests/unit/infrastructure/test_remote_sync_providers.py`
- `tests/unit/infrastructure/test_site_secrets.py`
- `tests/unit/infrastructure/test_sqlite_site_registry_repository.py`
- `tests/unit/infrastructure/test_sync_local_workspace.py`
- `tests/unit/adapters/test_adapter_common.py`
- `tests/unit/adapters/test_framework_detection_registry.py`
- `tests/unit/adapters/test_wordpress_adapter.py`
- `tests/unit/adapters/test_django_adapter.py`
- `tests/unit/adapters/test_flask_adapter.py`
- `tests/unit/services/test_framework_detection_service.py`
- `tests/unit/services/test_project_sync_service.py`
- `tests/unit/services/test_framework_sync_scope_service.py`
- `tests/unit/presentation/test_site_registry_services.py`
- `tests/unit/presentation/test_sync_workflow_services.py`
- `tests/integration/presentation/test_project_editor_screen_runtime.py`
- `tests/integration/presentation/test_site_registry_flow.py`
- `tests/integration/presentation/test_framework_detection_flow.py`
- `tests/integration/presentation/test_sync_flow.py`
- `tests/unit/infrastructure/test_remote_connection_registry.py`
- `tests/unit/services/test_remote_connection_service.py`
- `tests/integration/presentation/test_remote_connection_editor_flow.py`
- `features/presentation/site_registry.feature`
- `features/presentation/framework_detection.feature`
- `features/presentation/remote_connections.feature`
- `features/presentation/sync.feature`
- `features/presentation/sync_filters.feature`
- `features/presentation/po_processing.feature`
- `features/steps/po_processing_steps.py`
- `features/steps/decorators.py`
  Typed adapters around Behave's runtime-provided step decorators, shared by
  all BDD step modules.
- `features/steps/resources.py`
  Scenario-scoped temporary-directory creation with explicit Behave cleanup
  registration.
- `tests/unit/services/test_po_processing_service.py`
- `tests/unit/test_source_quality_guardrails.py`
  Regression coverage for source import ordering that is intentionally
  stricter than the default linter configuration.
- `.pre-commit-config.yaml` and `.github/workflows/ci.yml`
  Repository-wide quality entrypoints, including Ruff/mypy validation and
  full Pylint analysis across `src`, `tests`, and BDD steps.

If UI tests are added, they should remain isolated and clearly labeled.

---

## `requirements/`

Recommended split:

- `requirements/base.txt`
- `requirements/dev.txt`
- `requirements/production.txt` if truly needed later
- `requirements/android.txt` if packaging-specific dependencies become necessary

Treat this directory as the single source of truth for declared third-party dependencies.
Do not add Python standard-library modules here.
Keep this map updated if the strategy changes.

---

## Where to add new code

### New UI screen

Add under the UI/presentation package and wire it from the app entrypoint.
Update:

- `ARCHITECTURE.md`
- `REPO_MAP.md`
- `CODEBASE_ENTRYPOINTS.md`

### New shared service

Add under services/domain as appropriate.
Update:

- `ARCHITECTURE.md`
- `DOMAIN_MAP.md`
- `CODEBASE_ENTRYPOINTS.md`
- tests

### New framework adapter/plugin

Add under `adapters/` or `plugins/`.
Update:

- `ARCHITECTURE.md`
- `DOMAIN_MAP.md`
- `CODEBASE_ENTRYPOINTS.md`
- `ARCHITECTURE_DECISIONS.md` if the extension model changed
- tests

### New persistence/repository module

Add under infrastructure/persistence.
Update:

- `ARCHITECTURE.md`
- `REPO_MAP.md`
- tests

### New report format

Add under reporting.
Update:

- `ARCHITECTURE.md`
- `CODEBASE_ENTRYPOINTS.md`
- tests
- `ARCHITECTURE_GUARDRAILS.md` if new rules are needed

---

## Repository hygiene expectations

Any structural change must keep:

- module responsibilities explicit
- documentation aligned
- tests discoverable
- entrypoints documented

Current BDD frontend coverage lives in:

- `features/presentation/`
- `features/steps/`

---

## Layering expectations

The repository structure is intentionally layered.

Presentation modules must not:

- directly perform filesystem IO
- directly access SQLite
- directly call remote providers
- directly parse PO files
- directly invoke translation providers
- own adapter discovery or framework-specific parsing

Infrastructure modules must not:

- render UI state
- contain presentation workflow orchestration
- contain Kivy dependencies
- format user-facing summaries

Service modules should:

- orchestrate workflows
- coordinate domain and infrastructure contracts
- expose typed results for presentation
- keep expensive work visible and testable

---

## Test-support boundaries

Test doubles, fixtures, stubs, and fake workflows must remain under:

- `tests/`
- `tests/support/`
- `features/steps/`

Production runtime packages under `src/` must not retain fake implementations
once real workflows exist. Runtime fakes are acceptable only for explicitly
unfinished workflows and must be documented as temporary limitations.
