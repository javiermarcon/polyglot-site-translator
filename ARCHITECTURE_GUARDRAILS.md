# ARCHITECTURE_GUARDRAILS.md

## Purpose

These guardrails define architectural limits that should not be crossed casually.
They protect maintainability, testability, future extensibility, and target-framework modularity.

---

## Core guardrails

### 1. Do not mix UI and domain logic

Kivy screens, widgets, and callbacks must not implement:

- FTP logic
- SQLite queries
- PO parsing
- report rendering
- hardcoded string detection
- gettext analysis
- framework-specific extraction logic

### 2. Do not mix shared services and adapter logic

Shared services detect, orchestrate, normalize, and persist common behaviors.
Framework adapters encapsulate target-specific conventions and discovery rules.
Do not blur that boundary.

### 3. Do not mix scanning and reporting

Scanners detect findings.
Reporters render findings.
They must remain separate.

### 4. Do not duplicate heuristics

String detection, classification, path inference, and framework-specific conventions must be centralized.
Locale selection rules, locale normalization, translation-memory reuse, and translation-provider invocation rules must also stay centralized.

Source-audit generation must reuse shared PO processing for optional automatic
translation. It must not introduce a parallel provider loop, cache policy,
token-filter policy, or MO-compilation path.

Source-audit generation must resolve PO destinations through the shared
destination resolver. WordPress and Flask must not invent missing catalog
locations; creation requires an explicit project, framework, or global policy
with `allow_create`.

Source scanning and source-catalog generation are separate opt-in Translation
preflight controls. Presentation may select those options and render typed
summaries, but Kivy code must not invoke scanners, PO repositories, or
framework commands directly or expose synchronous scanner callbacks.

### 5. Do not add output formats without tests

Any new export/report format must come with tests.

### 6. Do not add scanners without classification integration

A new scanner must integrate with the finding model and be reflected in docs and tests.

### 7. Do not spread SQL across the codebase

SQLite access must remain centralized.

### 8. Do not spread FTP behavior across the codebase

FTP connection logic, download logic, and path normalization must remain centralized.

### 8b. Do not hardcode remote connection catalogs in the UI

Connection-type selectors must be loaded from the discoverable remote connection registry through services.
Do not duplicate the supported connection list across widgets, screens, or tests that can consume the typed catalog.

### 8c. Do not hardcode UI language catalogs in screens

UI language selectors must be derived from packaged gettext catalogs through
the presentation localization helper. Kivy screens and widgets must not keep
parallel language lists or inline translation dictionaries.

### 9. Do not change entrypoints silently

If CLI, service entrypoints, UI navigation entrypoints, or adapter registration points change:

- update tests
- update docs
- update `CODEBASE_ENTRYPOINTS.md`

Runtime entrypoint modules must not mutate process configuration during import
and then resume runtime imports. A public factory may apply documented defaults
before lazily loading configuration-sensitive runtime modules.

### 10. Do not bypass the presentation shell from Kivy screens

Screens and widgets must use the presentation shell or another explicit presentation boundary for:

- navigation
- selected-project context
- controlled error display
- workflow invocation

Do not call repositories, FTP clients, scanners, PO processors, or adapter internals directly from Kivy widgets.

---

## Operational Safety Guardrails

### Loop and retry safety

Forbidden:

- `while True` without explicit bounded exit conditions
- infinite polling loops
- unbounded recursive retry flows
- retry loops without maximum retry limits
- loops that depend on external state without timeout protection
- background loops without cancellation handling
- busy-wait loops
- recursive workflows without explicit depth protection

Rules:

- all retry flows must define explicit retry limits
- polling flows must define timeout, backoff, and cancellation behavior
- long-running loops must expose progress visibility
- daemon/background loops must support graceful shutdown
- recursive workflows must define maximum depth or termination guarantees

### Resource consumption safety

Forbidden:

- loading unbounded datasets fully into memory
- unbounded filesystem traversal
- unbounded remote pagination
- reading entire large files when streaming is practical
- repeated expensive IO inside loops when batching is possible

Rules:

- prefer streaming and incremental processing
- batch expensive operations
- document intentionally large materializations
- define chunk sizes for large workflows
- keep expensive operations visible in orchestration layers

### Concurrency and async safety

Forbidden:

- fire-and-forget tasks without observability
- orphaned asyncio tasks
- hidden thread spawning
- shared mutable cross-workflow state
- async workflows without cancellation or timeout handling

Rules:

- background tasks must emit observable failures
- concurrent state mutation must remain explicit
- retries must preserve idempotency
- task/session lifecycle must be visible and testable
- Python call keywords must not be named `shell`; UI dependency injection and
  process abstractions need specific names that do not resemble subprocess
  shell execution.

### Static analysis risk safety

Rules:

- Presentation mappers and workflow orchestrators must split optional sections
  into cohesive helpers before static analyzers classify them as high-risk
  cyclomatic complexity.
- DeepSource high-risk complexity and shell-keyword security findings must be
  fixed in code or protected with regression tests, not silenced.

### Destructive operation safety

Forbidden without explicit human confirmation:

- recursive deletion operations
- destructive migrations
- bulk filesystem deletion
- irreversible data transformations
- mass update/delete operations without filters
- bucket-wide or remote-tree-wide object deletion
- automatic schema drops
- force-push or history-rewrite workflows

Rules:

- destructive workflows must support dry-run mode when feasible
- destructive scripts must log affected targets before execution
- irreversible operations must remain explicit and reviewable
- destructive operations must be covered by targeted tests when practical

### Hidden IO safety

Forbidden:

- filesystem traversal inside simple property accessors
- implicit SQLite access during rendering
- remote provider access during UI rendering
- implicit PO parsing inside view-model getters
- hidden network calls during widget refresh

Rules:

- expensive operations must remain explicit
- orchestration layers own expensive workflows
- UI rendering must consume prepared state

## Documentation guardrails

When any of the following change, update docs in the same patch:

### New module or package

Update:

- `REPO_MAP.md`
- `ARCHITECTURE.md`

### New subsystem/domain boundary

Update:

- `DOMAIN_MAP.md`
- `ARCHITECTURE.md`
- `ARCHITECTURE_DECISIONS.md`

### New adapter/plugin or adapter contract change

Update:

- `ARCHITECTURE.md`
- `DOMAIN_MAP.md`
- `REPO_MAP.md`
- `CODEBASE_ENTRYPOINTS.md`
- `ARCHITECTURE_DECISIONS.md` if the extension model changed

### New workflow or entrypoint

Update:

- `CODEBASE_ENTRYPOINTS.md`
- `AI_CONTEXT.md`

### New rules or development constraints

Update:

- `AGENTS.md`
- `STYLE.md`
- `TESTING.md` if validation-related

### User/developer-facing behavior or workflow documentation

Update both:

- `README.md` in English
- `README_es.md` in Spanish

---

## Code-quality guardrails

- No `except Exception`
- No giant multipurpose classes
- No hidden destructive sync behavior
- No silent fallback that masks operational failures
- No Python `assert` statements outside pytest tests
- No instance attributes introduced outside class constructors
- No hardcoded temporary filesystem paths in tests or BDD steps
- No protected-member access across class boundaries
- No mutable global runtime state for presentation or service behavior
- No executable module-level initialization between runtime imports
- No instance-independent production methods left unclassified: use
  `@staticmethod` for stateless helpers and `@typing.override` for inherited
  instance contracts
- No unguarded `next()` calls without a fallback or explicit failure path
- No untyped public APIs without justification
- No undocumented APIs or behaviorally significant helpers, public or private, without
  justification
- No one-line placeholder docstrings for classes, functions, or methods; structured multi-line
  docstrings are required for public and private symbols when they carry behavior.
- No bypassing repository/service boundaries from UI code
- No hardcoded WordPress-only assumptions in shared modules

---

## Change review checklist

Before concluding a non-trivial change, verify:

- boundaries are still respected
- logic is not duplicated
- docs are updated
- tests exist for the changed behavior
- code remains type-checkable
- code and docs still satisfy PEP8, PEP257, PEP484, Ruff, and mypy expectations explicitly
- full Pylint validation still passes across source, tests, and BDD steps
  without per-file exclusions or disabled diagnostic classes
- the UI layer did not absorb infrastructure concerns
- framework-specific rules remain isolated behind adapters/plugins

---

## Process guardrails

### Do not implement behavior before acceptance and test coverage exist

Non-trivial features must begin with:

- use case definition
- BDD scenarios
- unit/integration tests

### Do not merge framework-specific behavior without acceptance coverage

Any new adapter or adapter change must include:

- feature scenarios
- adapter tests
- failure-path tests

### Do not refactor behaviorally significant code without regression protection

Before refactoring:

- confirm acceptance coverage exists
- confirm unit/integration coverage exists
- keep the suite green throughout

---

### Do not hide expensive IO behind helpers or properties

Forbidden:

- filesystem traversal inside simple property accessors
- implicit SQLite access during rendering
- remote provider access during UI rendering
- implicit PO parsing inside view-model getters
- hidden network calls during widget refresh
- logging calls that trigger expensive IO, traversal, or serialization

Rules:

- expensive operations must remain explicit
- orchestration layers own expensive workflows
- UI rendering must consume prepared state
- view models should carry prepared values, not trigger workflow execution

---

### Do not introduce hidden runtime state

Forbidden:

- dynamic runtime attribute injection
- mutable hidden singleton state
- module-level mutable orchestration state
- hidden cross-screen state mutation
- import-time operational side effects

Rules:

- runtime state must remain explicit and typed
- state transitions should be observable and testable
- initialization behavior must be predictable

---

### Do not introduce speculative abstractions

Forbidden:

- abstraction layers without active reuse pressure
- plugin systems without multiple concrete use cases
- service indirection that only forwards calls
- adapters that duplicate shared service behavior

Rules:

- prefer small composable helpers
- extend existing contracts before introducing new layers
- optimize for maintainability, not theoretical purity

---

### Static and security safety guardrails

Forbidden:

- unsafe deserialization of untrusted input
- `eval` or `exec`
- `subprocess` command strings built from untrusted input
- framework subprocesses outside dedicated infrastructure strategies; use
  argument lists, explicit working directories, bounded timeouts, and typed
  results
- broad analyzer suppressions without narrow justification
- hardcoded secrets, credentials, tokens, or test-looking secrets
- mutable defaults in functions or dataclasses

Rules:

- use `default_factory` for mutable dataclass fields
- use safe loaders for structured input
- use `secrets` for security-sensitive token generation
- preserve exception context with `raise ... from exc` when wrapping failures
