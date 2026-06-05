# TESTING.md

## Testing goals

This project combines:

- Kivy presentation
- shared translation/localization services
- framework-specific adapters
- source scanning
- SQLite persistence
- remote connection integration
- reporting/export

Testing must reflect those responsibilities without making the suite fragile.

Validation expectations for every non-trivial change remain explicit:

- PEP8
- PEP257
- PEP484
- Ruff
- mypy
- the repository docstring audit for public and private symbols
- pytest for the affected scope
- documentation alignment for both `README.md` in English and `README_es.md`
  in Spanish when behavior, setup, commands, workflows, or visible
  capabilities change

The repository uses an explicit 88-character Python line-length limit. Changes are not complete if
they rely on a wider local wrapping style than the configured Ruff formatter/linter limit.

Docstring compliance is structural, not cosmetic. For classes, functions, and methods, public or
private:

- one-line placeholder docstrings are not acceptable
- docstrings must be multi-line
- functions and methods must include `Args:`, `Returns:`, and `Raises:` sections when relevant
- classes must include `Attributes:` when they expose meaningful state

---

## Test stack

Use:

- `pytest`
- `pytest` fixtures
- parametrization where it improves coverage and clarity
- mocks/stubs for external services and implemented workflows
- temporary directories/files for filesystem-heavy behavior

Avoid tests that depend on:

- public internet
- real FTP servers
- real user-specific environments
- real Android packaging
- GUI timing hacks unless absolutely necessary

Canonical validation commands now include:

- `python -m ruff check .`
- `python -m ruff format --check .`
- `python -m ruff check --preview --select PLR6301 .`
- `python -m pylint --generated-members=bind,setter src tests features/steps`
- `python -m mypy .`
- `python tests/run_docstring_audit.py`
- `python -m pytest`
- `python -m behave`
- `python -m coverage run -m pytest`
- `python -m coverage report`
- `python -m coverage html`
- `pre-commit run --all-files`

Static regression coverage must keep Python `assert` statements limited to
pytest tests under `tests/`. Runtime code, scripts, and Behave steps must use
explicit exceptions so behavior does not change under optimized bytecode.
Tests and BDD steps must use `tempfile`, `tmp_path`, or repository-provided
fixtures for temporary filesystem locations instead of hardcoded `/tmp` paths.
Integration tests and BDD steps must exercise public APIs rather than protected
members of client classes.
The pre-commit source guardrail must reject module imports that resume after
runtime module-level statements, and Ruff's preview `PLR6301` rule must reject
unclassified instance-independent methods throughout the repository.
The static standards suite must reject `del` statements used only to mask
ignored parameters in source, BDD, or shared test-support code, matching
DeepSource `PTC-W0043`.
The static standards suite must reject Python call keywords named `shell` so
DeepSource security checks cannot confuse UI dependency injection with
subprocess shell execution.
Pylint must scan `src`, `tests`, and `features/steps` with its checks enabled.
The `generated-members=bind,setter` declaration describes Kivy event members
that exist at runtime; it is not a diagnostic suppression.
Repository-wide Pylint design thresholds are declared in `pyproject.toml` so
typed workflow state and existing orchestration entrypoints have explicit
maximum complexity bounds. Duplicate-code reporting remains enabled and must
be resolved through shared ownership rather than configuration exclusions.
DeepSource high-risk complexity findings must also be treated as failures:
tests should protect extracted helper behavior, and refactors must reduce the
flagged function rather than silencing the analyzer.

Documentation validation for user-visible or developer-visible changes must
include a manual check that:

- `README.md` is English
- `README_es.md` is Spanish
- both files describe the same current behavior, setup, commands, and visible
  capabilities affected by the patch

Optional dependency files such as `requirements/django.txt` must be kept
documented when tests or workflows rely on optional framework tooling.

---

## Testing layers

### 1. Unit tests

Unit tests are mandatory for all non-trivial domain, service, adapter, persistence, reporting, and presentation-orchestration logic.

Unit tests must cover, at minimum:

- happy path behavior
- important edge cases
- invalid input
- validation failures
- expected operational failures
- expected exceptions
- regression scenarios for known bugs

For touched production modules, tests should also explicitly aim to cover:

- every public function
- every public method
- every class with behavior
- private functions and methods whenever they contain real behavior instead of trivial forwarding
- public docstring-covered behavior and contract expectations, so documentation and tests remain
  aligned
- meaningful private helpers when they contain branching, validation, mapping, or error-handling logic
- all relevant success, edge, and failure branches

Coverage should be treated as a design requirement, not just a reporting metric. When implementing or modifying functionality, contributors are expected to add tests that intentionally exercise:

- the main successful path
- boundary and edge cases
- malformed, missing, or invalid input
- expected infrastructure, persistence, transport, or adapter failures
- typed exceptions and explicit error paths

The repository target is 100% coverage for touched logic. If a function,
method, class branch, or error path is not covered, the omission must be
narrow, justified, and documented in the work report.

They must not only verify “success cases”.
They must also prove that the code behaves correctly under failure and boundary conditions.

Unit tests must cover isolated logic such as:

- PO discovery
- locale/family grouping
- translation synchronization
- plural handling
- cache behavior
- source classification
- gettext detection
- hardcoded string detection
- adapter-specific extraction
- report rendering
- path and configuration normalization
- repository/persistence mapping
- remote connection input validation

### 2. Integration tests

Use lightweight integration tests for:

- service orchestration over temporary files
- SQLite repository behavior using temporary databases
- end-to-end scan/report flows over fixture directories
- adapter dispatch and normalization
- CLI invocation with controlled fixtures

### 3. UI tests

Keep Kivy UI tests minimal and focused.
Prefer testing view-model/service orchestration over brittle widget-level behavior.
If UI behavior is tested, scope it narrowly and document assumptions.
Filesystem path hint helpers and directory-only listing filters used by Kivy path pickers (for example `initial_browse_directory`, `directory_only_listing_filter`) should stay unit-testable without a display server.
Pure helpers for password visibility toggle labels (`password_visibility_toggle_label`) are unit-tested without a display server.
When changing Kivy UI structure, test pure layout/style helpers without a display server where possible.

Cover:

- design-token resolution
- responsive layout decisions
- UI localization catalog discovery and static reusable-widget translation
- UI localization of visible dynamic summaries, adapter evidence, workflow
  statuses, and metrics before they are rendered
- button/action classification helpers
- empty/loading/error state view-model rendering decisions
- reusable widget factory behavior when it is pure enough to test

---

## Mandatory regression testing

Every bug fix must include at least one regression test when practical.

If a bug is caused by:

- malformed `.po`
- missing domain/context metadata
- bad hardcoded detection
- adapter-specific extraction mismatch
- SQLite persistence mismatch
- FTP path handling
- report rendering edge cases

the fix should include a targeted test.

---

## Rule for implemented workflows

If a workflow is already implemented in production code, tests must exercise that implemented behavior through:

- mocks
- stubs
- fixtures
- temporary directories/databases/files

Do not rely on production fake bundles for those implemented workflows.
Production fake bundles are only acceptable for workflows that are still explicitly unfinished.

Test doubles for implemented flows should live in test-only support code such as:

- `tests/`
- `tests/support/`
- `features/steps/`

Do not keep those doubles in runtime bundles under `src/` once the real workflow exists.

---

## What to test when touching each area

### If changing shared PO processing

Test:

- discovery
- locale extraction
- family grouping
- gettext `LC_MESSAGES` package layouts, including Django-style
  `locale/<language>/LC_MESSAGES/django.po` and Flask-Babel-style
  `translations/<language>/LC_MESSAGES/messages.po`
- WordPress PO layouts, including text-domain locale suffixes and locale-only
  filenames such as `shop-checkout-es_ES.po` and `es_ES.po`
- synchronization
- exact-locale filtering vs single-locale base expansion
- project-level and run-level overrides for `.mo` compilation
- project-level and run-level overrides for `only_fuzzy`
- legacy-equivalent metrics such as families found vs processed, fuzzy counts, reused-from-other-variant counts, sync-only skips, and variant-difference details
- translation-memory reuse across files/families
- external translation provider behavior
- progress reporting by completed untranslated entries
- partial translation failures that must be reported per file while processing continues
- `.mo` compilation after PO persistence
- framework-specific MO compilation strategy selection, including Django
  `manage.py compilemessages` invocation and fallback to the shared compiler
- partial `.mo` compilation failures that must be reported per file while processing continues
- provider transport/protocol failures that must be wrapped and reported without aborting the full PO run
- provider configuration failures and invalid response shapes as typed translation-provider errors
- token-like entries that should be skipped instead of sent to the external translator
- project-level and per-run disabling of the external translator
- plurals
- fuzzy/untranslated handling
- fuzzy-only translation mode preserving non-fuzzy untranslated entries
- output persistence for both `.po` and `.mo`

### If changing scanners

Test:

- detection behavior
- false-positive control where feasible
- file/line attribution
- classification correctness

### If changing source-audit catalog generation

Test:

- reviewed missing-entry insertion without overwriting existing translations
- duplicate detection and metadata preservation
- context and plural entry handling
- dry-run skipping PO writes, framework commands, and MO compilation
- Django `manage.py makemessages` locale/domain arguments, project working
  directory, timeout, missing script, subprocess failure, and controlled output
- WordPress and Flask isolation from Django extraction commands
- destination resolution precedence: compatible existing catalog, project
  override, framework default, then global default
- WordPress and Flask missing-catalog creation only from explicit defaults
- structured missing-destination errors when no compatible catalog or explicit
  default exists
- dry-run destination previews without catalog creation
- structured partial-failure reporting without aborting shared insertion
- reuse of the existing MO compilation resolver after persisted changes
- opt-in delegation to shared PO processing after insertion
- cache hits that avoid provider calls and item-level provider failures that
  preserve successfully generated entries
- project flags and per-run overrides for external translation and cache usage
- opt-in source-scan preflight inheritance through general defaults, persisted
  project settings, and per-run Translate popup overrides
- separate opt-in source-generation inheritance through the same three levels
- background Translate ownership of scan-only and mutating source preflights,
  with per-file progress snapshots and without a separate Audit screen
- source-scan tests for long JavaScript assets that must remain scanned while
  reporting progress through the background Translate surface
- dry-run and stats-only isolation from writes, provider calls, cache writes,
  framework commands, and MO compilation
- reuse of the shared technical-token skip policy instead of a generation-only
  translation loop
- presentation summaries without parsing or persistence logic in Kivy

### If changing adapters/plugins

Test:

- project/framework detection
- structured evidence, warnings, and relevant paths
- adapter-registry resolution and ambiguity handling
- target-specific extraction behavior
- normalization into shared contracts
- failure behavior for invalid configurations
- typed wrapping of adapter/runtime failures instead of raw filesystem or transport exceptions
- frontend-facing workflows that consume those adapters still surface controlled error states instead of uncaught failures

### If changing report generation

Test:

- output format
- escaping/serialization behavior
- stable structure for Markdown/JSON/CSV
- empty result behavior

### If changing SQLite code

Test:

- schema expectations
- inserts/updates/deletes
- idempotency where applicable
- record retrieval and mapping
- configured database-path resolution from settings
- explicit persistence/configuration error wrapping
- encrypted secret storage behavior if credential fields are persisted
- corrupted encrypted secrets and invalid ciphertext payloads
- repository reads that must translate sqlite/decode failures into typed persistence errors

### If changing remote connection code

Test:

- path normalization
- configuration validation
- discoverable provider catalogs
- optional no-connection flows
- structured connection-test results
- failure behavior through mocks/stubs
- typed operation errors for dependency, transport, listing, download, directory preparation, and upload failures
- malformed remote listings that should not leak raw parser exceptions
- no accidental destructive behavior

### If changing sync code

Test:

- remote-to-local happy path
- projects without remote connection
- empty remote sources
- remote listing failures
- download failures
- local workspace preparation and directory creation
- sync-scope resolution failures coming from adapters, `.gitignore`, or persisted shared sync rules
- UI-facing sync summaries and controlled error codes
- editor fallback behavior when sync-scope resolution fails before a sync run starts

### If changing CLI

Test:

- argument parsing
- command dispatch
- error messaging
- output files where applicable

### If changing runtime bootstrap or global error handling

Test:

- uncaught worker-thread failures are surfaced into failed shell state
- uncaught Kivy callback failures become visible UI failure state when recovery is possible
- startup/settings bootstrap still falls back to a safe state on controlled errors
- external provider protocol/transport failures are converted into controlled operational errors

### If changing Kivy orchestration

Test:

- service invocation boundaries
- state transitions that do not require brittle rendering tests
- error propagation to presentation layer abstractions if present

### If changing TOML settings persistence

Test:

- default loading when the config file does not exist yet
- round-trip save/load behavior
- dedicated translation settings such as the default project locale
- dedicated translation defaults such as `.mo` compilation, external translator usage, translation-cache enablement/path, `only_fuzzy`, `dry-run`, `stats-only`, and inconsistency reporting
- invalid TOML or invalid setting values
- locale normalization and invalid locale failures in persisted translation settings
- per-user config-path resolution overrides
- remembered safe startup screens and runtime setting application
- database directory/filename validation and normalization
- integration with the configured SQLite site registry location

### If changing project-editor configuration flows

Test:

- create-project defaults inherited from persisted settings
- persisted project-level translation toggles inherited from general settings
- per-run popup overrides for translation toggles
- section selection and focused rendering for translation/remote/sync groups
- fallback preservation of non-visible field values while editing a single section

### If changing PO-processing workflows

Test:

- cache-enabled translation reuse before external-provider calls
- cache-disabled runs that still fall back to the provider
- cache open/read/write/close failures wrapped as typed PO-processing errors
- result summaries that distinguish provider translations from cache hits
- effective translation settings at all three levels:
  - general defaults
  - persisted project settings
  - per-run popup overrides

---

## Fixtures

Prefer small and explicit fixtures for:

- miniature source trees
- `.po` samples
- `.php/.py/.js/.json/.twig/.tpl/.html/.jinja` samples
- SQLite temp DB
- FTP client stubs
- output directories
- sample site/project records

Do not use oversized fixtures when a focused one is enough.

---

## Mocking guidance

Mock external dependencies such as:

- translation provider
- FTP client
- SFTP/SCP/SSH clients
- platform-specific integrations
- time-sensitive or OS-specific behavior where needed

Do not over-mock internal domain logic.
Do not hit external public services to test implemented features when a controlled stub or fixture can validate the same contract.

---

## Recommended commands

Examples:

```bash
python -m pytest
python -m pytest tests/unit
python -m pytest tests/integration
```

For headless Linux CI or local headless validation of Kivy tests, use a virtual display:

```bash
xvfb-run -a python -m pytest
```

CI must install this `src`-layout package before loading tests:

```bash
python -m pip install -e .
```

This prevents `tests/conftest.py` and Behave/test modules from depending on
an undeclared `PYTHONPATH` value in clean runner environments.

If the project later formalizes dedicated commands, update this file and the repository maps.
If command changes also affect the normal contributor workflow, installation,
or validation entrypoints, update `README.md` and `README_es.md` in the same
patch as required by `AGENTS.md`.

---

## Coverage expectations

Coverage should be strong in shared services, adapters, scanning, persistence, and reporting layers.

High-value targets:

- services
- adapter registry and adapters
- scanners
- repositories
- CLI
- report generation

For non-trivial new or modified logic in this repository, the expected target
is 100% coverage for each relevant file unless a narrow documented exception
is justified.

Widget rendering internals are a lower priority than domain correctness and orchestration boundaries.

---

## Unit test coverage policy

Unit test coverage is a mandatory quality gate.

### Minimum required coverage

As a rule, unit tests must achieve **100% coverage** for the code they are
responsible for validating.

This applies especially to:

- shared services
- domain logic
- adapters
- repositories
- report generation
- CLI behavior
- presentation orchestration / view-model logic

### What "100% coverage" means in practice

Coverage is not just about line execution.
Tests must also exercise meaningful behavioral branches, including:

- success paths
- boundary conditions
- invalid states
- validation failures
- controlled operational failures
- expected exceptions

### Forbidden anti-pattern

It is not acceptable to reach coverage through shallow tests that only touch lines without asserting meaningful behavior.

Coverage must reflect real behavioral verification, not artificial execution.

### Exceptions

If a specific area cannot reasonably reach 100% due to platform/runtime/UI
constraints, that exception must be explicitly justified in the task output
and should be limited to narrow UI/platform glue, not core logic.

---

## Before merging or concluding a task

Verify:

- tests for changed behavior exist
- regression coverage exists for fixed bugs
- adapter-specific changes have adapter tests
- no new untested report/export path was introduced
- no new persistence or FTP behavior was added without tests
- unit tests cover happy path, edge cases, errors, and expected exceptions
- the affected unit-tested logic meets or exceeds the minimum required coverage target

---

## Mandatory workflow: test-first development

This repository uses both BDD and TDD.

### Required sequence for new functionality

For every non-trivial feature or behavior change:

1. Define the relevant use case.
2. Define acceptance criteria.
3. Write BDD scenarios first.
4. Write unit and integration tests next.
5. Run the test suite and confirm the new tests fail.
6. Implement the minimum code necessary.
7. Run the full relevant suite again.
8. Refactor only after all tests and scenarios pass.

This order is mandatory.

For user-visible workflows, “BDD scenarios first” means updating the relevant `.feature` coverage before implementation so that the end-to-end contract is explicit for:

- happy path behavior
- edge cases
- surfaced validation failures
- controlled operational failures
- expected visible error states

---

## BDD expectations

BDD scenarios must describe externally observable behavior.

Each meaningful feature should include scenarios for:

- happy path
- important edge cases
- invalid input
- operational failures
- expected exceptions or error outcomes

For user-visible workflows, BDD coverage is mandatory from end to end.
Do not treat `.feature` files as smoke tests only.
If a workflow is visible through the shell, screen navigation, project editor, settings, sync, audit, remote-connection, or translation flows, the expectation is that the affected workflow has `.feature` scenarios covering:

- the main successful path
- important edge and boundary behavior
- validation outcomes visible to the operator
- controlled service, adapter, or infrastructure failures as surfaced by the system
- fallback or degraded states where the product is designed to continue

If a behavior is intentionally only unit-tested and not covered through `behave`, that exception must be narrow, justified, and limited to internals that are not directly user-visible end to end.

BDD should focus on system behavior and use cases, not brittle visual assertions.

Recommended areas for BDD coverage:

- site/project registration
- adapter detection and resolution
- FTP synchronization flows
- PO processing flows
- audit/report flows
- invalid configuration handling
- failure propagation

---

## TDD expectations

Unit and integration tests must be written before implementation.

At minimum, tests must cover:

- core happy path
- edge conditions
- validation failures
- expected operational exceptions
- expected domain exceptions
- regression cases for known bugs

For unit-tested logic, the test suite must be sufficiently complete to support
the repository's unit-test coverage target of **100%**.

Do not add implementation first and “backfill” tests afterward except for purely mechanical refactors that do not change behavior
---

## Refactoring rule

Refactoring is allowed only after:

- BDD scenarios exist
- unit/integration tests exist
- tests fail first
- implementation brings the suite back to green

Refactoring must preserve behavior and keep the full suite green.

---

## Mandatory workflow for non-trivial changes

For meaningful functionality changes:

1. define use cases
2. define acceptance criteria
3. add failing tests first
4. confirm failure against previous behavior
5. implement minimum code
6. reach green
7. refactor after green
8. update documentation

Implementation-first followed by test backfill is forbidden for non-trivial
behavior changes.

---

## Regression testing rules

Every bug fix should include a regression test whenever practical.

The regression should:

- fail before the fix
- pass after the fix
- protect the exact failure path
- avoid testing only adjacent behavior

---

## Infrastructure failure coverage

Tests should explicitly cover:

- filesystem failures
- SQLite failures
- invalid encrypted secrets
- corrupted persisted configuration
- remote transport failures
- malformed remote listings
- translation-provider protocol failures
- adapter ambiguity failures
- partial workflow failures
- cancellation/interruption behavior when applicable
- typed failure wrapping for adapter, persistence, transport, and provider
  boundaries

---

## Fake workflow restrictions

Tests must not pass because production fake implementations bypass the real
workflow.

If a real workflow exists:

- tests should exercise the real orchestration path
- mocks/stubs should isolate only true external boundaries
- fake runtime bundles must not replace production orchestration
- test doubles must live in test-only support paths

---

## Determinism and flakiness rules

- Avoid real-time sleeps when synchronization primitives, polling helpers,
  mocks, or deterministic coordination mechanisms can be used.
- Tests using randomness must control seeds or use deterministic fixtures.
- UI tests should prefer pure helpers, view models, and service orchestration
  over brittle timing-sensitive widget assertions.
