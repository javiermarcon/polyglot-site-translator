"""Audit screen."""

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


class AuditScreen(WorkflowSummaryScreen):
    """Screen showing audit workflow state.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(self, *, shell: FrontendShell, manager_ref: ScreenManager) -> None:
        """Build the audit summary screen and its navigation actions.

        Args:
            self:
                Value supplied to this callable.
            shell:
                Value supplied to this callable.
            manager_ref:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        super().__init__(
            screen_name="audit",
            title="Audit",
            subtitle="Project-scoped audit overview and normalized findings summary.",
            frontend_shell=shell,
            manager_ref=manager_ref,
        )
        self.refresh()

    def refresh(self) -> None:
        """Refresh the audit summary from the latest workflow state.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.begin_summary_refresh()

        state = self._shell.audit_state
        if state is None:
            self._summary_label = WrappedLabel(text="No audit action started.")
            self._content.add_widget(
                StatusBanner(
                    title=tr("Audit not started"),
                    body=tr("Run an audit from the project detail screen."),
                    tone=StatusTone.EMPTY,
                )
            )
        else:
            self._summary_label = WrappedLabel(
                text=(
                    f"Status: {state.status}\nFindings: {state.findings_count}\n"
                    f"{state.findings_summary}"
                )
            )
            self._content.add_widget(
                StatusBanner(
                    title=f"Audit {state.status}",
                    body=(
                        f"Findings: {state.findings_count}\n{state.findings_summary}"
                    ),
                    tone=status_tone_from_workflow_status(state.status),
                )
            )
        self.update_error_label()
