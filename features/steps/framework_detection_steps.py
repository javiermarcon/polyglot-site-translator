"""BDD steps for framework detection through the project flow."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import tempfile
from typing import NoReturn, Protocol, TypeVar, cast

import behave as behave_module  # type: ignore[import-untyped]

from polyglot_site_translator.bootstrap import create_frontend_shell
from polyglot_site_translator.infrastructure.settings import (
    build_default_settings_service,
)
from polyglot_site_translator.presentation.frontend_shell import FrontendShell
from polyglot_site_translator.presentation.runtime_wiring import (
    build_default_frontend_services,
)
from polyglot_site_translator.presentation.view_models import SiteEditorViewModel

StepFunction = TypeVar("StepFunction", bound=Callable[..., object])

given = cast(
    Callable[[str], Callable[[StepFunction], StepFunction]], behave_module.given
)
when = cast(Callable[[str], Callable[[StepFunction], StepFunction]], behave_module.when)
then = cast(Callable[[str], Callable[[StepFunction], StepFunction]], behave_module.then)


def _raise_bdd_expectation_failure(location: str) -> NoReturn:
    """Raise an explicit Behave expectation failure.

    Args:
        location:
            Source location of the failed BDD expectation.

    Returns:
        value:
            This helper never returns; it always raises AssertionError.

    Raises:
        AssertionError:
            Raised every time this helper is called so Behave reports the
            step as failed without relying on optimized-away assertions.
    """
    message = f"BDD expectation failed at {location}."
    raise AssertionError(message)


MIN_MATCHED_FRAMEWORK_FINDINGS = 2


class BehaveFrameworkDetectionContext(Protocol):
    """BDD helper for BehaveFrameworkDetectionContext.

    Attributes:
        shell:
            Documented attribute exposed by this type.
        project_temp_dir:
            Documented attribute exposed by this type.
        settings_temp_dir:
            Documented attribute exposed by this type.
        detected_project_path:
            Documented attribute exposed by this type.
    """

    shell: FrontendShell
    project_temp_dir: tempfile.TemporaryDirectory[str]
    settings_temp_dir: tempfile.TemporaryDirectory[str]
    detected_project_path: Path


def _context_with_shell(context: object) -> BehaveFrameworkDetectionContext:
    """Handle context with shell.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return cast(BehaveFrameworkDetectionContext, context)


@given(
    "the frontend shell is wired with framework detection and "
    "SQLite-backed site registry services"
)
def step_sqlite_site_registry_shell(context: object) -> None:
    """Run the BDD step for sqlite site registry shell.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    typed_context.settings_temp_dir = tempfile.TemporaryDirectory()
    typed_context.project_temp_dir = tempfile.TemporaryDirectory()
    settings_service = build_default_settings_service(
        config_dir=Path(typed_context.settings_temp_dir.name)
    )
    typed_context.shell = create_frontend_shell(
        build_default_frontend_services(settings_service=settings_service)
    )


@given("a local WordPress project exists")
def step_local_wordpress_project(context: object) -> None:
    """Run the BDD step for local wordpress project.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    project_path = Path(typed_context.project_temp_dir.name) / "wordpress-site"
    project_path.mkdir()
    (project_path / "wp-config.php").write_text("<?php\n", encoding="utf-8")
    (project_path / "wp-content").mkdir()
    (project_path / "wp-includes").mkdir()
    typed_context.detected_project_path = project_path


@given("a local Django project exists")
def step_local_django_project(context: object) -> None:
    """Run the BDD step for local django project.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    project_path = Path(typed_context.project_temp_dir.name) / "django-site"
    project_path.mkdir()
    (project_path / "manage.py").write_text("print('manage')\n", encoding="utf-8")
    config_dir = project_path / "config"
    config_dir.mkdir()
    (config_dir / "settings.py").write_text("DEBUG = True\n", encoding="utf-8")
    (config_dir / "wsgi.py").write_text("application = object()\n", encoding="utf-8")
    typed_context.detected_project_path = project_path


@given("a local Flask project exists")
def step_local_flask_project(context: object) -> None:
    """Run the BDD step for local flask project.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    project_path = Path(typed_context.project_temp_dir.name) / "flask-site"
    project_path.mkdir()
    (project_path / "app.py").write_text(
        "from flask import Flask\napp = Flask(__name__)\n",
        encoding="utf-8",
    )
    (project_path / "babel.cfg").write_text("[python: **.py]\n", encoding="utf-8")
    (project_path / "translations").mkdir()
    typed_context.detected_project_path = project_path


@given("a local generic project exists")
def step_local_generic_project(context: object) -> None:
    """Run the BDD step for local generic project.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    project_path = Path(typed_context.project_temp_dir.name) / "generic-site"
    project_path.mkdir()
    (project_path / "README.txt").write_text("generic\n", encoding="utf-8")
    typed_context.detected_project_path = project_path


@given("a local project with partial WordPress evidence exists")
def step_local_partial_wordpress_project(context: object) -> None:
    """Run the BDD step for local partial wordpress project.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    project_path = Path(typed_context.project_temp_dir.name) / "partial-wordpress-site"
    project_path.mkdir()
    (project_path / "wp-content").mkdir()
    typed_context.detected_project_path = project_path


@when("the operator registers the local project using the detected path")
def step_register_detected_path(context: object) -> None:
    """Run the BDD step for register detected path.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    typed_context.shell.open_project_editor_create()
    typed_context.shell.save_new_project(
        SiteEditorViewModel(
            site_id=None,
            name="Detected Project",
            framework_type="customapp",
            local_path=str(typed_context.detected_project_path),
            default_locale="en_US",
            connection_type="ftp",
            remote_host="ftp.example.com",
            remote_port="21",
            remote_username="deploy",
            remote_password="super-secret",
            remote_path="/public_html",
            is_active=True,
        )
    )


@when("the operator starts the audit workflow from the detected project")
def step_start_audit_for_detected_project(context: object) -> None:
    """Run the BDD step for start audit for detected project.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    typed_context.shell.start_audit()


@when("the operator opens the create project workflow for framework selection")
def step_open_create_project_for_framework_selection(context: object) -> None:
    """Run the BDD step for open create project for framework selection.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    typed_context.shell.open_project_editor_create()


@then('the project detail shows the detected framework "{framework_name}"')
def step_assert_detected_framework(context: object, framework_name: str) -> None:
    """Run the BDD step for assert detected framework.

    Args:
        context:
            Value supplied to this callable.
        framework_name:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    if typed_context.shell.project_detail_state is None:
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:276"
        )
    if typed_context.shell.project_detail_state.project.framework != framework_name:
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:277"
        )


@then("the project detail shows framework detection evidence")
def step_assert_detection_evidence(context: object) -> None:
    """Run the BDD step for assert detection evidence.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    if typed_context.shell.project_detail_state is None:
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:293"
        )
    if (
        "Framework detection:"
        not in typed_context.shell.project_detail_state.metadata_summary
    ):
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:294"
        )


@then("the project detail shows that no framework was detected")
def step_assert_no_framework_detected(context: object) -> None:
    """Run the BDD step for assert no framework detected.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    if typed_context.shell.project_detail_state is None:
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:313"
        )
    if (
        "No framework detected"
        not in typed_context.shell.project_detail_state.metadata_summary
    ):
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:314"
        )


@then("the stored project framework keeps the operator-provided value")
def step_assert_provided_framework_kept(context: object) -> None:
    """Run the BDD step for assert provided framework kept.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    if typed_context.shell.project_detail_state is None:
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:333"
        )
    if typed_context.shell.project_detail_state.project.framework != "Customapp":
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:334"
        )


@then("the project detail shows framework detection warnings")
def step_assert_detection_warnings(context: object) -> None:
    """Run the BDD step for assert detection warnings.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    if typed_context.shell.project_detail_state is None:
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:350"
        )
    metadata_summary = typed_context.shell.project_detail_state.metadata_summary.lower()
    if "partial wordpress evidence" not in metadata_summary:
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:352"
        )


@then("the audit preview shows zero framework findings")
def step_assert_zero_framework_findings(context: object) -> None:
    """Run the BDD step for assert zero framework findings.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    if typed_context.shell.audit_state is None:
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:368"
        )
    if typed_context.shell.audit_state.findings_count != 0:
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:369"
        )


@then("the audit preview explains that no supported framework was detected")
def step_assert_no_framework_detected_in_audit(context: object) -> None:
    """Run the BDD step for assert no framework detected in audit.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    if typed_context.shell.audit_state is None:
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:385"
        )
    if (
        "No supported framework was detected"
        not in typed_context.shell.audit_state.findings_summary
    ):
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:386"
        )


@then("the audit preview shows matched framework findings")
def step_assert_matched_framework_findings(context: object) -> None:
    """Run the BDD step for assert matched framework findings.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed_context = _context_with_shell(context)
    if typed_context.shell.audit_state is None:
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:409"
        )
    if typed_context.shell.audit_state.findings_count < MIN_MATCHED_FRAMEWORK_FINDINGS:
        raise AssertionError


@then("the audit preview lists framework evidence")
def step_assert_framework_evidence_in_audit(context: object) -> None:
    """Run the BDD step for assert framework evidence in audit.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed_context = _context_with_shell(context)
    if typed_context.shell.audit_state is None:
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:431"
        )
    summary = typed_context.shell.audit_state.findings_summary
    if "wp-config.php" not in summary:
        raise AssertionError
    if "wp-content/" not in summary:
        raise AssertionError


@then("the framework combo shows the auto-discovered supported options")
def step_assert_framework_combo_options(context: object) -> None:
    """Run the BDD step for assert framework combo options.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed_context = _context_with_shell(context)
    if typed_context.shell.project_editor_state is None:
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:452"
        )
    if [
        option.label
        for option in typed_context.shell.project_editor_state.framework_options
    ] != ["Unknown", "Django", "Flask", "WordPress"]:
        _raise_bdd_expectation_failure(
            "features/steps/framework_detection_steps.py:453"
        )
