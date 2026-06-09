# AI_CONTEXT.md

## Repository summary

This repository contains a Kivy-based application for localization workflows across multiple frameworks and site/application types.

It combines:

- site registration
- SQLite persistence
- optional remote connection management and testing
- FTP/FTPS/SFTP/SCP download/synchronization
- shared translation services
- source auditing
- framework-specific adapters
- report generation

The project is intended to remain cross-platform friendly and maintainable over time.

---

## What matters most

When changing this codebase, prioritize:

1. separation of concerns
2. explicit typing
3. testability
4. framework-agnostic shared services
5. isolated framework-specific adapters
6. Kivy UI thinness
7. explicit error handling
8. documentation consistency

---

## Operational safety priorities

Future changes must treat operational safety as a first-class constraint.

Prefer:

- bounded loops
- bounded retries
- visible progress for long-running workflows
- typed partial-failure results
- explicit cancellation or timeout behavior
- incremental processing for filesystem, remote, and PO workflows
- dry-run support for destructive workflows
- explicit infrastructure/service ownership for side effects

Avoid:

- hidden background behavior
- uncontrolled polling
- silent retry storms
- unbounded remote pagination
- unbounded filesystem traversal
- direct IO from Kivy rendering code
- destructive operations without confirmation gates

## Conceptual domains

- **Site registry**: local records for managed sites
- **Remote connections**: optional typed remote configs and connection tests
- **FTP sync**: remote site download/update workflows
- **Common translation services**: PO discovery, sync, translation, compilation, reporting-ready outputs
- **Framework adapters**: WordPress, Django, Flask, and future target-specific discovery/parsing rules
- **Source auditing**: scan code/templates/assets for localization issues
- **Reporting**: turn normalized findings into usable outputs
- **Presentation**: Kivy screens and user interactions

---

## Practical rules for future changes

- Keep the Kivy layer thin.
- Push business/domain logic into services and dedicated modules.
- Push IO/integration concerns into infrastructure modules.
- Keep translation providers behind explicit contracts and infrastructure adapters.
- Model findings and important records explicitly.
- Keep shared services framework-agnostic when feasible.
- Put target-specific rules into adapters/plugins.
- Add tests with every meaningful feature or bugfix.
- Update architectural docs whenever structure or flows change.
- Keep `README.md` in English and `README_es.md` in Spanish, and update both
  when user/developer-facing behavior changes.
- Keep docstrings multi-line and structured for public and private symbols; the repository now
  validates that requirement with a dedicated docstring audit script in addition to Ruff and mypy.

---

## Expected implementation style

- small modules
- typed models
- explicit services
- clean repository boundaries
- separate reporting layer
- pluggable adapter architecture
- repository documentation kept current

---

## Common mistakes to avoid

- embedding FTP logic in screens
- hardcoding remote connection types in widgets
- embedding SQL in views/widgets
- generating reports inside scanners
- hardcoding WordPress assumptions in shared modules
- adding new target frameworks without adapter boundaries
- adding new formats without tests
- changing architecture without updating docs

---

## Entry points to inspect first

Before making changes, inspect at least:

- the main application entrypoint
- the presentation shell / router
- service orchestration modules
- framework adapter interfaces/registries
- domain models/findings
- persistence layer
- existing tests
- `ARCHITECTURE.md`
- `REPO_MAP.md`
- `CODEBASE_ENTRYPOINTS.md`

---

## Development workflow summary

This repository follows a strict BDD + TDD workflow:

1. define the use case
2. define acceptance criteria
3. write BDD scenarios
4. write unit/integration tests
5. confirm tests fail
6. implement the minimum code
7. refactor after reaching green
8. update docs if architecture or contracts changed

Agents must not skip directly to implementation for non-trivial functionality.

Static validation must include the source import-order regression test and
`python -m ruff check --preview --select PLR6301 .`.
Static validation must include full Pylint analysis with Kivy's dynamically
provided event members declared explicitly:
`python -m pylint --generated-members=bind,setter src tests features/steps`.
Pylint design thresholds are explicit repository-wide caps in
`pyproject.toml`; they do not disable diagnostics, and duplicate-code remains
an enforced refactoring signal.

---

## Current frontend baseline

The current Kivy frontend base is organized around:

- `polyglot_site_translator/app.py` as the public GUI factory
- `polyglot_site_translator/app.py` applies safe Kivy environment defaults only
  when its factory runs, before lazily importing the Kivy application class;
  importing the module is side-effect free
- `polyglot_site_translator/bootstrap.py` for shell wiring
- `polyglot_site_translator/presentation/frontend_shell.py` for stateful UI orchestration
- `polyglot_site_translator/presentation/contracts.py` for UI-facing protocols
- `polyglot_site_translator/presentation/view_models.py` for typed screen state
- `polyglot_site_translator/presentation/ui_localization.py` for gettext
  catalog discovery, active UI translation, and dynamic language options
- `polyglot_site_translator/presentation/runtime_wiring.py` for default real runtime service wiring
  (TOML settings + SQLite site registry); test doubles live under `tests/support/`
- `polyglot_site_translator/presentation/kivy/` for thin screen rendering
- `polyglot_site_translator/presentation/kivy/widgets/path_picker.py` for Kivy Garden `FileBrowser` path entry (directory listings can be folder-only; still no domain or SQL in that module)

The frontend baseline now also includes:

- an extensible settings screen
- a dedicated settings contract for frontend configuration
- typed App / UI / Kivy settings state
- typed translation defaults inside the settings flow, including the default locale, default `.mo`-compilation preference, and default external-translator preference inherited by new project drafts
- runtime-level exception routing so uncaught thread/callback failures become visible shell state when recovery is possible
- typed wrapping of framework-detection, sync-scope, provider-transport, and persisted-secret decoding failures before they reach Kivy callbacks
- workflow-by-workflow hardening should prefer typed adapter/infrastructure failures over leaked raw transport, decoding, sqlite, or registry exceptions
- the PO workflow persists `.po` changes first and then compiles sibling `.mo` catalogs, collecting file-level compilation failures into typed workflow results instead of aborting the entire run
- MO compilation is resolved through framework-specific strategies; Django sites
  attempt `manage.py compilemessages` through a bounded subprocess and fall back
  to the shared `polib` compiler if the Django command fails or cannot run
- source-audit catalog mutation is an explicit second-stage workflow: reviewed
  missing gettext entries are appended through shared PO persistence, Django
  preparation attempts bounded per-locale `manage.py makemessages`, and dry-run
  skips writes, subprocesses, and MO compilation
- PO destination resolution is explicit and side-effect-free: compatible
  existing catalogs win, then project override, framework default, and global
  default; missing catalogs require a policy with `allow_create`
- source-audit automatic translation is an opt-in third-stage continuation:
  after insertion it reuses shared PO processing for cache, provider,
  item-level failures, token filtering, and optional framework-aware MO
  compilation; dry-run and stats-only skip all mutation and provider calls
- TOML-backed frontend settings persistence for runtime configuration
- persisted global sync rules and framework sync rules in general settings
- explicit `.gitignore` integration for filtered sync resolution
- test-only frontend doubles under `tests/support/frontend_doubles.py` for isolated
  shell/settings scenarios
- a grouped application menu that separates workspace, operations, and system navigation
- a Kivy runtime theme module for light/dark palette application
- gettext-backed UI localization with English as the default language and
  selectable languages discovered from packaged `.po`/`.mo` catalogs
- runtime application of saved window size and theme mode after successful settings saves
- startup loading of persisted theme, window size, and safe remembered screens
- responsive settings layout rules so narrow windows switch to a stacked compact layout
- a first real `site_registry` subsystem backed by SQLite
- confirmed deletion of project registry entries from the Projects screen;
  workspace files are not removed and Kivy delegates the mutation to the shell
  and registry service
- a real optional `remote_connections` subsystem with a discoverable provider registry
- explicit domain models, contracts, and errors for site registry CRUD
- explicit typed descriptors and structured connection-test results for remote connections
- SQLite repository resolution from persisted `database_directory` and `database_filename`
- persisted `sync_progress_log_limit` for the sync progress popup
- a thin project editor screen for create/edit flows through the presentation shell
- a sectioned project editor workflow so project configuration is grouped like the general settings screen
- the `General` project-editor section now owns only general metadata not covered by the translation, remote, or sync tabs, and switching tabs must preserve the in-progress draft
- a discoverable remote connection combo with a "No Remote Connection" option
- an editor-level "Test Connection" action delegated through presentation/application services
- an explicit SSH host-key trust popup during sync for unknown SFTP/SCP hosts, with strict verification on by default and TOFU auto-add only after user confirmation
- encrypted-at-rest remote passwords through a local key file stored alongside app config
- migration of legacy `ftp_*` columns into a related remote-connection table without decrypting stored ciphertext during migration
- a real bidirectional sync service that reuses the discoverable remote provider registry
- reusable remote provider sessions with explicit state for connect/list/download/upload/close across a full sync run
- remote connection tests and sync failures report operation/project/protocol/host/port/path-specific errors instead of raw generic transport messages
- FTP/FTPS/SFTP/SCP providers should keep operational failures under typed `RemoteConnectionOperationError` subtypes before project sync consumes them
- typed sync direction, remote file descriptors, summaries, results, and controlled sync errors
- typed sync progress events used to drive a background execution popup in the frontend
- local workspace preparation, local file discovery/reads, and file writes isolated in infrastructure for sync workflows
- a dedicated sync progress window opened from Project Detail so download/upload transfers do not block the Kivy UI thread
- a bounded sync command log that keeps only the latest configured operations in memory
- incremental remote sync downloads so large FTP/SFTP trees can begin writing local files before remote discovery fully completes
- incremental local-to-remote uploads with automatic remote directory preparation and one reusable remote session per sync run
- adapter-owned sync include/exclude specs plus an explicit scope-resolution service reused by both sync directions
- current adapters expose framework-specific includes and exclusions for WordPress, Django, and Flask without hardcoding those rules in generic sync services or Kivy widgets
- `FrameworkSyncScopeService` now composes global settings rules, framework settings rules, adapter defaults, project overrides, and optional `.gitignore` exclusions
- the remote project configuration now persists whether sync should use adapter filters or full sync
- the project editor only captures that preference; `ProjectSyncService` and `FrameworkSyncScopeService` resolve the effective behavior outside the Kivy layer
- sync-scope resolution failures are surfaced as structured workflow/editor failures instead of falling through as raw adapter/gitignore/settings exceptions
- framework-detection service entrypoints likewise wrap adapter-registry runtime failures before catalog/detail workflows consume them
- the project editor now also renders the resolved sync-rule catalog and captures project-level include/exclude overrides, but rule composition and persistence still stay in services/infrastructure
- a real adapter registry for framework detection with typed results
- dynamic adapter discovery from the `adapters/` package at runtime
- concrete WordPress, Django, and Flask detection adapters
- project-detail enrichment that shows framework detection evidence or warnings without moving heuristics into Kivy
- a first real shared translation workflow for discovery, locale-family grouping, cross-variant synchronization of missing entries, optional external translation, and optional `.mo` compilation
- PO discovery supports suffix-based catalogs such as `messages-es_ES.po`,
  canonical gettext package catalogs such as
  `locale/es/LC_MESSAGES/django.po` and
  `translations/es/LC_MESSAGES/messages.po`, WordPress text-domain language
  packs such as `shop-checkout-es_ES.po`, and locale-only PO files such as
  `es_ES.po`
- the project detail screen exposes that workflow as a generic `Translate`
  action, and the pre-run popup can override locales, read-only source
  scanning, separate source-catalog generation, `.mo` compilation,
  external-translator usage, translation-cache usage, `only_fuzzy`, `dry-run`,
  `stats-only`, and inconsistency reporting for the current execution
- the audit workflow now has a first production source-audit dry-run stage:
  framework detection selects Django, Flask, or WordPress source scanners;
  shared JavaScript scanning can run for any project; the service compares
  gettext-wrapped candidates against discovered PO msgids and reports
  hardcoded or missing-entry findings without writing `.po`, translating, or
  compiling `.mo`
- source scanning publishes per-file snapshots through the background
  Translate progress callback; WordPress scans each accepted PHP/template
  source with one traversal and one read
- JavaScript source scan must use cooperative incremental literal parsing for
  long assets instead of whole-line regex parsing or scanner-level omission
- the visible translation summary now mirrors the legacy `ProcessStats` granularity, including found vs processed families, fuzzy counts, reused-from-other-variant counts, sync-only skips, and variant-difference details
- those translation toggles now exist at three levels: general defaults,
  persisted project settings, and per-run popup overrides; read-only source
  scanning and mutating source-catalog generation are separate opt-in
  Translation preflight controls, and the cache storage path itself is defined
  globally in settings TOML
- typed PO-processing results surfaced through the presentation workflow service
- external PO translation providers should distinguish configuration, transport/protocol, and response-shape failures with typed PO translation errors
- `polib`-backed PO repository wiring in runtime frontend services (instead of fixed preview placeholders)

When extending the frontend, keep new behavior behind those boundaries unless the architecture docs are intentionally updated.

Quality-sensitive implementation rules:

- stateless helpers are `@staticmethod`
- intentional implementations of inherited instance contracts use
  `@typing.override` when no instance state is otherwise needed
- validation includes the import-order regression test and Ruff preview
  `PLR6301` for all repository Python code
- validation includes full Pylint analysis over source, tests, and BDD steps;
  `bind` and `setter` are declared as runtime-provided Kivy members
- validation treats DeepSource-style `shell=` call keywords and high-risk
  cyclomatic complexity as defects to fix through naming and helper extraction

---

## Ownership philosophy

The repository is organized around explicit ownership boundaries.

Presentation owns:

- rendering
- navigation
- user interaction
- workflow triggering
- user-facing progress and error state

Services own:

- orchestration
- workflow coordination
- validation sequencing
- adapter dispatch
- translation/sync/audit workflow composition

Domain layers own:

- typed models
- business rules
- normalization
- workflow contracts
- explicit domain errors

Infrastructure owns:

- persistence
- filesystem IO
- transport integration
- encryption/decryption
- external providers
- failure normalization around operational dependencies

---

## Workflow efficiency expectations

The repository must avoid repeated expensive operations inside loops.

Examples:

- repeated filesystem reads
- repeated SQLite queries
- repeated PO parsing
- repeated adapter discovery
- repeated remote provider reconnects
- repeated translation-cache loads
- repeated expensive UI summary rebuilding

Expensive operations should be:

- batched
- reused
- cached behind explicit contracts
- orchestrated in service layers
- surfaced through structured progress when long-running
