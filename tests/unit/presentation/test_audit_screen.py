"""Unit tests for source-catalog placement in the Kivy translation screen."""

from __future__ import annotations

from typing import Any, cast

from polyglot_site_translator.app import create_kivy_app
from polyglot_site_translator.presentation.view_models import (
    AuditSummaryViewModel,
    POProcessingSummaryViewModel,
)
from tests.support.frontend_doubles import build_seeded_services


def test_translation_screen_omits_synchronous_source_catalog_actions() -> None:
    """Verify source-catalog controls remain in Translate options only.

    Returns:
        None:
            Assertions reject UI-thread source scan and generation buttons.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    shell = root.get_screen("dashboard")._shell
    shell.open_projects()
    shell.select_project("wp-site")
    translation_screen = root.get_screen("po_processing")

    label_texts = [
        widget.text
        for widget in translation_screen.walk(restrict=True)
        if hasattr(widget, "text")
    ]

    assert "Scan Source Strings" not in label_texts
    assert "Generate PO Entries" not in label_texts


def test_translation_screen_renders_existing_source_scan_summary() -> None:
    """Render source-scan results inside the translation workflow summary.

    Returns:
        None:
            Assertions validate the thin presentation rendering branch.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    shell = root.get_screen("dashboard")._shell
    shell.audit_state = AuditSummaryViewModel(
        status="completed",
        findings_count=2,
        findings_summary="Detected source strings.",
    )
    translation_screen = root.get_screen("po_processing")
    translation_screen.refresh()

    label_texts = [
        widget.text
        for widget in translation_screen.walk(restrict=True)
        if hasattr(widget, "text")
    ]

    assert "Source scan completed" in label_texts
    assert "Findings: 2\nDetected source strings." in label_texts


def test_translation_screen_labels_source_scan_progress_units() -> None:
    """Label source preflight progress as scanned files instead of PO entries.

    Returns:
        None:
            Assertions protect the visible Translation progress semantics.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    shell = root.get_screen("dashboard")._shell
    shell.po_processing_state = POProcessingSummaryViewModel(
        status="running",
        processed_families=0,
        summary="Scanning source file 1 of 2.",
        progress_current=1,
        progress_total=2,
        progress_is_indeterminate=False,
        progress_label="Source files scanned",
        current_file="widget.php",
    )
    translation_screen = root.get_screen("po_processing")
    translation_screen.refresh()

    label_texts = [
        widget.text
        for widget in translation_screen.walk(restrict=True)
        if hasattr(widget, "text")
    ]

    assert any("Source files scanned: 1/2" in text for text in label_texts)
