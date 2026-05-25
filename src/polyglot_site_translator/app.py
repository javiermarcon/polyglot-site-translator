"""Public application entrypoints."""

from __future__ import annotations

from importlib import import_module
import os
from typing import TYPE_CHECKING, cast

from polyglot_site_translator.bootstrap import create_frontend_shell
from polyglot_site_translator.infrastructure.settings import (
    build_default_settings_service,
)
from polyglot_site_translator.presentation.contracts import FrontendServices
from polyglot_site_translator.presentation.runtime_wiring import (
    build_default_frontend_services,
)

if TYPE_CHECKING:
    from polyglot_site_translator.presentation.kivy.app import PolyglotSiteTranslatorApp


def create_kivy_app(
    services: FrontendServices | None = None,
) -> PolyglotSiteTranslatorApp:
    """Build the Kivy app after applying safe Kivy runtime defaults.

    Args:
        services:
            Optional presentation-service bundle. When omitted, the factory
            builds real configured runtime services.

    Returns:
        PolyglotSiteTranslatorApp:
            Configured Kivy application bound to a frontend shell.

    Side Effects:
        Sets ``KIVY_NO_FILELOG`` only when not already configured, before
        loading Kivy runtime modules.
    """
    os.environ.setdefault("KIVY_NO_FILELOG", "1")
    kivy_app_module = import_module("polyglot_site_translator.presentation.kivy.app")
    app_class = cast(
        "type[PolyglotSiteTranslatorApp]",
        kivy_app_module.PolyglotSiteTranslatorApp,
    )
    resolved_services = services or build_default_frontend_services(
        settings_service=build_default_settings_service()
    )
    shell = create_frontend_shell(resolved_services)
    return app_class(shell)
