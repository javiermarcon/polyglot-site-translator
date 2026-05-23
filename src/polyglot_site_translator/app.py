"""Public application entrypoints."""

from __future__ import annotations

import os

os.environ.setdefault("KIVY_NO_FILELOG", "1")

from polyglot_site_translator.bootstrap import create_frontend_shell
from polyglot_site_translator.infrastructure.settings import (
    build_default_settings_service,
)
from polyglot_site_translator.presentation.contracts import FrontendServices
from polyglot_site_translator.presentation.kivy.app import PolyglotSiteTranslatorApp
from polyglot_site_translator.presentation.runtime_wiring import (
    build_default_frontend_services,
)


def create_kivy_app(
    services: FrontendServices | None = None,
) -> PolyglotSiteTranslatorApp:
    """Build the Kivy app with injectable presentation services.

    Args:
        services:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    resolved_services = services or build_default_frontend_services(
        settings_service=build_default_settings_service()
    )
    shell = create_frontend_shell(resolved_services)
    return PolyglotSiteTranslatorApp(shell)
