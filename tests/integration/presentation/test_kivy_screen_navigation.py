"""Integration tests for Kivy screen callbacks and navigation helpers."""

from __future__ import annotations

from typing import Any, cast

from pytest import MonkeyPatch

from polyglot_site_translator.app import create_kivy_app
from polyglot_site_translator.presentation.kivy.screens.base import (
    _route_to_screen_name,
)
from polyglot_site_translator.presentation.view_models import (
    POProcessingSummaryViewModel,
    ProjectDetailStateViewModel,
    ProjectSummaryViewModel,
    SyncStatusViewModel,
    TranslationOptionsViewModel,
    TranslationWorkflowRequestViewModel,
)
from tests.support.frontend_doubles import build_seeded_services


def test_dashboard_screen_buttons_navigate_to_projects_and_settings() -> None:
    """Verify dashboard screen buttons navigate to projects and settings.

    Returns:
        value:
            Structured value returned by this callable.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    dashboard_screen = root.get_screen("dashboard")

    root.current = "dashboard"
    dashboard_screen._open_projects()
    assert root.current == "projects"

    root.current = "dashboard"
    dashboard_screen._open_settings()
    assert root.current == "settings"

    root.current = "dashboard"
    dashboard_screen.refresh()
    assert len(dashboard_screen._content.children) == 1


def test_projects_screen_refresh_and_navigation_cover_empty_and_populated_states() -> (
    None
):
    """Verify projects screen refresh and navigation cover empty and populated states.

    Returns:
        value:
            Structured value returned by this callable.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    projects_screen = root.get_screen("projects")
    shell = projects_screen._shell

    shell.projects_state = shell.projects_state.__class__(
        projects=[],
        empty_message="No projects registered yet.",
    )
    projects_screen.refresh()
    assert projects_screen._list_label.text == "No projects registered yet."

    shell.open_projects()
    root.current = "projects"
    projects_screen.refresh()
    assert projects_screen.visible_project_action_counts() == (2, 2)

    projects_screen._open_project("wp-site")
    assert root.current == "project_detail"

    projects_screen._go_dashboard()
    assert root.current == "dashboard"

    root.current = "projects"
    projects_screen._open_create_project()
    assert root.current == "project_editor"


def test_projects_screen_delete_action_requires_confirmation(
    monkeypatch: MonkeyPatch,
) -> None:
    """Verify projects screen routes deletion through a confirmation popup.

    Args:
        monkeypatch:
            Pytest monkeypatch helper used to replace the popup opener.

    Returns:
        None:
            Assertions validate the confirmation payload and shell state.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    projects_screen = root.get_screen("projects")
    app.shell.open_projects()
    root.current = "projects"
    captured_callbacks: list[Any] = []
    captured_messages: list[str] = []

    def _capture_confirmation(**kwargs: Any) -> None:
        """Capture confirmation arguments instead of opening a Kivy popup.

        Args:
            **kwargs:
                Confirmation dialog keyword arguments.

        Returns:
            None:
                The callback and message are stored for assertions.
        """
        captured_messages.append(kwargs["message"])
        captured_callbacks.append(kwargs["on_confirm"])

    monkeypatch.setattr(
        "polyglot_site_translator.presentation.kivy.screens.projects."
        "open_confirmation_dialog",
        _capture_confirmation,
    )

    projects_screen.open_delete_project_confirmation("wp-site", "Marketing Site")

    assert "Marketing Site" in captured_messages[0]
    assert [project.id for project in app.shell.projects_state.projects] == [
        "wp-site",
        "dj-admin",
    ]
    captured_callbacks[0]()
    assert [project.id for project in app.shell.projects_state.projects] == ["dj-admin"]
    assert root.current == "projects"


def test_project_detail_screen_refresh_edit_sync_and_audit_actions_navigate() -> None:
    """Verify project detail screen refresh edit sync and audit actions navigate.

    Returns:
        value:
            Structured value returned by this callable.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    detail_screen = root.get_screen("project_detail")
    shell = detail_screen._shell

    shell.project_detail_state = None
    detail_screen.refresh()
    assert detail_screen._detail_label.text == "No project selected."
    root.current = "project_detail"
    detail_screen._edit_project()
    assert root.current == "project_detail"

    shell.open_projects()
    shell.select_project("wp-site")
    root.current = "project_detail"
    detail_screen.refresh()
    assert "Marketing Site [WordPress]" in detail_screen._detail_label.text
    button_texts = [
        child.text
        for layout in detail_screen._content.children
        for child in getattr(layout, "children", [])
        if hasattr(child, "text")
    ]
    assert "Sync Remote to Local" in button_texts
    detail_screen._edit_project()
    assert root.current == "project_editor"

    shell.select_project("wp-site")
    root.current = "project_detail"

    detail_screen.trigger_start_sync()
    assert root.current == "project_detail"
    assert detail_screen.sync_progress_popup is not None
    existing_sync_popup = detail_screen.sync_progress_popup

    shell.select_project("wp-site")
    root.current = "project_detail"
    detail_screen.trigger_start_sync()
    assert detail_screen.sync_progress_popup is existing_sync_popup

    shell.select_project("wp-site")
    root.current = "project_detail"
    detail_screen.trigger_start_sync_to_remote()
    assert root.current == "project_detail"
    assert detail_screen.sync_progress_popup is not None
    assert detail_screen.sync_progress_popup is existing_sync_popup

    detail_screen.clear_sync_progress_popup()
    shell.select_project("wp-site")
    root.current = "project_detail"
    detail_screen.trigger_start_sync_to_remote()
    assert detail_screen.sync_progress_popup is not None


def test_project_detail_hides_empty_available_actions_copy() -> None:
    """Verify project detail hides empty available action copy.

    Returns:
        value:
            Structured value returned by this callable.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    detail_screen = root.get_screen("project_detail")
    shell = detail_screen._shell
    shell.project_detail_state = ProjectDetailStateViewModel(
        project=ProjectSummaryViewModel(
            id="site-1",
            name="Site",
            framework="Django",
            local_path="/workspace/site",
            status="active",
        ),
        default_locale="en_US",
        configuration_summary="Locale: en_US",
        metadata_summary="Framework: Django",
        actions=[],
    )

    detail_screen.refresh()

    assert "Available actions:" not in detail_screen._detail_label.text
    assert "Actions:" not in detail_screen._detail_label.text


def test_project_detail_screen_po_processing_and_back_navigation() -> None:
    """Verify project detail screen po processing and back navigation.

    Returns:
        value:
            Structured value returned by this callable.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    detail_screen = root.get_screen("project_detail")
    shell = detail_screen._shell

    shell.select_project("wp-site")
    root.current = "project_detail"
    detail_screen._start_po_processing()
    assert detail_screen._po_locale_popup is not None
    assert len(detail_screen._po_locale_popup._toggle_rows) == 9
    assert tuple(detail_screen._po_locale_popup.size_hint) == (0.86, 0.9)
    detail_screen._confirm_po_processing(
        TranslationWorkflowRequestViewModel(
            locales="en_US",
            options=TranslationOptionsViewModel(
                compile_mo=True,
                use_external_translator=True,
            ),
        )
    )
    assert root.current == "po_processing"

    shell.project_detail_state = None
    detail_screen._start_po_processing()
    assert detail_screen._po_locale_popup is not None

    shell.select_project("wp-site")
    root.current = "project_detail"
    detail_screen._back_to_projects()
    assert root.current == "projects"


def test_workflow_screens_render_empty_and_loaded_states_and_return_to_detail() -> None:
    """Verify workflow screens render empty and loaded states and return to detail.

    Returns:
        value:
            Structured value returned by this callable.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    shell = root.get_screen("dashboard")._shell
    shell.open_projects()
    shell.select_project("wp-site")

    sync_screen = root.get_screen("sync")
    shell.sync_state = None
    sync_screen.refresh()
    assert sync_screen.summary_text == "No sync action started."
    shell.start_sync()
    sync_screen.refresh()
    assert "Files: 12" in sync_screen.summary_text
    sync_screen._back_to_project()
    assert root.current == "project_detail"

    shell.select_project("wp-site")
    po_screen = root.get_screen("po_processing")
    shell.po_processing_state = None
    po_screen.refresh()
    assert po_screen.summary_text == "No translation action started."
    shell.start_po_processing()
    po_screen.refresh()
    assert "Families: 4" in po_screen.summary_text
    assert "Progress: 0/0" in po_screen.summary_text
    assert "Completed entries: 0/0" in po_screen.summary_text
    assert po_screen._progress_bar.value == 1
    po_screen._back_to_project()
    assert root.current == "project_detail"

    shell.project_detail_state = None
    root.current = "po_processing"
    po_screen._back_to_project()
    assert root.current == "project_detail"


def test_sync_screen_back_navigation_without_selected_project() -> None:
    """Verify sync-screen back navigation without selected project.

    Returns:
        value:
            Structured value returned by this callable.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    shell = root.get_screen("dashboard")._shell
    shell.project_detail_state = None

    sync_screen = root.get_screen("sync")
    root.current = "sync"
    sync_screen._back_to_project()
    assert root.current == "project_detail"


def test_sync_screen_refresh_includes_error_code_when_present() -> None:
    """Verify sync screen refresh includes error code when present.

    Returns:
        value:
            Structured value returned by this callable.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    sync_screen = root.get_screen("sync")
    shell = root.get_screen("dashboard")._shell
    shell.sync_state = SyncStatusViewModel(
        status="failed",
        files_synced=0,
        summary="Authentication failed.",
        error_code="ssh_authentication_failed",
    )

    sync_screen.refresh()

    assert "Error Code: ssh_authentication_failed" in sync_screen.summary_text


def test_po_processing_screen_shows_current_file_and_entry() -> None:
    """Verify po processing screen shows current file and entry.

    Returns:
        value:
            Structured value returned by this callable.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    po_screen = root.get_screen("po_processing")
    shell = po_screen._shell

    shell.po_processing_state = POProcessingSummaryViewModel(
        status="running",
        processed_families=1,
        progress_current=3,
        progress_total=8,
        progress_is_indeterminate=False,
        summary="Processing PO family 1 of 2.",
        current_file="locale/messages-es_ES.po",
        current_entry="Title",
    )

    po_screen.refresh()

    assert "Current file: locale/messages-es_ES.po" in po_screen.summary_text
    assert "Current entry: Title" in po_screen.summary_text


def test_po_processing_screen_refresh_loop_and_back_navigation_branches(
    monkeypatch: MonkeyPatch,
) -> None:
    """Verify po processing screen refresh loop and back navigation branches.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    po_screen = root.get_screen("po_processing")
    shell = po_screen._shell
    shell.project_detail_state = None
    root.current = "po_processing"

    scheduled: list[Any] = []

    class _FakeEvent:
        """Test helper for FakeEvent.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        def __init__(self) -> None:
            """Initialize the test helper state.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            self.cancelled = False

        def cancel(self) -> None:
            """Handle cancel.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            self.cancelled = True

    def _schedule_interval(callback: object, _interval: float) -> _FakeEvent:
        """Handle schedule interval.

        Args:
            callback:
                Value supplied to this callable.
            _interval:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        event = _FakeEvent()
        scheduled.append(event)
        return event

    monkeypatch.setattr(
        "polyglot_site_translator.presentation.kivy.screens.po_processing.Clock.schedule_interval",
        _schedule_interval,
    )

    shell.po_processing_state = POProcessingSummaryViewModel(
        status="running",
        processed_families=1,
        progress_current=1,
        progress_total=5,
        progress_is_indeterminate=False,
        summary="Running.",
        current_file=None,
        current_entry=None,
    )
    po_screen.refresh()
    assert scheduled
    assert po_screen._refresh_event is scheduled[0]

    shell.po_processing_state = POProcessingSummaryViewModel(
        status="completed",
        processed_families=1,
        progress_current=5,
        progress_total=5,
        progress_is_indeterminate=False,
        summary="Completed.",
        current_file=None,
        current_entry=None,
    )
    po_screen.refresh()
    assert scheduled[0].cancelled is True
    assert po_screen._refresh_event is None

    po_screen._refresh_from_clock(0.1)
    po_screen.on_leave()
    assert po_screen._refresh_event is None


def test_po_processing_screen_on_leave_cancels_manual_refresh_event() -> None:
    """Verify po processing screen on leave cancels manual refresh event.

    Returns:
        value:
            Structured value returned by this callable.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    po_screen = root.get_screen("po_processing")

    class _ManualEvent:
        """Test helper for ManualEvent.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        def __init__(self) -> None:
            """Initialize the test helper state.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            self.cancelled = False

        def cancel(self) -> None:
            """Handle cancel.

            Args:
                self:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            self.cancelled = True

    manual_event = _ManualEvent()
    po_screen._refresh_event = manual_event
    po_screen.on_leave()
    assert manual_event.cancelled is True
    assert po_screen._refresh_event is None


def test_base_screen_helpers_cover_menu_building_copy_updates_and_route_mapping(
    monkeypatch: MonkeyPatch,
) -> None:
    """Verify base screen helpers cover menu building copy updates and route mapping.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    dashboard_screen = root.get_screen("dashboard")

    dashboard_screen.set_screen_copy(title="Updated Title", subtitle="Updated subtitle")
    assert dashboard_screen._screen_title.text == "Updated Title"
    assert dashboard_screen._screen_subtitle.text == "Updated subtitle"

    refresh_calls: list[str] = []

    def _record_refresh() -> None:
        """Handle record refresh.

        Returns:
            value:
                Structured value returned by this callable.
        """
        refresh_calls.append("refresh")

    monkeypatch.setattr(dashboard_screen, "refresh", _record_refresh)
    root.current = "dashboard"
    dashboard_screen.show_route("dashboard")
    assert refresh_calls == ["refresh"]

    dashboard_screen._open_application_menu()
    assert dashboard_screen._menu_dropdown is not None
    assert len(dashboard_screen._menu_dropdown.children) > 0

    dashboard_screen._open_menu_route("projects")
    assert root.current == "projects"
    assert _route_to_screen_name("po-processing") == "po_processing"


def test_base_screen_menu_opens_parent_window_exists_3372(
    monkeypatch: MonkeyPatch,
) -> None:
    """Verify base screen menu opens when parent window exists and route opens without.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    dashboard_screen = root.get_screen("dashboard")
    open_calls: list[object] = []

    class _FakeDropdown:
        """Test helper for FakeDropdown.

        Attributes:
            None: This type does not declare class-level attributes.
        """

        def __init__(self, **_kwargs: object) -> None:
            """Initialize the test helper state.

            Args:
                self:
                    Value supplied to this callable.
                **_kwargs:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            self.children: list[object] = []

        def add_widget(self, widget: object) -> None:
            """Handle add widget.

            Args:
                self:
                    Value supplied to this callable.
                widget:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            self.children.append(widget)

        @staticmethod
        def open(widget: object) -> None:
            """Handle open.

            Args:
                widget:
                    Value supplied to this callable.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            open_calls.append(widget)

        @staticmethod
        def dismiss() -> None:
            """Handle dismiss.

            Returns:
                value:
                    Structured value returned by this callable.
            """
            open_calls.append("dismissed")

    def _parent_window() -> object:
        """Handle parent window.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return object()

    monkeypatch.setattr(
        "polyglot_site_translator.presentation.kivy.screens.base.DropDown",
        _FakeDropdown,
    )
    monkeypatch.setattr(
        dashboard_screen._menu_button,
        "get_parent_window",
        _parent_window,
    )

    dashboard_screen._open_application_menu()

    assert open_calls == [dashboard_screen._menu_button]

    dashboard_screen._menu_dropdown = None
    dashboard_screen._open_menu_route("settings")
    assert root.current == "settings"


def test_base_screen_apply_theme_delegates_to_widget_tree(
    monkeypatch: MonkeyPatch,
) -> None:
    """Verify base screen apply theme delegates to widget tree.

    Args:
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    app = cast(Any, create_kivy_app(services=build_seeded_services()))
    root = app.build()
    dashboard_screen = root.get_screen("dashboard")
    calls: list[object] = []

    def _apply_theme(widget: object) -> None:
        """Handle apply theme.

        Args:
            widget:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        calls.append(widget)

    monkeypatch.setattr(
        "polyglot_site_translator.presentation.kivy.screens.base.apply_theme_to_widget_tree",
        _apply_theme,
    )

    dashboard_screen.apply_theme()

    assert calls == [dashboard_screen._container]
