"""Reusable confirmation popup for explicit destructive UI actions.

This module centralizes small modal confirmation flows used by Kivy screens.
It keeps destructive-action presentation consistent while leaving the actual
domain or persistence mutation in the presentation shell and services.
"""

from __future__ import annotations

from collections.abc import Callable

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup

from polyglot_site_translator.presentation.kivy.widgets.actions import (
    ActionIntent,
    build_action_button,
)
from polyglot_site_translator.presentation.kivy.widgets.common import WrappedLabel


def open_confirmation_dialog(
    *,
    title: str,
    message: str,
    confirm_text: str,
    cancel_text: str,
    on_confirm: Callable[[], None],
) -> Popup:
    """Open a modal confirmation dialog and return the popup instance.

    Args:
        title:
            Popup title shown to the operator.
        message:
            Human-readable explanation of the action being confirmed.
        confirm_text:
            Label for the destructive confirmation action.
        cancel_text:
            Label for the safe cancellation action.
        on_confirm:
            Callback invoked only after the operator accepts the dialog.

    Returns:
        Popup:
            Opened Kivy popup so tests can inspect or dismiss it.
    """
    confirmation = Popup(
        title=title,
        size_hint=(0.72, 0.42),
        auto_dismiss=False,
    )
    container = BoxLayout(orientation="vertical", spacing=12, padding=12)
    container.add_widget(WrappedLabel(text=message))
    actions = BoxLayout(
        orientation="horizontal",
        spacing=12,
        size_hint_y=None,
        height=48,
    )
    confirm_button = build_action_button(
        text=confirm_text,
        intent=ActionIntent.DESTRUCTIVE,
    )
    cancel_button = build_action_button(
        text=cancel_text,
        intent=ActionIntent.SECONDARY,
    )

    def accept(_instance: object) -> None:
        """Confirm the action, dismiss the dialog, and run the callback.

        Args:
            _instance:
                Kivy button instance supplied by the release event.

        Returns:
            None:
                The popup is dismissed before the callback is invoked.
        """
        confirmation.dismiss()
        on_confirm()

    confirm_button.bind(on_release=accept)
    cancel_button.bind(on_release=lambda *_event_args: confirmation.dismiss())
    actions.add_widget(confirm_button)
    actions.add_widget(cancel_button)
    container.add_widget(actions)
    confirmation.content = container
    confirmation.open()
    return confirmation
