"""BDD steps for source-audit dry-run workflows."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import NoReturn, Protocol, cast

import polib

from features.steps.decorators import given, then, when
from features.steps.resources import (
    LocalOnlySiteOptions,
    ManagedTemporaryDirectory,
    local_only_site_editor,
    managed_temporary_directory,
    sqlite_frontend_shell,
    write_django_detection_markers,
)
from polyglot_site_translator.domain.po_processing.errors import (
    POProcessingTranslationError,
)
from polyglot_site_translator.domain.po_processing.models import POProcessingProgress
from polyglot_site_translator.domain.source_audit.catalog_destinations import (
    FrameworkPOCatalogDestinationPolicy,
    POCatalogDestinationPolicy,
    POCatalogDestinationSettings,
)
from polyglot_site_translator.infrastructure.po_translation_cache_shelve import (
    ShelvePOTranslationCache,
)
from polyglot_site_translator.presentation.frontend_shell import FrontendShell


class SourceAuditTranslationProvider:
    """Provide deterministic source-audit translations for BDD scenarios.

    Attributes:
        translations:
            Configured successful translations keyed by source text.
        failures:
            Source texts configured to raise controlled provider failures.
        requests:
            Captured provider calls for cache and dry-run assertions.
    """

    def __init__(self) -> None:
        """Initialize deterministic provider state.

        Returns:
            None:
                Mutable scenario state is initialized.
        """
        self.translations: dict[str, str] = {}
        self.failures: set[str] = set()
        self.requests: list[tuple[str, str]] = []

    def translate_text(self, *, text: str, target_locale: str) -> str:
        """Return configured text or raise one controlled provider failure.

        Args:
            text:
                Source text requested by shared PO processing.
            target_locale:
                Locale requested by shared PO processing.

        Returns:
            str:
                Configured deterministic translation.

        Raises:
            POProcessingTranslationError:
                Raised when the scenario configures a provider failure or
                omits a translation unexpectedly.
        """
        self.requests.append((target_locale, text))
        if text in self.failures:
            msg = f"translation failed for {target_locale}:{text}"
            raise POProcessingTranslationError(msg)
        translated = self.translations.get(text)
        if translated is None:
            msg = f"translation missing for {target_locale}:{text}"
            raise POProcessingTranslationError(msg)
        return translated


class SourceAuditBDDContext(Protocol):
    """Typed Behave context for source-audit scenarios.

    Attributes:
        shell:
            Frontend shell under test.
        settings_temp_dir:
            Temporary settings root.
        project_temp_dir:
            Temporary project root holder.
        source_audit_project_path:
            Concrete project path created for the scenario.
        source_audit_framework:
            Framework type used when registering the scenario project.
        source_audit_po_path:
            PO catalog path used by dry-run checks.
        source_audit_po_before:
            PO catalog contents recorded before source audit runs.
        source_audit_generation_dry_run:
            Whether project registration enables generation preview mode.
        source_audit_stats_only:
            Whether project registration enables statistics-only mode.
        source_audit_compile_mo:
            Whether project registration enables MO compilation after writes.
        source_audit_use_external_translator:
            Whether generation delegates translation to shared PO processing.
        source_audit_scan_source_strings:
            Whether translation scans source strings before PO processing.
        source_audit_generate_source_entries:
            Whether translation persists source findings into PO catalogs.
        source_audit_translation_provider:
            Deterministic provider injected into real runtime wiring.
        source_audit_catalog_destination_override:
            Optional explicit project-level PO destination default.
        source_audit_translation_progress_events:
            Translation progress snapshots captured during source scanning.
    """

    shell: FrontendShell
    settings_temp_dir: ManagedTemporaryDirectory
    project_temp_dir: ManagedTemporaryDirectory
    source_audit_project_path: Path
    source_audit_framework: str
    source_audit_po_path: Path
    source_audit_po_before: str
    source_audit_generation_dry_run: bool
    source_audit_stats_only: bool
    source_audit_compile_mo: bool
    source_audit_use_external_translator: bool
    source_audit_scan_source_strings: bool
    source_audit_generate_source_entries: bool
    source_audit_translation_provider: SourceAuditTranslationProvider
    source_audit_catalog_destination_override: POCatalogDestinationPolicy | None
    source_audit_translation_progress_events: list[POProcessingProgress]


def _context(context: object) -> SourceAuditBDDContext:
    """Return a typed source-audit Behave context.

    Args:
        context:
            Behave context object.

    Returns:
        SourceAuditBDDContext:
            Typed context for scenario state.
    """
    return cast(SourceAuditBDDContext, context)


def _fail(message: str) -> NoReturn:
    """Raise a BDD expectation failure with a concrete message.

    Args:
        message:
            Failure description shown by Behave.

    Returns:
        NoReturn:
            This helper always raises.

    Raises:
        AssertionError:
            Raised for failed BDD expectations.
    """
    raise AssertionError(message)


@given("the frontend shell is wired for source audit")
def step_source_audit_shell(context: object) -> None:
    """Wire a real frontend shell for source-audit scenarios.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            Scenario state is stored on the Behave context.
    """
    typed = _context(context)
    typed.source_audit_translation_provider = SourceAuditTranslationProvider()
    typed.source_audit_catalog_destination_override = None
    typed.settings_temp_dir, typed.shell = sqlite_frontend_shell(
        context,
        translation_provider=typed.source_audit_translation_provider,
    )
    typed.project_temp_dir = managed_temporary_directory(context)


@given("a Django source project has gettext calls with one missing PO entry")
def step_django_gettext_project(context: object) -> None:
    """Create a Django project fixture with one missing gettext PO entry.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            Project and PO paths are stored on the Behave context.
    """
    typed = _context(context)
    project_path = Path(typed.project_temp_dir.name) / "django-source"
    write_django_detection_markers(project_path)
    models_path = project_path / "shop" / "models.py"
    models_path.parent.mkdir()
    models_path.write_text(
        "\n".join(
            [
                "from django.db import models",
                "from django.utils.translation import gettext, gettext_lazy",
                "trans_test = models.CharField(",
                "    max_length=200,",
                "    verbose_name=gettext('translation test'),",
                ")",
                "trans_test_lazy = models.CharField(",
                "    max_length=200,",
                "    verbose_name=gettext_lazy('translation test lazy'),",
                ")",
            ]
        ),
        encoding="utf-8",
    )
    typed.source_audit_project_path = project_path
    typed.source_audit_framework = "django"
    typed.source_audit_po_path = _write_po_catalog(
        project_path=project_path,
        locale="es",
        domain="django",
        msgids=("translation test",),
    )


@given("a Django source project has hardcoded model metadata")
def step_django_hardcoded_project(context: object) -> None:
    """Create a Django project fixture with hardcoded model metadata.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            Project and PO paths are stored on the Behave context.
    """
    typed = _context(context)
    project_path = Path(typed.project_temp_dir.name) / "django-hardcoded"
    write_django_detection_markers(project_path)
    models_path = project_path / "shop" / "models.py"
    models_path.parent.mkdir()
    models_path.write_text(
        "\n".join(
            [
                "from django.db import models",
                "title = models.CharField(",
                "    max_length=200,",
                "    verbose_name='Hardcoded title',",
                "    help_text='Shown to operators',",
                ")",
            ]
        ),
        encoding="utf-8",
    )
    typed.source_audit_project_path = project_path
    typed.source_audit_framework = "django"
    typed.source_audit_po_path = _write_po_catalog(
        project_path=project_path,
        locale="es",
        domain="django",
        msgids=(),
    )


@given("a WordPress source project has gettext and hardcoded PHP text")
def step_wordpress_source_project(context: object) -> None:
    """Create a WordPress project fixture with gettext and hardcoded PHP text.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            Project and PO paths are stored on the Behave context.
    """
    typed = _context(context)
    project_path = Path(typed.project_temp_dir.name) / "wordpress-source"
    project_path.mkdir()
    (project_path / "wp-config.php").write_text("<?php\n", encoding="utf-8")
    (project_path / "wp-includes").mkdir()
    source_path = project_path / "wp-content" / "plugins" / "shop" / "widget.php"
    source_path.parent.mkdir(parents=True)
    source_path.write_text(
        "<?php echo esc_html__('Checkout label', '\\Useful'); ?>"
        "<button>Buy now</button>",
        encoding="utf-8",
    )
    typed.source_audit_project_path = project_path
    typed.source_audit_framework = "wordpress"
    typed.source_audit_po_path = _write_wordpress_po_catalog(project_path, ())


@given(
    "a WordPress source project has gettext and hardcoded PHP text without a PO catalog"
)
def step_wordpress_source_project_without_catalog(context: object) -> None:
    """Create a WordPress fixture without any existing PO destination.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            Source project state is stored and the initial catalog is removed.
    """
    step_wordpress_source_project(context)
    typed = _context(context)
    typed.source_audit_po_path.unlink()


@given("the WordPress source project has a long-line JavaScript asset")
def step_wordpress_source_project_with_long_js_asset(context: object) -> None:
    """Add one long JavaScript line to the fixture.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The source file is created under the active source-audit project.
    """
    typed = _context(context)
    asset_path = (
        typed.source_audit_project_path
        / "wp-content"
        / "plugins"
        / "shop"
        / "assets"
        / "admin.js"
    )
    asset_path.parent.mkdir(parents=True, exist_ok=True)
    asset_path.write_text(
        f"const label = 'Long asset label';const payload = '{'1' * 30_000}';",
        encoding="utf-8",
    )


@given("a Flask source project has gettext and Jinja strings")
def step_flask_source_project(context: object) -> None:
    """Create a Flask project fixture with gettext and hardcoded Jinja text.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            Project and PO paths are stored on the Behave context.
    """
    typed = _context(context)
    project_path = Path(typed.project_temp_dir.name) / "flask-source"
    project_path.mkdir()
    (project_path / "app.py").write_text(
        "from flask import Flask\n"
        "from flask_babel import gettext\n"
        "app = Flask(__name__)\n"
        "label = gettext('Welcome message')\n",
        encoding="utf-8",
    )
    (project_path / "babel.cfg").write_text("[python: **.py]\n", encoding="utf-8")
    template_path = project_path / "templates" / "dashboard.html"
    template_path.parent.mkdir()
    template_path.write_text("<h1>Account overview</h1>", encoding="utf-8")
    typed.source_audit_project_path = project_path
    typed.source_audit_framework = "flask"
    typed.source_audit_po_path = _write_po_catalog(
        project_path=project_path,
        locale="es",
        domain="messages",
        msgids=(),
        root_name="translations",
    )


@given("a Flask source project has gettext and Jinja strings without a PO catalog")
def step_flask_source_project_without_catalog(context: object) -> None:
    """Create a Flask fixture without any existing PO destination.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            Source project state is stored and the initial catalog is removed.
    """
    step_flask_source_project(context)
    typed = _context(context)
    typed.source_audit_po_path.unlink()


@given('the source audit project defines catalog default "{relative_path_template}"')
def step_define_project_catalog_default(
    context: object,
    relative_path_template: str,
) -> None:
    """Configure one explicit project-level PO catalog creation default.

    Args:
        context:
            Behave scenario context.
        relative_path_template:
            Safe project-relative catalog template.

    Returns:
        None:
            Project override and expected catalog path are stored for registration.
    """
    typed = _context(context)
    locale = _source_audit_locale(typed.source_audit_framework)
    typed.source_audit_catalog_destination_override = POCatalogDestinationPolicy(
        layout="bdd-project-default",
        relative_path_template=relative_path_template,
        allow_create=True,
    )
    typed.source_audit_po_path = typed.source_audit_project_path / (
        relative_path_template.format(locale=locale)
    )


@given('the source audit global catalog default is "{relative_path_template}"')
def step_define_global_catalog_default(
    context: object,
    relative_path_template: str,
) -> None:
    """Persist one explicit global PO catalog destination default.

    Args:
        context:
            Behave scenario context.
        relative_path_template:
            Safe project-relative catalog template.

    Returns:
        None:
            Settings state is persisted through the frontend shell.
    """
    typed = _context(context)
    settings = _source_catalog_destination_settings(typed)
    _save_source_catalog_destination_settings(
        typed,
        replace(
            settings,
            global_default=POCatalogDestinationPolicy(
                layout="bdd-global-default",
                relative_path_template=relative_path_template,
                allow_create=True,
            ),
        ),
    )


@given(
    'the source audit framework "{framework_type}" catalog default is '
    '"{relative_path_template}"'
)
def step_define_framework_catalog_default(
    context: object,
    framework_type: str,
    relative_path_template: str,
) -> None:
    """Persist one explicit framework PO catalog destination default.

    Args:
        context:
            Behave scenario context.
        framework_type:
            Framework key associated with the default.
        relative_path_template:
            Safe project-relative catalog template.

    Returns:
        None:
            Settings state is persisted through the frontend shell.
    """
    typed = _context(context)
    settings = _source_catalog_destination_settings(typed)
    _save_source_catalog_destination_settings(
        typed,
        replace(
            settings,
            framework_defaults=(
                *settings.framework_defaults,
                FrameworkPOCatalogDestinationPolicy(
                    framework_type=framework_type,
                    policy=POCatalogDestinationPolicy(
                        layout="bdd-framework-default",
                        relative_path_template=relative_path_template,
                        allow_create=True,
                    ),
                ),
            ),
        ),
    )


@given("a JavaScript source file has visible and technical strings")
def step_javascript_source_project(context: object) -> None:
    """Create a generic project fixture with JavaScript source strings.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            Project path is stored on the Behave context.
    """
    typed = _context(context)
    project_path = Path(typed.project_temp_dir.name) / "javascript-source"
    project_path.mkdir()
    source_path = project_path / "assets" / "checkout.js"
    source_path.parent.mkdir()
    source_path.write_text(
        "\n".join(
            [
                "const url = 'https://example.com/api';",
                "const klass = 'button-primary';",
                "const label = 'Confirm order';",
            ]
        ),
        encoding="utf-8",
    )
    typed.source_audit_project_path = project_path
    typed.source_audit_framework = "customapp"
    typed.source_audit_po_path = _write_po_catalog(
        project_path=project_path,
        locale="es",
        domain="messages",
        msgids=(),
    )


@when("the operator records the source audit PO catalog contents")
def step_record_po_contents(context: object) -> None:
    """Record PO catalog contents before the dry-run source audit.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            File contents are stored on the Behave context.
    """
    typed = _context(context)
    typed.source_audit_po_before = typed.source_audit_po_path.read_text(
        encoding="utf-8"
    )


@when("the operator registers the source audit project")
def step_register_source_audit_project(context: object) -> None:
    """Register the prepared source-audit fixture project.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The frontend shell owns selected-project state after saving.
    """
    typed = _context(context)
    _register_project(typed)


@when("the operator registers the source audit project for catalog generation")
def step_register_source_audit_generation_project(context: object) -> None:
    """Register prepared fixture with write-enabled source catalog generation.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The frontend shell owns selected-project state after saving.
    """
    typed = _context(context)
    typed.source_audit_generation_dry_run = False
    _register_project(typed)


@when("the operator registers the source audit project for dry-run catalog generation")
def step_register_dry_run_source_audit_generation_project(context: object) -> None:
    """Register prepared fixture with dry-run source catalog generation.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The frontend shell owns selected-project state after saving.
    """
    typed = _context(context)
    typed.source_audit_generation_dry_run = True
    _register_project(typed)


@when("the operator registers the source audit project with automatic translation")
def step_register_source_audit_project_with_automatic_translation(
    context: object,
) -> None:
    """Register prepared fixture with automatic translation enabled.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The frontend shell owns selected-project state after saving.
    """
    typed = _context(context)
    typed.source_audit_generation_dry_run = False
    typed.source_audit_use_external_translator = True
    _register_project(typed)


@when(
    "the operator registers the source audit project for dry-run automatic translation"
)
def step_register_dry_run_source_audit_automatic_translation(context: object) -> None:
    """Register prepared fixture with dry-run automatic translation enabled.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The frontend shell owns selected-project state after saving.
    """
    typed = _context(context)
    typed.source_audit_generation_dry_run = True
    typed.source_audit_use_external_translator = True
    _register_project(typed)


@when(
    "the operator registers the source audit project for stats-only automatic "
    "translation"
)
def step_register_stats_only_source_audit_automatic_translation(
    context: object,
) -> None:
    """Register prepared fixture with stats-only automatic translation.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The frontend shell owns selected-project state after saving.
    """
    typed = _context(context)
    typed.source_audit_generation_dry_run = False
    typed.source_audit_stats_only = True
    typed.source_audit_use_external_translator = True
    _register_project(typed)


@when("the operator registers the source audit project with MO compilation")
def step_register_source_audit_project_with_mo_compilation(context: object) -> None:
    """Register prepared fixture with MO compilation enabled.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The frontend shell owns selected-project state after saving.
    """
    typed = _context(context)
    typed.source_audit_generation_dry_run = False
    typed.source_audit_compile_mo = True
    _register_project(typed)


@when("the operator registers the source audit project with translation source scan")
def step_register_source_audit_project_with_translation_source_scan(
    context: object,
) -> None:
    """Register prepared fixture with translation source scanning enabled.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The frontend shell owns selected-project state after saving.
    """
    typed = _context(context)
    typed.source_audit_scan_source_strings = True
    _register_project(typed)


@when(
    "the operator registers the source audit project with translation source generation"
)
def step_register_source_audit_project_with_translation_source_generation(
    context: object,
) -> None:
    """Register prepared fixture with Translation source generation enabled.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The project stores scan and generation preferences for Translate.
    """
    typed = _context(context)
    typed.source_audit_scan_source_strings = True
    typed.source_audit_generate_source_entries = True
    _register_project(typed)


@given("the Django makemessages command fails")
def step_configure_django_makemessages_failure(context: object) -> None:
    """Replace fixture management command with a controlled failing script.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            Fixture ``manage.py`` exits non-zero for later workflow execution.
    """
    typed = _context(context)
    (typed.source_audit_project_path / "manage.py").write_text(
        "raise SystemExit('makemessages unavailable')\n",
        encoding="utf-8",
    )


@given('the source audit translation provider translates "{text}" as "{translated}"')
def step_configure_source_audit_translation(
    context: object,
    text: str,
    translated: str,
) -> None:
    """Configure one deterministic source-audit provider translation.

    Args:
        context:
            Behave scenario context.
        text:
            Source msgid requested by shared PO processing.
        translated:
            Translation returned by the deterministic provider.

    Returns:
        None:
            Provider state is updated for later generation.
    """
    _context(context).source_audit_translation_provider.translations[text] = translated


@given('the source audit translation provider fails for "{text}"')
def step_configure_source_audit_translation_failure(context: object, text: str) -> None:
    """Configure one deterministic source-audit provider failure.

    Args:
        context:
            Behave scenario context.
        text:
            Source msgid that should fail during shared PO processing.

    Returns:
        None:
            Provider state is updated for later generation.
    """
    _context(context).source_audit_translation_provider.failures.add(text)


@given('the source audit translation cache stores "{text}" as "{translated}"')
def step_seed_source_audit_translation_cache(
    context: object,
    text: str,
    translated: str,
) -> None:
    """Seed the real shelve-backed source-audit translation cache.

    Args:
        context:
            Behave scenario context.
        text:
            Source msgid used as cache key.
        translated:
            Cached translation persisted for later generation.

    Returns:
        None:
            Persistent cache state is written and closed.
    """
    shell = _context(context).shell
    shell.open_settings()
    settings = shell.settings_state
    if settings is None:
        _fail("Settings state was not loaded for source-audit cache seeding.")
    cache = ShelvePOTranslationCache(
        cache_path=Path(settings.app_settings.translation_cache_path),
        enabled=True,
    )
    cache.open()
    cache.set(base_language="es", text=text, translated_text=translated)
    cache.close()


@when("the operator registers the JavaScript source audit project")
def step_register_javascript_source_audit_project(context: object) -> None:
    """Register the prepared JavaScript source-audit fixture project.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The frontend shell owns selected-project state after saving.
    """
    typed = _context(context)
    _register_project(typed)


@when("the operator starts the source audit workflow")
def step_start_source_audit(context: object) -> None:
    """Start the audit workflow from the frontend shell.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            Audit state is stored on the frontend shell.
    """
    _context(context).shell.start_audit()


@when("the operator generates PO entries from source audit findings")
def step_generate_source_audit_entries(context: object) -> None:
    """Generate source-audit PO entries through the frontend workflow.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            Audit state is replaced with catalog-generation summary state.
    """
    _context(context).shell.start_audit(generate_entries=True)


@when("the operator translates the source audit project")
def step_translate_source_audit_project(context: object) -> None:
    """Run translation with the persisted source-scan project preference.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            Translation state is stored on the frontend shell.
    """
    _context(context).shell.start_po_processing()


@when("the operator translates the source audit project while recording progress")
def step_translate_source_audit_project_with_progress(context: object) -> None:
    """Run translation while capturing source-preflight progress events.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            Translation result and progress snapshots are stored on context.
    """
    typed = _context(context)
    detail = typed.shell.project_detail_state
    if detail is None:
        _fail("Project detail state is unavailable for translation progress capture.")
    typed.source_audit_translation_progress_events = []
    workflow = typed.shell.services.workflows
    typed.shell.po_processing_state = workflow.start_po_processing(
        detail.project.id,
        progress_callback=typed.source_audit_translation_progress_events.append,
    )


@then('the translation progress reports scanned source file "{relative_path}"')
def step_translation_progress_reports_scanned_source_file(
    context: object,
    relative_path: str,
) -> None:
    """Assert Translate reports source scanning progress for one source file.

    Args:
        context:
            Behave scenario context.
        relative_path:
            Expected project-relative source path.

    Returns:
        None:
            The step raises when no matching source progress snapshot exists.
    """
    events = _context(context).source_audit_translation_progress_events
    if not any(
        event.current_file == relative_path
        and event.progress_label == "Source files scanned"
        for event in events
    ):
        _fail(f"Translation progress did not report scanned file '{relative_path}'.")


@then('the source audit summary reports the missing gettext entry "{text}"')
def step_summary_reports_missing_entry(context: object, text: str) -> None:
    """Assert the audit summary reports a missing gettext entry.

    Args:
        context:
            Behave scenario context.
        text:
            Expected msgid.

    Returns:
        None:
            The step raises when the expected text is absent.
    """
    _assert_summary_contains(context, f"Missing PO entry: {text}")


@then("the translation summary reports source scan enabled")
def step_translation_summary_reports_source_scan_enabled(context: object) -> None:
    """Assert translation reports the enabled source-generation preflight.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when the summary omits the enabled state.
    """
    _assert_translation_summary_contains(context, "Scan source strings: enabled")


@then("the translation summary reports source scan disabled")
def step_translation_summary_reports_source_scan_disabled(context: object) -> None:
    """Assert translation reports a skipped source-generation preflight.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when the summary omits the disabled state.
    """
    _assert_translation_summary_contains(context, "Scan source strings: disabled")


@then("the translation summary reports 1 generated source PO entry")
def step_translation_summary_reports_generated_source_entry(context: object) -> None:
    """Assert translation reports one source-generated catalog entry.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when the source-generation metric is absent.
    """
    _assert_translation_summary_contains(context, "Source PO entries generated: 1")


@then("the translation summary reports source generation disabled")
def step_translation_summary_reports_source_generation_disabled(
    context: object,
) -> None:
    """Assert Translation reports read-only source scanning.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when the summary omits the generation state.
    """
    _assert_translation_summary_contains(context, "Generate source entries: disabled")


@then('the source audit summary does not report the existing gettext entry "{text}"')
def step_summary_omits_existing_entry(context: object, text: str) -> None:
    """Assert an existing PO entry is not reported as missing.

    Args:
        context:
            Behave scenario context.
        text:
            Existing msgid.

    Returns:
        None:
            The step raises when the text is reported as missing.
    """
    missing_line = f"Missing PO entry: {text}"
    summary_lines = _summary_text(context).splitlines()
    if any(line.endswith(missing_line) for line in summary_lines):
        _fail(f"Expected audit summary to omit exact missing entry: {text}")


@then('the source audit summary reports hardcoded text "{text}"')
def step_summary_reports_hardcoded_text(context: object, text: str) -> None:
    """Assert the audit summary reports hardcoded visible text.

    Args:
        context:
            Behave scenario context.
        text:
            Expected visible hardcoded text.

    Returns:
        None:
            The step raises when the expected text is absent.
    """
    _assert_summary_contains(context, f"Hardcoded visible text: {text}")


@then('the source audit summary does not report the technical string "{text}"')
def step_summary_omits_technical_string(context: object, text: str) -> None:
    """Assert the audit summary omits a technical string.

    Args:
        context:
            Behave scenario context.
        text:
            Technical string that should be filtered out.

    Returns:
        None:
            The step raises when the technical string is present.
    """
    _assert_summary_not_contains(context, text)


@then("the source audit PO catalog contents are unchanged")
def step_po_contents_unchanged(context: object) -> None:
    """Assert the dry-run source audit did not write the PO catalog.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when file contents changed.
    """
    typed = _context(context)
    after = typed.source_audit_po_path.read_text(encoding="utf-8")
    if after != typed.source_audit_po_before:
        _fail("Source audit modified the PO catalog during dry-run.")


@then("the source audit PO catalog does not exist")
def step_po_catalog_does_not_exist(context: object) -> None:
    """Assert dry-run did not create a configured PO destination.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when the preview target was created.
    """
    if _context(context).source_audit_po_path.exists():
        _fail("Source audit created a PO catalog during dry-run.")


@then('the source audit PO catalog contains the generated entry "{text}"')
def step_po_catalog_contains_generated_entry(context: object, text: str) -> None:
    """Assert generated PO catalog contains one requested gettext msgid.

    Args:
        context:
            Behave scenario context.
        text:
            Expected generated gettext msgid.

    Returns:
        None:
            The step raises when the entry is absent.
    """
    _assert_po_entry_count(context, text=text, expected_count=1)


@then('the source audit PO catalog contains one entry "{text}"')
def step_po_catalog_contains_one_entry(context: object, text: str) -> None:
    """Assert generated PO catalog does not duplicate one gettext msgid.

    Args:
        context:
            Behave scenario context.
        text:
            Expected unique gettext msgid.

    Returns:
        None:
            The step raises when the count differs.
    """
    _assert_po_entry_count(context, text=text, expected_count=1)


@then('the source audit PO catalog does not contain the generated entry "{text}"')
def step_po_catalog_omits_generated_entry(context: object, text: str) -> None:
    """Assert disabled translation source scanning does not write one msgid.

    Args:
        context:
            Behave scenario context.
        text:
            Gettext msgid that must remain absent.

    Returns:
        None:
            The step raises when the entry exists.
    """
    _assert_po_entry_count(context, text=text, expected_count=0)


@then("the source audit summary reports 1 generated PO entry")
def step_summary_reports_generated_entry(context: object) -> None:
    """Assert source catalog summary reports one persisted PO entry.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when summary count differs.
    """
    _assert_summary_contains(context, "Generated entries: 1")


@then('the source audit summary reports catalog destination "{relative_path}"')
def step_summary_reports_catalog_destination(
    context: object,
    relative_path: str,
) -> None:
    """Assert source catalog summary exposes the resolved destination path.

    Args:
        context:
            Behave scenario context.
        relative_path:
            Expected project-relative PO catalog path.

    Returns:
        None:
            The step raises when the destination is absent.
    """
    _assert_summary_contains(context, f"Catalog destination: {relative_path}")


@then("the source audit summary reports a missing destination catalog error")
def step_summary_reports_missing_destination_catalog_error(context: object) -> None:
    """Assert unresolved catalog selection is visible in the audit panel.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when the structured failure is absent.
    """
    _assert_summary_contains(context, "catalog-selection")
    _assert_summary_contains(context, "No compatible PO catalog exists")


@then("the source audit summary reports 1 planned PO entry")
def step_summary_reports_planned_entry(context: object) -> None:
    """Assert source catalog dry-run summary reports one planned entry.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when summary count differs.
    """
    _assert_summary_contains(context, "Planned entries: 1")


@then("the source audit summary does not mention makemessages")
def step_summary_omits_makemessages(context: object) -> None:
    """Assert non-Django source generation does not report makemessages.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when Django-specific command output leaks.
    """
    _assert_summary_not_contains(context, "makemessages")


@then("the source audit summary reports 1 makemessages command")
def step_summary_reports_makemessages_command(context: object) -> None:
    """Assert Django source generation reports its preparatory command.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when command observation is absent.
    """
    _assert_summary_contains(context, "makemessages commands: 1")


@then("the source audit summary reports a makemessages failure")
def step_summary_reports_makemessages_failure(context: object) -> None:
    """Assert Django source generation surfaces its controlled command failure.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when controlled failure output is absent.
    """
    _assert_summary_contains(context, "Generation failures:")
    _assert_summary_contains(context, "- makemessages | es |")


@then("the source audit summary reports 1 compiled MO file")
def step_summary_reports_compiled_mo_file(context: object) -> None:
    """Assert generated PO entries reuse the configured MO compiler strategy.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when compiled MO count differs.
    """
    _assert_summary_contains(context, "Compiled MO files: 1")


@then('the source audit PO catalog translates "{text}" as "{translated}"')
def step_source_audit_catalog_translates(
    context: object,
    text: str,
    translated: str,
) -> None:
    """Assert generated PO entry contains one expected translation.

    Args:
        context:
            Behave scenario context.
        text:
            Generated source msgid.
        translated:
            Expected persisted msgstr.

    Returns:
        None:
            The step raises when persisted translation differs.
    """
    entry = polib.pofile(str(_context(context).source_audit_po_path)).find(text)
    if entry is None or entry.msgstr != translated:
        _fail(f"Expected {text!r} to be translated as {translated!r}.")


@then('the source audit PO catalog leaves the generated entry "{text}" empty')
def step_source_audit_catalog_leaves_empty(context: object, text: str) -> None:
    """Assert generated PO entry remains untranslated.

    Args:
        context:
            Behave scenario context.
        text:
            Generated source msgid.

    Returns:
        None:
            The step raises when entry is missing or translated.
    """
    entry = polib.pofile(str(_context(context).source_audit_po_path)).find(text)
    if entry is None or entry.msgstr:
        _fail(f"Expected generated entry {text!r} to remain empty.")


@then("the source audit summary reports 0 translated entries")
def step_source_audit_summary_reports_no_translations(context: object) -> None:
    """Assert source-audit generation reports no automatic translations.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when summary metric differs.
    """
    _assert_summary_contains(context, "Translated entries: 0")


@then("the source audit summary reports 1 provider translation")
def step_source_audit_summary_reports_provider_translation(context: object) -> None:
    """Assert source-audit generation reports one provider translation.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when summary metric differs.
    """
    _assert_summary_contains(context, "Translated via provider: 1")


@then("the source audit summary reports 1 cache translation")
def step_source_audit_summary_reports_cache_translation(context: object) -> None:
    """Assert source-audit generation reports one cached translation.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when summary metric differs.
    """
    _assert_summary_contains(context, "Translated from cache: 1")


@then("the source audit translation provider was not called")
def step_source_audit_provider_not_called(context: object) -> None:
    """Assert cache or dry-run handling avoided external provider calls.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when provider calls were recorded.
    """
    requests = _context(context).source_audit_translation_provider.requests
    if requests:
        _fail(
            f"Expected no source-audit translation provider calls, found {requests!r}."
        )


@then("the source audit summary reports stats-only enabled")
def step_source_audit_summary_reports_stats_only(context: object) -> None:
    """Assert source-audit generation reports statistics-only mode.

    Args:
        context:
            Behave scenario context.

    Returns:
        None:
            The step raises when the summary omits statistics-only mode.
    """
    _assert_summary_contains(context, "Source catalog stats only: enabled")


@then('the source audit summary reports a translation failure for "{text}"')
def step_source_audit_summary_reports_translation_failure(
    context: object,
    text: str,
) -> None:
    """Assert one per-item source-audit translation failure is visible.

    Args:
        context:
            Behave scenario context.
        text:
            Failed source msgid.

    Returns:
        None:
            The step raises when failure attribution is absent.
    """
    _assert_summary_contains(context, "Translation failures:")
    _assert_summary_contains(context, f"msgid '{text}'")


@then('the source audit summary reports scanner origin "{origin}"')
def step_summary_reports_scanner_origin(context: object, origin: str) -> None:
    """Assert the audit summary includes a scanner origin.

    Args:
        context:
            Behave scenario context.
        origin:
            Expected scanner framework key.

    Returns:
        None:
            The step raises when the origin is absent.
    """
    _assert_summary_contains(context, f"Scanner origins: {origin}")


def _register_project(typed: SourceAuditBDDContext) -> None:
    """Register the source-audit fixture through the frontend shell.

    Args:
        typed:
            Typed Behave context.

    Returns:
        None:
            Project editor flow is saved through the shell.
    """
    typed.shell.open_project_editor_create()
    editor = local_only_site_editor(
        name="Source Audit Project",
        local_path=str(typed.source_audit_project_path),
        options=LocalOnlySiteOptions(
            framework_type=typed.source_audit_framework,
            default_locale=_source_audit_locale(typed.source_audit_framework),
            compile_mo=getattr(typed, "source_audit_compile_mo", False),
            dry_run=getattr(typed, "source_audit_generation_dry_run", False),
            stats_only=getattr(typed, "source_audit_stats_only", False),
            use_external_translator=getattr(
                typed,
                "source_audit_use_external_translator",
                False,
            ),
            scan_source_strings=getattr(
                typed,
                "source_audit_scan_source_strings",
                False,
            ),
            generate_source_entries=getattr(
                typed,
                "source_audit_generate_source_entries",
                False,
            ),
        ),
    )
    typed.shell.save_new_project(
        replace(
            editor,
            catalog_destination_override=(
                typed.source_audit_catalog_destination_override
            ),
        )
    )


def _source_audit_locale(framework_type: str) -> str:
    """Return fixture locale selected for one source-audit framework.

    Args:
        framework_type:
            Framework key stored on the BDD context.

    Returns:
        str:
            Locale matching the fixture catalog layout.
    """
    if framework_type == "wordpress":
        return "es_ES"
    return "es"


def _source_catalog_destination_settings(
    typed: SourceAuditBDDContext,
) -> POCatalogDestinationSettings:
    """Return source catalog destination settings loaded through the shell.

    Args:
        typed:
            Typed Behave context containing the frontend shell.

    Returns:
        POCatalogDestinationSettings:
            Current persisted explicit destination defaults.

    Raises:
        AssertionError:
            Raised when settings state cannot be loaded.
    """
    typed.shell.open_settings()
    state = typed.shell.settings_state
    if state is None:
        _fail("Settings state was not loaded for source catalog defaults.")
    return state.app_settings.source_catalog_destination_settings


def _save_source_catalog_destination_settings(
    typed: SourceAuditBDDContext,
    settings: POCatalogDestinationSettings,
) -> None:
    """Persist source catalog destination settings through the frontend shell.

    Args:
        typed:
            Typed Behave context containing the frontend shell.
        settings:
            Updated explicit destination defaults.

    Returns:
        None:
            Settings are saved through the same operator-facing workflow.

    Raises:
        AssertionError:
            Raised when settings state cannot be loaded.
    """
    state = typed.shell.settings_state
    if state is None:
        _fail("Settings state was not loaded for source catalog defaults.")
    typed.shell.update_settings_draft(
        replace(
            state.app_settings,
            source_catalog_destination_settings=settings,
        )
    )
    typed.shell.save_settings()


def _assert_summary_contains(context: object, expected: str) -> None:
    """Assert the current audit summary contains text.

    Args:
        context:
            Behave scenario context.
        expected:
            Expected summary fragment.

    Returns:
        None:
            The step raises when the fragment is absent.
    """
    summary = _summary_text(context)
    if expected not in summary:
        _fail(f"Expected audit summary to contain: {expected}")


def _assert_summary_not_contains(context: object, unexpected: str) -> None:
    """Assert the current audit summary does not contain text.

    Args:
        context:
            Behave scenario context.
        unexpected:
            Unexpected summary fragment.

    Returns:
        None:
            The step raises when the fragment is present.
    """
    summary = _summary_text(context)
    if unexpected in summary:
        _fail(f"Expected audit summary to omit: {unexpected}")


def _assert_translation_summary_contains(context: object, expected: str) -> None:
    """Assert the current translation summary contains one fragment.

    Args:
        context:
            Behave scenario context.
        expected:
            Expected translation summary fragment.

    Returns:
        None:
            The step raises when translation state or text is absent.
    """
    translation_state = _context(context).shell.po_processing_state
    if translation_state is None:
        _fail("Translation state was not created.")
    if expected not in translation_state.summary:
        _fail(f"Expected translation summary to contain: {expected}")


def _assert_po_entry_count(context: object, *, text: str, expected_count: int) -> None:
    """Assert PO fixture contains exactly ``expected_count`` matching msgids.

    Args:
        context:
            Behave scenario context.
        text:
            Gettext msgid to count.
        expected_count:
            Required matching entry count.

    Returns:
        None:
            The step raises when persisted count differs.
    """
    catalog_text = _context(context).source_audit_po_path.read_text(encoding="utf-8")
    count = catalog_text.count(f'msgid "{text}"')
    if count != expected_count:
        _fail(f"Expected {expected_count} PO entries for {text!r}, found {count}.")


def _summary_text(context: object) -> str:
    """Return the current audit summary text.

    Args:
        context:
            Behave scenario context.

    Returns:
        str:
            Audit summary text.

    Raises:
        AssertionError:
            Raised when no audit state exists.
    """
    audit_state = _context(context).shell.audit_state
    if audit_state is None:
        _fail("Audit state was not created.")
    return audit_state.findings_summary


def _write_po_catalog(
    *,
    project_path: Path,
    locale: str,
    domain: str,
    msgids: tuple[str, ...],
    root_name: str = "locale",
) -> Path:
    """Write a small gettext PO catalog fixture.

    Args:
        project_path:
            Project root receiving the catalog.
        locale:
            Locale directory name.
        domain:
            Gettext domain filename stem.
        msgids:
            Entries to include in the catalog.
        root_name:
            Locale root directory name.

    Returns:
        Path:
            Written PO catalog path.
    """
    po_path = project_path / root_name / locale / "LC_MESSAGES" / f"{domain}.po"
    po_path.parent.mkdir(parents=True)
    entries = [
        'msgid ""',
        'msgstr ""',
        '"Language: es\\n"',
        "",
    ]
    for msgid in msgids:
        entries.extend([f'msgid "{msgid}"', f'msgstr "{msgid} translated"', ""])
    po_path.write_text("\n".join(entries), encoding="utf-8")
    return po_path


def _write_wordpress_po_catalog(
    project_path: Path,
    msgids: tuple[str, ...],
) -> Path:
    """Write a small WordPress language-pack PO catalog fixture.

    Args:
        project_path:
            Project root receiving the catalog.
        msgids:
            Entries to include in the catalog.

    Returns:
        Path:
            Written PO catalog path.
    """
    po_path = project_path / "wp-content" / "languages" / "shop-es_ES.po"
    po_path.parent.mkdir(parents=True, exist_ok=True)
    entries = [
        'msgid ""',
        'msgstr ""',
        '"Language: es_ES\\n"',
        "",
    ]
    for msgid in msgids:
        entries.extend([f'msgid "{msgid}"', f'msgstr "{msgid} translated"', ""])
    po_path.write_text("\n".join(entries), encoding="utf-8")
    return po_path
