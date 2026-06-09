"""Root widget builder for the Kivy shell."""

from __future__ import annotations

from collections.abc import Callable

from kivy.uix.screenmanager import NoTransition, ScreenManager

from polyglot_site_translator.presentation.frontend_shell import FrontendShell
from polyglot_site_translator.presentation.kivy.screens.dashboard import DashboardScreen
from polyglot_site_translator.presentation.kivy.screens.po_processing import (
    POProcessingScreen,
)
from polyglot_site_translator.presentation.kivy.screens.project_detail import (
    ProjectDetailScreen,
)
from polyglot_site_translator.presentation.kivy.screens.project_editor import (
    ProjectEditorScreen,
)
from polyglot_site_translator.presentation.kivy.screens.projects import ProjectsScreen
from polyglot_site_translator.presentation.kivy.screens.settings import SettingsScreen
from polyglot_site_translator.presentation.kivy.screens.sync import SyncScreen
from polyglot_site_translator.presentation.router import RouteName
from polyglot_site_translator.presentation.view_models import AppSettingsViewModel


def build_root_widget(
    frontend_shell: FrontendShell,
    apply_runtime_settings: Callable[[AppSettingsViewModel], None] | None = None,
) -> ScreenManager:
    """Create the ScreenManager used by the Kivy app.

    Args:
        frontend_shell:
            Value supplied to this callable.
        apply_runtime_settings:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    manager = ScreenManager(transition=NoTransition())
    screens = [
        DashboardScreen(frontend_shell=frontend_shell, manager_ref=manager),
        ProjectsScreen(frontend_shell=frontend_shell, manager_ref=manager),
        ProjectDetailScreen(frontend_shell=frontend_shell, manager_ref=manager),
        ProjectEditorScreen(frontend_shell=frontend_shell, manager_ref=manager),
        SyncScreen(frontend_shell=frontend_shell, manager_ref=manager),
        POProcessingScreen(frontend_shell=frontend_shell, manager_ref=manager),
        SettingsScreen(
            frontend_shell=frontend_shell,
            manager_ref=manager,
            apply_runtime_settings=apply_runtime_settings,
        ),
    ]
    for screen in screens:
        manager.add_widget(screen)
    manager.current = _resolve_initial_screen_name(frontend_shell)
    return manager


def _resolve_initial_screen_name(frontend_shell: FrontendShell) -> str:
    """Map the shell route to the corresponding screen name.

    Args:
        frontend_shell:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    route_name = frontend_shell.router.current.name
    if route_name is RouteName.PROJECT_DETAIL:
        return "project_detail"
    if route_name is RouteName.PROJECT_EDITOR:
        return "project_editor"
    if route_name is RouteName.PO_PROCESSING:
        return "po_processing"
    return route_name.value
