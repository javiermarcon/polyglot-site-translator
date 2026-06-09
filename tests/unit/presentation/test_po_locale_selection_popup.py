"""Tests for the PO locale selection popup."""

from __future__ import annotations

from importlib import import_module

from pytest import MonkeyPatch

from polyglot_site_translator.presentation.view_models import (
    TranslationOptionsViewModel,
    TranslationWorkflowRequestViewModel,
)

POLocaleSelectionPopup = import_module(
    "polyglot_site_translator.presentation.kivy.widgets.po_locale_selection_popup"
).POLocaleSelectionPopup


def _build_options() -> TranslationOptionsViewModel:
    """Handle build options.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return TranslationOptionsViewModel(
        compile_mo=True,
        use_external_translator=False,
        use_translation_cache=False,
        only_fuzzy=True,
        dry_run=True,
        stats_only=False,
        report_inconsistencies=True,
        scan_source_strings=True,
        generate_source_entries=True,
    )


def test_po_locale_selection_popup_preloads_default_locales() -> None:
    """Verify po locale selection popup preloads default locales.

    Returns:
        value:
            Structured value returned by this callable.
    """
    popup = POLocaleSelectionPopup(
        default_locales="es_ES,es_AR",
        default_options=_build_options(),
        on_confirm=lambda _request: None,
    )

    assert popup.title == "Translate Project"
    assert popup._locales_input.text == "es_ES,es_AR"
    assert popup._compile_mo_switch.active is True
    assert popup._use_external_translator_switch.active is False
    assert popup._use_translation_cache_switch.active is False
    assert popup._only_fuzzy_switch.active is True
    assert popup._dry_run_switch.active is True
    assert popup._stats_only_switch.active is False
    assert popup._report_inconsistencies_switch.active is True
    assert popup._scan_source_strings_switch.active is True
    assert popup._generate_source_entries_switch.active is True
    assert tuple(popup.size_hint) == (0.86, 0.9)
    assert len(popup._toggle_rows) == 9
    assert popup._toggle_rows[0].height == 74
    assert popup._toggle_rows[0].children[-1].children[-1].text == (
        "Scan Source Strings"
    )
    assert popup._options_scroll.children[0] is popup._options_container


def test_po_locale_selection_popup_normalizes_and_confirms_locales(
    monkeypatch: MonkeyPatch,
) -> None:
    """Verify po locale selection popup normalizes and confirms locales.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    popup = POLocaleSelectionPopup(
        default_locales="es_ES",
        default_options=TranslationOptionsViewModel(
            compile_mo=False,
            use_external_translator=False,
            use_translation_cache=False,
            only_fuzzy=False,
            dry_run=False,
            stats_only=False,
            report_inconsistencies=False,
            scan_source_strings=False,
            generate_source_entries=False,
        ),
        on_confirm=lambda _request: None,
    )
    confirmed: list[TranslationWorkflowRequestViewModel] = []
    dismiss_calls: list[str] = []

    def record_confirm(request: TranslationWorkflowRequestViewModel) -> None:
        """Handle record confirm.

        Args:
            request:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        confirmed.append(request)

    monkeypatch.setattr(popup, "_on_confirm", record_confirm)
    monkeypatch.setattr(popup, "dismiss", lambda: dismiss_calls.append("dismiss"))
    popup._locales_input.text = "es_ES, es_AR"
    popup._compile_mo_switch.active = True
    popup._use_external_translator_switch.active = True
    popup._use_translation_cache_switch.active = True
    popup._only_fuzzy_switch.active = True
    popup._dry_run_switch.active = True
    popup._stats_only_switch.active = True
    popup._report_inconsistencies_switch.active = True
    popup._scan_source_strings_switch.active = True
    popup._generate_source_entries_switch.active = True

    popup._submit()

    assert confirmed == [
        TranslationWorkflowRequestViewModel(
            locales="es_ES,es_AR",
            options=TranslationOptionsViewModel(
                compile_mo=True,
                use_external_translator=True,
                use_translation_cache=True,
                only_fuzzy=True,
                dry_run=True,
                stats_only=True,
                report_inconsistencies=True,
                scan_source_strings=True,
                generate_source_entries=True,
            ),
        )
    ]
    assert dismiss_calls == ["dismiss"]


def test_po_locale_selection_popup_keeps_open_when_locales_are_invalid() -> None:
    """Verify po locale selection popup keeps open when locales are invalid.

    Returns:
        value:
            Structured value returned by this callable.
    """
    popup = POLocaleSelectionPopup(
        default_locales="es_ES",
        default_options=TranslationOptionsViewModel(),
        on_confirm=lambda _request: None,
    )
    popup._locales_input.text = "asad@"

    popup._submit()

    assert popup._error_label.text == (
        "Selected locales must be a valid locale or a comma-separated list of valid "
        "locales. Invalid values: asad@."
    )


def test_po_locale_selection_popup_rejects_generation_without_source_scan() -> None:
    """Keep the popup open when generation is enabled without source scanning.

    Returns:
        None:
            Assertions validate the explicit dependency between both options.
    """
    confirmed: list[TranslationWorkflowRequestViewModel] = []
    popup = POLocaleSelectionPopup(
        default_locales="es_ES",
        default_options=TranslationOptionsViewModel(),
        on_confirm=confirmed.append,
    )
    popup._generate_source_entries_switch.active = True

    popup._submit()

    assert popup._error_label.text == (
        "Source PO entry generation requires source scanning."
    )
    assert confirmed == []


def test_po_locale_selection_popup_builds_consistent_toggle_row_copy() -> None:
    """Verify po locale selection popup builds consistent toggle row copy.

    Returns:
        value:
            Structured value returned by this callable.
    """
    popup = POLocaleSelectionPopup(
        default_locales="es_ES",
        default_options=TranslationOptionsViewModel(),
        on_confirm=lambda _request: None,
    )

    titles = [row.children[-1].children[-1].text for row in popup._toggle_rows]

    assert titles == [
        "Scan Source Strings",
        "Generate Missing PO Entries",
        "Compile MO Files",
        "Use External Translator",
        "Use Translation Cache",
        "Only Fuzzy Entries",
        "Dry-run",
        "Stats Only",
        "Report Inconsistencies",
    ]
    assert popup._options_scroll.children[0] is popup._options_container
    assert popup.content.children[-1] is popup._options_scroll
