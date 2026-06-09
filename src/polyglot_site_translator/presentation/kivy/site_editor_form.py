"""Shared Kivy widgets for the site/project editor (create and edit)."""

from collections.abc import Callable, Iterable

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.spinner import Spinner
from kivy.uix.switch import Switch
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from polyglot_site_translator.presentation.kivy.design_tokens import COMPONENT_SIZES
from polyglot_site_translator.presentation.kivy.theme import get_active_theme
from polyglot_site_translator.presentation.kivy.widgets.common import (
    AppButton,
    SurfaceBoxLayout,
    WrappedLabel,
)
from polyglot_site_translator.presentation.kivy.widgets.forms import LabeledFieldCard
from polyglot_site_translator.presentation.kivy.widgets.password_visibility import (
    build_password_row_with_visibility_toggle,
)
from polyglot_site_translator.presentation.view_models import (
    ProjectEditorSectionViewModel,
    SettingsOptionViewModel,
    SettingsSectionViewModel,
)

_EditorSection = ProjectEditorSectionViewModel | SettingsSectionViewModel


def add_editor_section_description(
    panel: SurfaceBoxLayout,
    text: str,
) -> None:
    """Append muted explanatory copy to an editor navigation panel.

    Args:
        panel:
            Container that receives the explanatory label.
        text:
            Context-specific explanation rendered above navigation buttons.

    Returns:
        None:
            The provided panel is mutated in place.

    Side Effects:
        Adds a configured Kivy label to ``panel``.
    """
    panel.add_widget(WrappedLabel(text=text, font_size=14, color_role="text_muted"))


def add_editor_section_buttons(
    panel: SurfaceBoxLayout,
    sections: Iterable[_EditorSection],
    *,
    selected_section_key: str,
    button_height: int,
    on_select: Callable[[str], None],
) -> None:
    """Append navigation buttons for an editor section collection.

    Args:
        panel:
            Container that receives the section buttons.
        sections:
            Ordered setting or project-editor sections to display.
        selected_section_key:
            Key of the selected section, whose control is disabled.
        button_height:
            Fixed button height supplied by the owning layout.
        on_select:
            Callback invoked when an operator chooses another section.

    Returns:
        None:
            The provided panel is mutated in place.

    Side Effects:
        Adds configured Kivy buttons to ``panel``.
    """
    for section in sections:
        button = AppButton(
            text=f"{section.title}\n{section.description}",
            primary=section.key == selected_section_key,
            height=button_height,
        )
        button.disabled = section.key == selected_section_key
        button.bind(on_release=lambda _widget, key=section.key: on_select(key))
        panel.add_widget(button)


def build_site_editor_text_input(value: str, *, password: bool = False) -> TextInput:
    """Styled single-line ``TextInput`` for site editor fields.

    Args:
        value:
            Value supplied to this callable.
        password:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    palette = get_active_theme()
    return TextInput(
        text=value,
        multiline=False,
        password=password,
        size_hint_y=None,
        height=COMPONENT_SIZES.input_height,
        background_color=palette.input_background,
        foreground_color=palette.text_primary,
        cursor_color=palette.text_primary,
    )


def build_site_editor_spinner(*, values: list[str], current_label: str) -> Spinner:
    """Styled ``Spinner`` for framework and connection-type options.

    Args:
        values:
            Value supplied to this callable.
        current_label:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    palette = get_active_theme()
    return Spinner(
        text=current_label,
        values=values,
        size_hint_y=None,
        height=COMPONENT_SIZES.input_height,
        background_color=palette.input_background,
        color=palette.text_primary,
    )


def build_site_editor_field_card(label: str, field: Widget) -> SurfaceBoxLayout:
    """Label plus control, matching other site editor sections.

    Args:
        label:
            Value supplied to this callable.
        field:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return LabeledFieldCard(label=label, field=field)


def build_editor_information_card(*, title: str, body: str) -> SurfaceBoxLayout:
    """Build a heading and explanatory body card for an editor panel.

    Args:
        title:
            Heading presented to the operator.
        body:
            Explanatory text displayed below the heading.

    Returns:
        SurfaceBoxLayout:
            Height-bound card styled for informational editor content.
    """
    card = SurfaceBoxLayout(
        orientation="vertical",
        spacing=6,
        padding=16,
        size_hint_y=None,
        background_role="card_background",
    )
    card.bind(minimum_height=card.setter("height"))
    card.add_widget(WrappedLabel(text=title, font_size=18, bold=True))
    card.add_widget(WrappedLabel(text=body, font_size=14, color_role="text_muted"))
    return card


def build_editor_help_card(*, title: str, help_text: str) -> SurfaceBoxLayout:
    """Build a titled help card used around settings editor controls.

    Args:
        title:
            Field-group title displayed to the operator.
        help_text:
            Supporting description for the contained field controls.

    Returns:
        SurfaceBoxLayout:
            Height-bound subtle-background card for editor inputs.
    """
    card = build_editor_control_card(title=title)
    card.add_widget(WrappedLabel(text=help_text, font_size=13, color_role="text_muted"))
    return card


def build_editor_toggle_help_card(
    *,
    title: str,
    help_text: str,
    row_text: str,
    active: bool,
) -> tuple[SurfaceBoxLayout, Switch]:
    """Build a themed editor help card containing one boolean switch.

    Args:
        title:
            Card heading rendered above the toggle row.
        help_text:
            Muted copy explaining the persisted option.
        row_text:
            Visible label rendered next to the switch.
        active:
            Initial boolean value loaded into the switch.

    Returns:
        tuple[SurfaceBoxLayout, Switch]:
            The themed card and switch retained by the owning screen.
    """
    card = build_editor_help_card(title=title, help_text=help_text)
    row = BoxLayout(orientation="horizontal", spacing=12, size_hint_y=None, height=40)
    row.add_widget(WrappedLabel(text=row_text))
    toggle = Switch(active=active, size_hint=(None, None), size=(72, 36))
    row.add_widget(toggle)
    card.add_widget(row)
    return card, toggle


def build_editor_control_card(*, title: str) -> SurfaceBoxLayout:
    """Build a subtle editor card with a standard control title.

    Args:
        title:
            Field-group title displayed to the operator.

    Returns:
        SurfaceBoxLayout:
            Height-bound card ready for editor controls.
    """
    card = SurfaceBoxLayout(
        orientation="vertical",
        spacing=8,
        padding=14,
        size_hint_y=None,
        background_role="card_subtle_background",
    )
    card.bind(minimum_height=card.setter("height"))
    card.add_widget(WrappedLabel(text=title, font_size=16, bold=True))
    return card


def build_editor_section_panel(
    *,
    title: str,
    description: str,
    spacing: int,
    description_font_size: int,
) -> SurfaceBoxLayout:
    """Build the shared heading area for an editable section panel.

    Args:
        title:
            Heading for the selected section.
        description:
            Supporting explanation of the selected section.
        spacing:
            Vertical gap used by the owning screen's layout.
        description_font_size:
            Font size used for the supporting explanation.

    Returns:
        SurfaceBoxLayout:
            Height-bound content panel ready for section-specific controls.
    """
    panel = SurfaceBoxLayout(
        orientation="vertical",
        spacing=spacing,
        padding=20,
        size_hint_y=None,
        background_role="card_background",
    )
    panel.bind(minimum_height=panel.setter("height"))
    panel.add_widget(WrappedLabel(text=title, font_size=22, bold=True))
    panel.add_widget(
        WrappedLabel(
            text=description,
            font_size=description_font_size,
            color_role="text_muted",
        )
    )
    return panel


def build_remote_password_field_card(
    initial_password: str,
) -> tuple[TextInput, SurfaceBoxLayout]:
    """Remote password ``TextInput`` with show/hide toggle inside a labeled card.

    Args:
        initial_password:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    text_input = build_site_editor_text_input(initial_password, password=True)
    row = build_password_row_with_visibility_toggle(text_input)
    return text_input, build_site_editor_field_card("Remote Password", row)


def find_option_label(options: list[SettingsOptionViewModel], value: str) -> str:
    """Resolve a stored option value to its display label.

    Args:
        options:
            Value supplied to this callable.
        value:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        LookupError:
            Raised when this callable hits the corresponding error path.
    """
    for option in options:
        if option.value == value:
            return option.label
    msg = f"Unknown option value: {value}"
    raise LookupError(msg)


def find_option_value(options: list[SettingsOptionViewModel], label: str) -> str:
    """Resolve a spinner label to its persisted option value.

    Args:
        options:
            Value supplied to this callable.
        label:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        LookupError:
            Raised when this callable hits the corresponding error path.
    """
    for option in options:
        if option.label == label:
            return option.value
    msg = f"Unknown option label: {label}"
    raise LookupError(msg)
