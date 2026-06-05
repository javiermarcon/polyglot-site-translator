# ARCHITECTURE_DECISIONS.md

## Purpose

This document records important architectural decisions and their rationale.
Update it when significant design decisions are added, reversed, or refined.

---

## AD-001: Kivy as the primary UI technology

**Decision**
Use Kivy as the graphical UI framework.

**Why**
The project targets a cross-platform graphical workflow and may evolve toward Linux, Windows, macOS, and Android-adjacent packaging paths.

**Implications**

- UI concerns must remain isolated from domain/infrastructure concerns.
- Packaging constraints may influence dependency choices.
- Some tooling must remain platform-aware.

---

## AD-002: Virtualenv-first development workflow

**Decision**
Use `venv` as the primary local development strategy instead of Docker-first development.

**Why**
Kivy, native dependencies, graphical toolchains, and packaging-oriented workflows are easier to manage directly on the host system during development.

**Implications**

- Docker is optional, not the primary development path.
- CI remains important for linting, typing, and testing consistency.
- Host setup documentation matters.

---

## AD-003: SQLite for local site registry

**Decision**
Store site/project metadata locally in SQLite.

**Why**
The application needs a lightweight embedded database for site definitions, paths, FTP settings, framework type, and related metadata without external services.

**Implications**

- Persistence logic must be centralized.
- Schema changes must remain explicit and testable.
- UI must not talk to SQLite directly.
- Project deletion is a registry operation only: UI confirmation removes the
  local SQLite record through services and deliberately leaves workspace files
  untouched.

---

## AD-004: FTP support as infrastructure, not UI logic

**Decision**
FTP download/synchronization is treated as infrastructure accessed through services.

**Why**
FTP behavior is operational and testable, but should not be embedded into screens/widgets.

**Implications**

- FTP client behavior should be mockable.
- Services orchestrate FTP workflows.
- UI receives structured results.

---

## AD-005: Preserve PO processing as a shared domain capability

**Decision**
`.po` synchronization/translation capabilities remain a first-class shared subsystem.

**Why**
PO handling is useful across multiple frameworks and should not be tied to a single target type.

**Implications**

- PO logic should be preserved and modularized.
- UI should invoke it through services, not inline code.
- Tests must protect previous useful behavior.
- Framework adapters may guide discovery, but should not reimplement shared PO logic.
- External translators must stay behind provider contracts so the shared workflow does not depend directly on a concrete API client.

---

## AD-005b: Framework-specific MO compilation behind shared contracts

**Decision**
Resolve MO compilation through framework-specific strategies after PO
persistence. Django projects attempt `manage.py compilemessages` first, while
other frameworks keep the shared repository compiler. If Django compilation
fails, times out, or cannot start, the workflow falls back to the shared
`polib` compiler.

**Why**
Django projects can require Django's own locale-domain and settings-aware
compilation behavior. The shared PO workflow still has to support WordPress,
Flask, and framework-agnostic workspaces, so the Django-specific behavior must
stay behind an explicit strategy boundary instead of hardcoding subprocess
rules into shared PO orchestration.

**Implications**

- `POProcessingService` resolves a compilation strategy from the site's
  framework type after `.po` persistence.
- Django `compilemessages` execution must use an argument-list subprocess,
  explicit working directory, timeout, and concrete error handling.
- The shared `polib` compiler remains the fallback and the default for
  non-Django projects.
- Tests must cover strategy selection, Django command invocation, and fallback.

---

## AD-005c: PO catalog layout normalization remains shared and data-driven

**Decision**
Normalize common gettext catalog path conventions in the shared PO repository
instead of creating per-framework PO discovery services for the same file
format.

**Why**
Django, Flask-Babel, and WordPress all store gettext PO files, but they encode
locales differently: canonical gettext trees use
`<locale>/LC_MESSAGES/<domain>.po`, WordPress language packs commonly use
`text-domain-locale.po`, and some language-pack files are named only by locale.
These conventions are PO catalog layout concerns, not UI behavior or separate
framework extraction logic.

**Implications**

- `PolibPOCatalogRepository` owns locale extraction and family-key
  normalization for supported PO filename/path conventions.
- Framework adapters may still own framework detection, sync filters,
  configuration parsing, and non-PO extraction rules.
- Tests must cover Django, Flask-Babel, WordPress text-domain, and locale-only
  PO layout variants through unit tests and the visible PO workflow.

---

## AD-006: Use pluggable framework adapters

**Decision**
Framework-specific behavior is implemented through adapters, plugins, or subclasses rather than embedded into shared services.

**Why**
The project is no longer WordPress-only. WordPress, Django, Flask, and future targets have different configuration, source layout, and data-discovery rules.

**Implications**

- Shared services must remain target-agnostic where possible.
- A stable contract is needed between adapters and services.
- Tests must cover both shared behavior and adapter-specific behavior.
- Adapter selection should be centralized in a registry/resolver instead of spread through `if/elif` chains.
- Ambiguous multi-match detection should fail explicitly instead of silently picking an arbitrary framework.
- New adapters should be discoverable by convention from the adapters package instead of requiring manual runtime registration lists.

---

## AD-007: Source auditing expands beyond `.po`

**Decision**
The project supports a first source-audit stage beyond gettext files. The
stage scans source and templates, compares gettext-wrapped candidates against
discovered PO catalogs, and returns typed dry-run findings without writing
`.po`, translating entries, or compiling `.mo`.

**Why**
Real-world localization issues also exist in PHP, Python, JS, JSON, templates, framework configuration, builder-managed content, and misused gettext patterns.

**Implications**

- Findings must have typed representations.
- Scanners must be composable and extensible.
- Framework-specific scanning rules belong in adapter scanner modules, while
  PO comparison stays in the shared source-audit service.
- The first production scanners cover Django, Flask, WordPress, and shared
  JavaScript visible strings with a shared false-positive policy for technical
  literals.
- Reporting must work over normalized findings.

---

## AD-007b: Apply reviewed source findings through shared PO persistence

**Decision**
Source-audit generation is an explicit second-stage workflow. It appends
reviewed missing gettext entries through the shared PO repository without
overwriting existing translations. Django catalog preparation is isolated in
a framework-specific strategy that attempts bounded per-locale
`manage.py makemessages` commands before shared insertion. WordPress and Flask
use shared insertion directly.
Catalog destination selection is a dedicated shared resolver. It reuses an
existing compatible catalog first, then evaluates explicit configuration with
`project override > framework default > global default` precedence. WordPress
and Flask may create a missing catalog only from an explicit policy that
allows creation. Django continues to prefer `makemessages`; it never invents a
path outside Django extraction or explicit configuration.

**Why**
Scanning and mutation need separate operator-configurable modes inside the
background `Translate` workflow. Django extraction has framework-specific
subprocess semantics, while gettext entry persistence
and optional MO compilation are shared capabilities that must not be
duplicated.

**Implications**

- Dry-run executes no catalog writes, `makemessages`, or MO compilation.
- Django subprocesses use argument lists, project-root working directories,
  explicit timeouts, and typed command results.
- A Django extraction failure is reported without discarding a possible shared
  insertion result.
- Existing MO compilation strategies remain the only compilation path after
  successful writes.
- Dry-run resolves and reports destination previews without creating catalogs.
- Unresolved destinations return typed selection errors listing evaluated
  configuration sources.
- Kivy screens trigger the workflow and render typed summaries only.

---

## AD-007c: Reuse PO processing for optional source-audit translation

**Decision**
Persisted source-audit entries may be translated automatically only when the
effective project or run opts in. Source-catalog generation delegates that work
to the existing shared PO-processing service instead of implementing a second
provider or cache loop.

**Why**
Translation cache reuse, token filtering, item-level provider failures,
framework-aware MO compilation, and execution flags already belong to the
shared PO workflow. Reusing it keeps framework scanners and catalog generation
focused on their own responsibilities.

**Implications**

- Global defaults, project flags, and optional execution overrides resolve
  before source generation delegates to PO processing.
- `dry-run` and `stats-only` execute no PO writes, provider calls, cache writes,
  `makemessages`, or MO compilation.
- Partial provider failures remain typed per-item failures and do not discard
  successfully generated entries.
- Django, WordPress, and Flask share translation behavior after their
  framework-specific catalog preparation.

---

## AD-007d: Treat source scanning as an opt-in Translation preflight

**Decision**
Source scanning and reviewed source-catalog generation are exposed inside the
Translation workspace instead of as a separate Audit screen. The
`scan_source_strings` and `generate_source_entries` follow the existing
translation inheritance levels: general TOML default, persisted project
preference, and pre-run Translate popup override.

**Why**
Finding missing source strings is part of preparing catalogs for translation.
Keeping the operator workflow together avoids an independent UI path while
preserving scanner and generation service boundaries.

**Implications**

- Translation runs read-only source scanning only when its effective toggle is
  enabled, and persists findings only when generation is also enabled.
- The preflight disables translation-provider and MO-compilation effects, then
  leaves those effects to the regular PO pipeline exactly once.
- Source scanning and generation run through the existing background
  Translation entrypoint; Kivy does not expose synchronous scanner callbacks.
- Framework scanners publish per-file snapshots through that
  background callback so long preflights remain observable in the Translation
  progress surface.
- Shared JavaScript scanning avoids whole-line regex parsing for source
  literals and yields cooperatively while scanning long assets so the existing
  background Translate workflow does not starve the UI event loop.

---

## AD-008: Reporting is a separate subsystem

**Decision**
Report generation is implemented separately from scanning and persistence.

**Why**
Markdown, CSV, JSON, and future outputs have different concerns and should not leak into scanner code.

**Implications**

- Findings must be normalized before rendering.
- New formats require dedicated tests.
- UI should consume summaries, not formatting internals.

---

## AD-009: Documentation is part of the architecture

**Decision**
Repository governance documents are mandatory and must evolve with the code.

**Why**
This project is intended to be extended iteratively, including by coding agents. Without active architectural documentation, drift becomes likely.

**Implications**

- Structural changes require doc updates in the same patch.
- New modules/services/adapters need repository map updates.
- Agent behavior is constrained by repo docs.

---

## AD-010: Frontend shell depends on contracts and typed presentation models

**Decision**
Introduce a presentation shell between Kivy widgets and application services, using typed view models and explicit UI-facing service protocols.

**Why**
The repository needs a usable Kivy base and must support incremental replacement of fake services with real infrastructure. A presentation shell allows the UI to evolve without coupling widgets to SQLite, TOML persistence, FTP, or future adapter implementations.

**Implications**

- Screens stay thin and render precomputed state.
- Navigation and selected-project context live outside widgets.
- Fake in-memory services can drive BDD and unit tests.
- Future real services can replace fakes through dependency injection without rewriting the frontend structure.

---

## AD-011: Frontend settings use an extensible section-based contract

**Decision**
Model frontend configuration through a dedicated settings contract, typed settings view models, and a section-based settings screen.

**Why**
The current task only needs App / UI / Kivy settings, but the repository will later need settings for translation, adapters, FTP, reporting, and broader system behavior. A section-based contract avoids hardcoding the screen around a single future-incompatible form.

**Implications**

- Settings persistence remains behind a dedicated service contract.
- The Kivy screen edits a typed draft and delegates saving/resetting to the presentation shell.
- Future settings sections can extend the same structure without rewriting navigation or mixing persistence into widgets.

---

## AD-012: SQLite location is configured through general settings and resolved in infrastructure

**Decision**
Store `database_directory` and `database_filename` in the general frontend settings, then resolve the final SQLite path in infrastructure.

**Why**
The application needs a user-configurable SQLite location without teaching widgets how to build paths or where the database lives on disk.

**Implications**

- Kivy screens edit only typed settings fields.
- `TomlSettingsService` persists the configured directory and filename.
- `resolve_sqlite_database_location()` owns normalization and final path composition.
- Runtime site registry wiring can change storage location without rewriting screens or the presentation shell.

---

## AD-013: Remote connections are optional, typed, and discoverable

**Decision**
Store remote connection settings separately from the core site/project record, and resolve concrete connection types through a discoverable provider registry.

**Why**
Not every project needs remote access, and future targets must not assume FTP-only transport or require manual registration when a new provider is added.

**Implications**

- `SiteProject` identity and `RemoteConnectionConfig` persistence remain separate.
- UI selectors must be populated from the discoverable catalog instead of hardcoded lists.
- A "No Remote Connection" option is first-class and valid.
- Connection testing must return structured results and stay behind services/infrastructure boundaries.
- Legacy `ftp_*` persistence needs controlled migration without decrypting stored ciphertext during the move.

---

## AD-014: Sync reuses the existing remote provider registry

**Decision**
Implement real sync as a dedicated service that reuses the existing discoverable remote connection providers instead of creating a second registry or parallel provider system.

**Why**
The repository already has typed optional remote connections and a discoverable provider model. Reusing that base keeps transport resolution centralized, avoids duplicate extension points, and prepares the system for later bidirectional sync without pushing network or filesystem behavior into Kivy.

**Implications**

- Sync direction, summaries, results, remote file descriptors, and errors need explicit typed models.
- Presentation triggers sync through services and renders structured results; widgets do not open sockets or touch the filesystem directly.
- Remote providers now own connection testing plus transport-specific listing/download/upload behavior.
- Multi-file sync must use a reusable remote session opened from the provider instead of reconnecting for each file.
- Local workspace preparation and file writes stay in infrastructure, separate from presentation and domain logic.
- Later stages can add new sync directions and richer controls without replacing the provider registry.

---

## AD-017: Local-to-remote upload extends the existing sync service and session contracts

**Decision**
Implement `local -> remote` as an extension of the existing `ProjectSyncService`, `LocalSyncWorkspace`, and reusable remote-session contracts instead of creating a second upload-only workflow stack.

**Why**
The repository already has typed sync models, reusable provider sessions, bounded progress logs, and presentation wiring for background sync execution. Extending that base keeps both sync directions symmetrical, preserves OCP for transport providers, and avoids duplicating retry, connection lifecycle, or popup orchestration logic.

**Implications**

- `domain/sync` now models both remote and local file descriptors plus bidirectional counters.
- `LocalSyncWorkspace` owns local file discovery and reads for upload workflows.
- Remote sessions must expose explicit directory-creation and upload operations in addition to listing/download.
- The project-detail screen reuses the same popup and shell orchestration for both sync directions.
- Selective/full sync controls in the UI remain future work.

---

## AD-018: Framework adapters own reusable sync include/exclude rules

**Decision**
Define sync include/exclude rules on framework adapters and resolve them through a dedicated service instead of hardcoding framework paths inside `ProjectSyncService` or Kivy screens.

**Why**
WordPress, Django, and Flask care about different localization-relevant paths and different framework-specific artifacts that should be excluded from sync. Keeping those rules in adapter-owned contracts preserves OCP, lets future adapters add includes/excludes without modifying shared sync orchestration, and makes the same resolved scope reusable for both `remote -> local` and `local -> remote`.

**Implications**

- `BaseFrameworkAdapter` and the framework-adapter contract now expose a scope with include and exclude rules.
- `FrameworkSyncScopeService` returns an explicit `ResolvedSyncScope` with statuses such as `filtered`, `no_filters`, `framework_unresolved`, and `adapter_unavailable`.
- `ProjectSyncService` can resolve the effective scope from the persisted remote-config preference and applies it symmetrically to download and upload workflows.
- The project editor persists a per-project `Use Adapter Sync Filters` choice, while scope resolution itself still stays outside the Kivy layer.

---

## AD-019: Project-specific sync rule overrides are persisted and edited through presentation state

**Decision**
Persist project-specific sync rule overrides separately from adapter defaults, and expose them to the UI through typed editor state instead of letting Kivy compute or store scope logic on its own.

**Why**
Adapters need framework-level defaults, but real projects also need local overrides such as custom localization folders or disabled exclusions. Those overrides must survive SQLite round-trips and must not move business logic into widgets.

**Implications**

- `RemoteConnectionFlags` now persists project-level sync rule overrides alongside the filtered-vs-full preference.
- SQLite stores those overrides in a dedicated related table instead of flattening them into widget state or generic settings.
- `FrameworkSyncScopeService` composes adapter rules with persisted project overrides and returns a visible catalog of resolved rules.
- The project editor shows that catalog, toggles rule enablement, and adds/removes project rules by rebuilding typed drafts through presentation services.
- `ProjectSyncService` keeps consuming only the resolved scope; it does not know about Kivy widgets or how the editor is rendered.

---

## AD-020: Compose filtered sync scope from global, framework, project, and optional `.gitignore` layers

**Decision**
Persist shared sync rules in SQLite at two levels, `global` and `framework`, and let `FrameworkSyncScopeService` compose them with adapter defaults, project overrides, and optional `.gitignore`-derived exclusions.

**Why**
Project-local overrides are necessary but insufficient. Real operators also need repository-wide exclusions such as `.git`, reusable framework presets beyond adapter code defaults, and optional alignment with `.gitignore` without pushing parser logic into Kivy or `ProjectSyncService`.

**Implications**

- SQLite now persists global sync rules, framework sync rules, and `use_gitignore_rules` for the sync runtime.
- `settings.toml` continues to persist general app state and the SQLite location, while shared sync scope data is loaded from the configured database.
- the settings screen exposes ABM for those rules, but Kivy still only edits typed drafts.
- `.gitignore` support is explicit and opt-in instead of a silent implicit behavior.

---

## AD-021: Reimplement legacy PO synchronization as a modular shared service

**Decision**
Implement the first real PO-processing slice as typed domain + service + infrastructure modules, and wire it through `ProjectWorkflowService.start_po_processing`.

**Why**
Legacy `traducir.py` mixed discovery, synchronization, translation-provider calls, cache, CLI, and output concerns in one script. The current architecture needs reusable PO behavior without coupling presentation to parsing or file IO.

**Implications**

- PO discovery and persistence are isolated in `infrastructure/po_files.py`.
- Shared synchronization rules live in `services/po_processing.py` and are framework-agnostic.
- The first slice focuses on discovery, family grouping, and synchronization of missing entries (including plurals) between locale variants.
- External translation API calls, persistent cache, and `.mo` compilation remain future stages.

---

## AD-015: Long-running sync runs in background and reports typed progress events

**Decision**
Run project sync from the frontend through a background thread and drive the UI from typed progress events plus a dedicated sync-progress popup.

**Why**
Remote sync can block on FTP/SFTP/SSH I/O. Running that workflow directly in a Kivy callback freezes the UI, which is not acceptable for an operator-facing desktop app.

**Implications**

- Kivy widgets remain presentation-only and do not execute remote I/O directly.
- The presentation shell owns background orchestration state for sync execution.
- Application and infrastructure layers emit typed progress events and command-log entries that the popup can render.
- The Project Detail action opens a progress window instead of blocking the current screen while the workflow runs.

---

## AD-016: Remote sync uses reusable provider sessions

**Decision**
Remote providers expose `open_session()` for sync workflows. A session owns connect, list, download, close, connection state, and controlled retry behavior for connection establishment.

**Why**
Listing once and reconnecting for every downloaded file is fragile, slow, and hard to reason about when FTP/SFTP/SCP transports fail mid-run. A single session-level abstraction makes lifecycle, state, close behavior, progress commands, and retry policy explicit while keeping transport details outside services and widgets.

**Implications**

- `ProjectSyncService` opens one session for a remote-to-local sync run and reuses it for listing and every file download.
- FTP, FTPS, SFTP, and SCP providers implement the same session contract.
- Provider convenience methods remain available for bounded materialization or one-off operations, but they must delegate through sessions.
- Transport errors are normalized into structured remote-operation errors where possible; widgets only render typed progress and final sync results.

---

## AD-017: Kivy Garden FileBrowser for local path picking

**Decision**
Use the `kivy-garden.filebrowser` `FileBrowser` widget (declared in `requirements/base.txt`) for filesystem pickers in the Kivy UI instead of embedding only the stock `FileChooserListView`.

**Why**
The garden widget provides a clearer layout (shortcuts, list/icon tabs, integrated actions) while still delegating to the same `FileChooserController` semantics (`dirselect`, `filters`, `filter_dirs`).

**Implications**

- Directory-only workflows (for example project `local_path` and SQLite directory) combine `dirselect=True`, `filter_dirs=True`, and a callable filter that keeps directory entries in the listing so regular files are not offered as first-class picks.
- File picking for SQLite filename continues to use the same widget in file-selection mode without that listing restriction.
- The dependency must remain explicit under `requirements/` and mypy may ignore missing stubs for `kivy_garden.filebrowser` via `pyproject.toml` overrides.

---

## AD-018: Gettext catalogs for presentation localization

**Decision**
Use packaged gettext `.po` and `.mo` catalogs for operator-facing Kivy UI
strings, with English as the default language and a dynamic settings selector
derived from the catalogs that are present in the package.

**Why**
The UI language setting must affect visible application copy without embedding
translation dictionaries or hardcoded language lists in Kivy screens. Gettext
keeps source strings reviewable, allows translators to add languages by adding
catalogs, and lets reusable widgets translate static labels without moving
domain, persistence, FTP, or PO-processing behavior into the UI layer.

**Implications**

- Presentation owns UI copy and catalog discovery.
- Kivy screens and widgets must call the presentation localization helper or
  route static copy through reusable widgets that do so.
- Presentation summaries, adapter evidence rendered in the UI, status labels,
  and workflow metrics must be translated at the presentation boundary before
  display.
- Settings validation accepts only languages with packaged compiled catalogs.
- New languages require a `.po` file and compiled `.mo` file under
  `presentation/locale/<language>/LC_MESSAGES/`.
- The gettext catalogs localize the application UI only; project PO-processing
  services remain a separate domain capability.

---

## AD-020: Typed operational failures across infrastructure boundaries

**Decision**
Normalize filesystem, SQLite, remote transport, translation-provider, and
adapter failures into typed repository/domain-specific exceptions or structured
workflow results before they reach presentation code.

**Why**
Raw infrastructure exceptions leak implementation details into presentation and
orchestration layers and make workflow recovery inconsistent.

**Implications**

- Infrastructure adapters must wrap operational failures.
- Presentation workflows should consume typed failures or structured results.
- Tests must validate failure normalization behavior.
- New integrations must define explicit operational failure contracts.

---

## AD-021: Explicit orchestration over hidden lazy behavior

**Decision**
Keep expensive workflows explicit in orchestration layers instead of hiding them
behind properties, rendering helpers, import-time initialization, or implicit
lazy behavior.

**Why**
The repository combines filesystem traversal, PO processing, synchronization,
translation providers, persistence, and UI rendering. Hidden expensive behavior
is difficult to reason about and destabilizes performance.

**Implications**

- Expensive operations stay visible in services.
- Rendering helpers must avoid hidden IO.
- Caching must remain explicit and testable.
- Orchestration flows remain observable and independently testable.

---

## AD-020: Operational safety is an architectural constraint

**Decision**
Operationally risky behavior must be bounded, observable, cancellable when
practical, and owned by explicit service or infrastructure boundaries.

**Why**
The repository performs filesystem traversal, remote synchronization, translation
provider calls, SQLite persistence, PO processing, and Kivy UI orchestration.
AI agents and contributors can easily introduce infinite loops, retry storms,
hidden background tasks, or destructive automation unless those constraints are
part of the architecture.

**Implications**

- Long-running workflows must expose progress or structured state.
- Retries and polling must be bounded.
- Destructive operations require explicit scoping and confirmation gates.
- Infrastructure errors must be normalized before reaching presentation.
- Tests must cover timeout, retry exhaustion, cancellation, and partial-failure
  paths when relevant.
- Documentation must identify new operationally risky entrypoints.

---

## AD-022: Entrypoint initialization and stateless-method quality gates

**Decision**
Apply configuration-sensitive runtime defaults inside explicit entrypoint
factories before lazy imports, and validate production source for resumed
imports after executable module statements and unclassified stateless methods.

**Why**
Import-time environment mutation is an implicit side effect and can force
configuration before callers or tests can choose it. Instance-independent
methods obscure ownership unless they are explicit helpers or deliberate
contract overrides.

**Implications**

- Importing `polyglot_site_translator.app` does not mutate Kivy configuration.
- `create_kivy_app()` applies its Kivy file-log default immediately before
  lazily loading the Kivy application class.
- Stateless helpers use `@staticmethod`; implementations retained as instance
  contract methods use `@typing.override`.
- Pre-commit runs the import-order regression guardrail and Ruff preview
  `PLR6301` over all repository Python code.
- Pylint is run repository-wide with all enabled checks, with Kivy runtime
  event members (`bind` and `setter`) declared explicitly and global design
  ceilings recorded in `pyproject.toml`; duplication remains enabled so common
  ownership must be extracted rather than waived.
- DeepSource security and complexity findings are treated as design feedback:
  Python calls must avoid `shell=` keywords, and high-risk cyclomatic
  complexity must be reduced through cohesive helpers rather than suppressed.
