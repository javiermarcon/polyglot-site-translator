"""Tests for reusable Kivy confirmation dialogs.

The tests replace Kivy's popup object with a local fake so button wiring can be
validated without opening a graphical window or touching domain services.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, cast

from pytest import MonkeyPatch

from polyglot_site_translator.presentation.kivy.widgets.confirmation_dialog import (
    open_confirmation_dialog,
)


@dataclass
class _FakeConfirmationPopup:
    """Test helper for confirmation popup construction.

    Attributes:
        title:
            Popup title captured from constructor arguments.
        size_hint:
            Popup size hint captured from constructor arguments.
        auto_dismiss:
            Whether the popup allows implicit dismissal.
        content:
            Widget tree assigned by the confirmation helper.
        opened:
            Whether the popup was opened.
        dismissed:
            Whether the popup was dismissed.
    """

    title: str = ""
    size_hint: tuple[float, float] | None = None
    auto_dismiss: bool = False
    content: object | None = None
    opened: bool = False
    dismissed: bool = False

    def open(self) -> None:
        """Mark the fake popup as opened.

        Args:
            self:
                Fake popup instance.

        Returns:
            None:
                The opened flag is updated.
        """
        self.opened = True

    def dismiss(self) -> None:
        """Mark the fake popup as dismissed.

        Args:
            self:
                Fake popup instance.

        Returns:
            None:
                The dismissed flag is updated.
        """
        self.dismissed = True


def test_confirmation_dialog_opens_and_confirms(
    monkeypatch: MonkeyPatch,
) -> None:
    """Verify confirmation dialog invokes callback only after acceptance.

    Args:
        monkeypatch:
            Pytest monkeypatch helper used to replace Kivy's popup class.

    Returns:
        None:
            Assertions validate modal construction and accept/cancel wiring.

    Raises:
        AssertionError:
            Raised when the constructed fake popup content is not Kivy-like.
    """
    built: list[_FakeConfirmationPopup] = []
    confirmed: list[bool] = []

    def build_popup(
        *,
        title: str,
        size_hint: tuple[float, float],
        auto_dismiss: bool,
    ) -> Any:
        """Build one fake popup for the confirmation helper.

        Args:
            title:
                Popup title.
            size_hint:
                Popup size hint.
            auto_dismiss:
                Whether the popup can close implicitly.

        Returns:
            Any:
                Fake popup compatible with the helper under test.
        """
        popup = _FakeConfirmationPopup(
            title=title,
            size_hint=size_hint,
            auto_dismiss=auto_dismiss,
        )
        built.append(popup)
        return popup

    monkeypatch.setattr(
        "polyglot_site_translator.presentation.kivy.widgets.confirmation_dialog.Popup",
        build_popup,
    )

    popup = open_confirmation_dialog(
        title="Delete Project?",
        message="Delete the selected project.",
        confirm_text="Delete",
        cancel_text="Cancel",
        on_confirm=lambda: confirmed.append(True),
    )

    assert popup is built[0]
    assert built[0].title == "Delete Project?"
    assert built[0].opened is True
    assert confirmed == []

    content = cast(Any, built[0].content)
    if not hasattr(content, "children"):
        msg = "Confirmation content should expose Kivy children."
        raise AssertionError(msg)
    actions = content.children[0]
    confirm_button = actions.children[1]
    cancel_button = actions.children[0]
    cancel_button.dispatch("on_release")
    assert built[0].dismissed is True
    assert confirmed == []

    built[0].dismissed = False
    confirm_button.dispatch("on_release")
    assert built[0].dismissed is True
    assert confirmed == [True]
