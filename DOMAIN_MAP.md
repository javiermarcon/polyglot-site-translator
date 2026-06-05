# DOMAIN_MAP.md

## Purpose

This document maps the main functional domains of the repository and their boundaries.

---

## Operational domain ownership rules

Operational side effects must be owned by the correct domain.

Allowed:

- service orchestration through typed contracts
- infrastructure execution through explicit adapters/providers
- normalized workflow results
- explicit adapter contracts

Forbidden:

- presentation-driven destructive mutation
- direct infrastructure coupling between unrelated domains
- duplicated retry, timeout, pagination, or traversal policies across domains
- hidden side effects triggered by simple state rendering

Domain-specific ownership:

- Remote connections own transport/session operations and network failure
  normalization.
- Synchronization owns bounded traversal, upload/download orchestration, and
  partial-failure reporting.
- Shared translation services own PO workflow iteration, translation-provider
  coordination, and cache usage.
- Presentation owns rendering, user intent, progress display, and controlled
  workflow triggering.
- Presentation and service mappers own small, typed result-shaping helpers;
  they must not grow into high-complexity mixed orchestration/report builders.

## Domain 1: Site registry

### Responsibility

Manage the local record of sites or projects known to the application.

### Includes

- site/project name
- local workspace path
- framework type
- optional remote connection linkage
- persisted per-project sync-mode preference for adapter-filtered vs full remote sync
- persisted project-specific sync rule overrides layered on top of adapter defaults
- encrypted remote password persistence
- mandatory text validation shared by registry and remote-configuration services
- preferred locales
- persisted per-project `.mo` compilation preference
- persisted per-project external-translator preference
- persisted per-project translation-cache preference
- persisted per-project `only_fuzzy` preference
- persisted per-project `dry-run`, `stats-only`, and inconsistency-reporting preferences
- site-specific processing options
- active/inactive status

### Excludes

- UI rendering details
- raw screen state
- UI language catalog discovery and operator-facing copy translation
- report formatting
- SQLite path composition inside widgets

---

## Domain 2: Remote connections and synchronization

### Responsibility

Configure, validate, test, and later synchronize optional remote sources into local workspaces.

### Includes

- discoverable connection-type catalogs
- optional remote connection configs
- structured connection-test results
- reusable remote session contracts and session state
- typed sync direction and structured sync results
- typed adapter-defined sync include/exclude specs and explicit resolved sync scopes
- typed resolved rule catalogs used by the project editor
- persisted filtered-vs-full sync preference applied by sync services in both directions
- persisted per-project include/exclude overrides and per-rule enablement
- typed sync progress events and command-log reporting
- remote/local file discovery descriptors
- connection validation
- remote path handling
- download/upload sync orchestration
- framework-specific sync scope resolution
- shared global sync-rule settings
- shared framework-level sync-rule settings
- opt-in `.gitignore`-derived sync exclusions
- local target preparation

### Excludes

- UI widget logic
- report generation
- direct persistence concerns not related to remote operations

---

## Domain 3: Shared translation services

### Responsibility

Handle reusable localization and translation logic.

### Includes

- `.po` discovery
- locale extraction
- family grouping
- gettext `LC_MESSAGES` package layout normalization for domains such as
  Django's `django.po` and Flask-Babel's `messages.po`
- WordPress language-pack filename normalization for text-domain locale
  suffixes and locale-only PO filenames
- translation synchronization
- translation reuse
- optional translation provider use
- optional persistent translation-cache use
- optional `only_fuzzy`
- optional `.mo` compilation
- optional `dry-run`
- optional `stats-only`
- optional inconsistency reporting
- framework-specific MO compilation strategy selection after PO persistence,
  including Django `manage.py compilemessages` with shared compiler fallback

Current implemented slice:

- recursive workspace discovery of `.po` files
- grouping by family key, locale suffix, canonical gettext locale directory,
  and locale-only catalog filename
- exact locale-list selection with normalized comma-separated persistence
- base-language expansion when only one locale is configured
- synchronization of missing singular and plural entries between locale variants
- translation-memory reuse across files and families for sibling locales
- optional external translation through the shared provider contract
- optional persistent translation cache resolved from general settings and project/run toggles
- per-run override of external-translator usage, `only_fuzzy`, and execution modes from the presentation workflow
- sibling `.mo` compilation after persisted `.po` updates when enabled by the effective project/run preference
- Django projects try `manage.py compilemessages` for MO compilation and then
  fall back to the shared `polib` compiler if that command cannot complete
- typed processing summary for presentation workflows, including legacy-equivalent metrics for found/processed families, total/missing/fuzzy entries, initial-sync completions, reused-from-other-variant counts, cache-hit/provider counters, sync-only skips, variant-difference details, files written, and per-file MO compilation failures

### Excludes

- framework-specific configuration discovery
- UI concerns
- report rendering

---

## Domain 4: Framework adapters / plugins

### Responsibility

Encapsulate framework-specific conventions and extraction rules.

### Includes

- project type detection
- typed evidence, warnings, and relevant paths for matches or non-matches
- source-root conventions
- configuration-file parsing
- database configuration extraction
- framework-aware enrichment of findings

### Examples

- WordPress adapter parsing `wp-config.php`
- Django adapter resolving `settings.py` or related settings modules
- Flask adapter inspecting config modules or factory conventions

### Current concrete implementation

- ordered adapter registry with explicit ambiguity handling and package auto-discovery
- typed `FrameworkDetectionResult` values
- typed framework descriptors for selectors/catalogs
- WordPress detection via `wp-config.php`, `wp-content/`, `wp-includes/`, and optional `wp-admin/`
- Django detection via `manage.py` plus `settings.py`, `wsgi.py`, or `asgi.py`
- Flask detection via `app.py`, `wsgi.py`, factory markers, `babel.cfg`, and `translations/`

### Excludes

- shared PO logic
- report rendering
- UI behavior

---

## Domain 5: Source auditing

### Responsibility

Inspect source trees for localization-related issues, compare gettext
candidates against discovered PO catalogs, and explicitly apply reviewed
missing entries through shared PO persistence when requested.

### Includes

- PHP/Python/JS/template scanning
- typed per-file source-scan progress snapshots for observable background
  Translation preflights
- cooperative JavaScript literal parsing for long accepted assets without
  scanner-level source omission
- hardcoded string detection
- gettext/i18n call detection for Django, Flask, and WordPress
- missing PO-entry detection for gettext-wrapped source strings
- read-only reuse of shared PO discovery for comparison
- typed source locations, candidates, missing entries, findings, and summaries
- tested false-positive policy for URLs, slugs, selectors, IDs, class names,
  import paths, environment variable names, numbers, empty strings, tokens,
  and technical placeholders
- target-specific candidate discovery where relevant
- explicit second-stage generation of missing PO entries without overwriting
  existing translations
- typed PO catalog destination policies and resolution results
- destination precedence: compatible existing catalog, project override,
  framework default, then global default
- structured missing-destination errors instead of arbitrary path creation
- Django-specific bounded `manage.py makemessages` preparation behind a
  strategy, with shared insertion for WordPress and Flask
- dry-run generation that executes no writes, subprocesses, or MO compilation
- reuse of existing framework-aware MO compilation after persisted changes
- opt-in delegation of persisted missing entries to shared PO processing for
  cache reuse, token filtering, provider translation, and item-level failures
- stats-only generation that executes no writes, provider calls, subprocesses,
  cache writes, or MO compilation

### Excludes

- rendering reports
- remote connection logic
- UI behavior
- framework-specific automatic-translation implementations
- direct PO writes, subprocess execution, or compilation from presentation code

---

## Domain 6: Reporting

### Responsibility

Export normalized findings and summaries.

### Includes

- Markdown
- JSON
- CSV
- generated snippets
- grouped summaries

### Excludes

- scanning
- persistence
- UI orchestration

---

## Domain 7: Presentation

### Responsibility

Provide the graphical user experience through Kivy.

### Includes

- screens
- widgets
- local path browser widgets (Kivy Garden `FileBrowser` via `path_picker`, without embedding domain or persistence rules)
- navigation router
- selected-project UI context
- presentation shell/controller orchestration
- typed screen state and workflow summaries
- typed settings sections and editable draft settings
- user-triggered actions
- display of progress, summaries, errors, and outputs
- gettext-backed localization of visible UI copy, workflow summaries, adapter
  evidence, status labels, and metrics

### Excludes

- domain rules
- raw SQL
- remote sessions
- scanning heuristics
- report generation internals
- adapter extraction internals

---

## Domain 8: Persistence

### Responsibility

Store and retrieve application-owned data locally.

### Includes

- SQLite schema access
- repositories
- mapping between rows and models
- final database-path resolution from typed frontend settings
- `settings.toml` persistence for general app state and SQLite persistence for shared global/framework sync rules plus the `.gitignore` toggle
- local secret-key handling for encrypted persisted credentials

### Excludes

- UI-driven direct SQL
- scanner logic
- remote operations

---

## Boundary rules

- Presentation talks to services, not directly to domain internals or infrastructure internals.
- Presentation may use fake/mock service implementations for local shell development and tests, but those fakes must still respect the same contracts.
- Reporting consumes findings; it does not discover them.
- Persistence stores application data; it does not implement UI flows.
- Remote transport logic is infrastructure and must stay isolated behind service boundaries.
- Shared translation services and source auditing are related but distinct
  domains. Translation may opt into read-only source auditing and separately
  opt into source-catalog generation as preflights, while scanners and
  generation remain separate services.
- Framework adapters/plugins isolate target-specific behavior from shared services.

---

## Cross-domain interaction rules

Allowed:

- service orchestration
- typed contracts
- normalized workflow results
- explicit adapter contracts
- infrastructure access through owning services

Forbidden:

- presentation-driven cross-domain mutation
- direct infrastructure coupling between unrelated domains
- duplicated normalization rules across domains
- framework-specific rules inside shared services unless the shared service is
  explicitly an adapter boundary

---

## Ownership expectations

Translation services own:

- PO orchestration
- translation-memory reuse
- translation-provider coordination
- translation-cache coordination
- structured PO workflow results

Adapters own:

- framework conventions
- project detection
- target-specific extraction rules
- framework-specific sync rules
- adapter evidence and warnings

Presentation owns:

- rendering
- interaction
- confirmed project-registry deletion requests; services remove the local
  registry record and do not delete workspace files
- workflow triggering
- user-facing progress state
- controlled display of errors and partial results

Infrastructure owns:

- SQLite persistence
- filesystem operations
- remote provider sessions
- encryption/decryption
- provider-specific failure normalization
