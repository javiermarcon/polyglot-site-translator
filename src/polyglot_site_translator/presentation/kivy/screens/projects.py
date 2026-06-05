"""Projects list screen."""

from __future__ import annotations

from kivy.uix.screenmanager import ScreenManager

from polyglot_site_translator.presentation.frontend_shell import FrontendShell
from polyglot_site_translator.presentation.kivy.screens.base import BaseShellScreen
from polyglot_site_translator.presentation.kivy.widgets.actions import (
    ActionIntent,
    ActionRow,
    build_action_button,
)
from polyglot_site_translator.presentation.kivy.widgets.common import (
    AppButton,
    WrappedLabel,
)
from polyglot_site_translator.presentation.kivy.widgets.confirmation_dialog import (
    open_confirmation_dialog,
)
from polyglot_site_translator.presentation.kivy.widgets.surfaces import (
    AppCard,
    EmptyStatePanel,
    SectionHeader,
)
from polyglot_site_translator.presentation.ui_localization import tr


class ProjectsScreen(BaseShellScreen):
    """Screen showing registered projects.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(
        self, *, frontend_shell: FrontendShell, manager_ref: ScreenManager
    ) -> None:
        """Build the project list screen and its navigation actions.

        Args:
            self:
                Value supplied to this callable.
            frontend_shell:
                Value supplied to this callable.
            manager_ref:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        super().__init__(
            screen_name="projects",
            title="Projects",
            subtitle="Browse the managed sites and applications registry.",
            frontend_shell=frontend_shell,
            manager_ref=manager_ref,
        )
        self._list_label = WrappedLabel()
        self._project_buttons: list[AppButton] = []
        self._delete_project_buttons: list[AppButton] = []
        self.refresh()

    def _go_dashboard(self, *_args: object) -> None:
        """Handle go dashboard.

        Args:
            self:
                Value supplied to this callable.
            *_args:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._shell.open_dashboard()
        self.show_route("dashboard")

    def _open_project(self, project_id: str) -> None:
        """Open project.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._shell.select_project(project_id)
        self.show_route("project_detail")

    def visible_project_action_counts(self) -> tuple[int, int]:
        """Return the current visible open/delete action counts.

        Args:
            self:
                Projects screen instance.

        Returns:
            tuple[int, int]:
                Count of visible open-project buttons followed by visible
                delete-project buttons.
        """
        return (len(self._project_buttons), len(self._delete_project_buttons))

    def open_delete_project_confirmation(
        self,
        project_id: str,
        project_name: str,
    ) -> None:
        """Open the destructive confirmation dialog for one project.

        Args:
            self:
                Projects screen instance.
            project_id:
                Persisted project identifier to delete after confirmation.
            project_name:
                Human-readable project name shown in the confirmation dialog.

        Returns:
            None:
                The dialog owns the final confirmation callback.
        """
        open_confirmation_dialog(
            title=tr("Delete Project?"),
            message=tr(
                "This removes {project_name} from the local project registry. "
                "Project files on disk are not deleted."
            ).format(project_name=project_name),
            confirm_text=tr("Delete"),
            cancel_text=tr("Cancel"),
            on_confirm=lambda: self._delete_project_after_confirmation(project_id),
        )

    def _open_create_project(self, *_args: object) -> None:
        """Open create project.

        Args:
            self:
                Value supplied to this callable.
            *_args:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._shell.open_project_editor_create()
        self.show_route("project_editor")

    def _delete_project_after_confirmation(self, project_id: str) -> None:
        """Delete one project after the explicit confirmation gate.

        Args:
            self:
                Projects screen instance.
            project_id:
                Persisted project identifier selected by the operator.

        Returns:
            None:
                The shell state is refreshed and the projects route is shown.
        """
        self._shell.delete_project(project_id)
        self.refresh()
        self.show_route("projects")

    def refresh(self) -> None:
        """Refresh the visible project list from the catalog-backed shell state.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.clear_content()
        self._project_buttons = []
        self._delete_project_buttons = []
        actions = ActionRow()
        dashboard_button = build_action_button(
            text=tr("Back to Dashboard"),
            intent=ActionIntent.SECONDARY,
        )
        register_button = build_action_button(
            text=tr("Register Project"),
            intent=ActionIntent.PRIMARY,
        )
        dashboard_button.bind(on_release=self._go_dashboard)
        register_button.bind(on_release=self._open_create_project)
        actions.add_widget(dashboard_button)
        actions.add_widget(register_button)
        self._content.add_widget(actions)

        if self._shell.projects_state.projects:
            for project in self._shell.projects_state.projects:
                card = AppCard()
                card.add_widget(
                    SectionHeader(
                        title=f"{project.name} [{project.framework}]",
                        description=f"{project.local_path} ({project.status})",
                    )
                )
                button = build_action_button(
                    text=tr("Open {project_name}").format(project_name=project.name),
                    intent=ActionIntent.SECONDARY,
                )
                button.bind(
                    on_release=lambda *_args, pid=project.id: self._open_project(pid)
                )
                delete_button = build_action_button(
                    text=tr("Delete"),
                    intent=ActionIntent.DESTRUCTIVE,
                )
                delete_button.bind(
                    on_release=(
                        lambda *_args, pid=project.id, name=project.name: (
                            self.open_delete_project_confirmation(pid, name)
                        )
                    )
                )
                self._project_buttons.append(button)
                self._delete_project_buttons.append(delete_button)
                card_actions = ActionRow()
                card_actions.add_widget(button)
                card_actions.add_widget(delete_button)
                card.add_widget(card_actions)
                self._content.add_widget(card)
        else:
            empty_panel = EmptyStatePanel(
                title=tr("No projects registered"),
                body=self._shell.projects_state.empty_message or "",
            )
            self._list_label = empty_panel.body_label
            self._content.add_widget(empty_panel)

        self.update_error_label()
