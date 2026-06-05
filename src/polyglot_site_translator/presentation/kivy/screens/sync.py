"""Sync screen."""

from __future__ import annotations

from kivy.uix.screenmanager import ScreenManager

from polyglot_site_translator.presentation.frontend_shell import FrontendShell
from polyglot_site_translator.presentation.kivy.screens.base import (
    WorkflowSummaryScreen,
)
from polyglot_site_translator.presentation.kivy.widgets.common import WrappedLabel
from polyglot_site_translator.presentation.kivy.widgets.surfaces import (
    StatusBanner,
    StatusTone,
    status_tone_from_workflow_status,
)
from polyglot_site_translator.presentation.ui_localization import tr


class SyncScreen(WorkflowSummaryScreen):
    """Screen showing sync workflow state.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(
        self, *, frontend_shell: FrontendShell, manager_ref: ScreenManager
    ) -> None:
        """Build the sync summary screen and its back-navigation action.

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
            screen_name="sync",
            title="Sync",
            subtitle="Project-scoped synchronization preview and status.",
            frontend_shell=frontend_shell,
            manager_ref=manager_ref,
        )
        self.refresh()

    def refresh(self) -> None:
        """Refresh the sync summary from the latest workflow state.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.begin_summary_refresh()

        state = self._shell.sync_state
        if state is None:
            self._summary_label = WrappedLabel(text="No sync action started.")
            self._content.add_widget(
                StatusBanner(
                    title=tr("Sync not started"),
                    body=tr("Start a sync workflow from the project detail screen."),
                    tone=StatusTone.EMPTY,
                )
            )
        else:
            summary_lines = [
                f"Files: {state.files_synced}",
            ]
            if state.error_code is not None:
                summary_lines.append(f"Error Code: {state.error_code}")
            summary_lines.append(state.summary)
            self._summary_label = WrappedLabel(
                text=f"Status: {state.status}\n" + "\n".join(summary_lines)
            )
            self._content.add_widget(
                StatusBanner(
                    title=f"Sync {state.status}",
                    body="\n".join(summary_lines),
                    tone=status_tone_from_workflow_status(state.status),
                )
            )
        self.update_error_label()
