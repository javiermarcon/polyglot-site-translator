"""Explicitly managed resources shared by Behave scenario steps."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from operator import attrgetter
from pathlib import Path
import shutil
import tempfile
from typing import cast

from polyglot_site_translator.bootstrap import create_frontend_shell
from polyglot_site_translator.infrastructure.settings import (
    build_default_settings_service,
)
from polyglot_site_translator.presentation.frontend_shell import FrontendShell
from polyglot_site_translator.presentation.runtime_wiring import (
    build_default_frontend_services,
)
from polyglot_site_translator.presentation.view_models import SiteEditorViewModel

CleanupRegistrar = Callable[[Callable[..., object], str], None]


@dataclass(frozen=True)
class ManagedTemporaryDirectory:
    """Reference a scenario directory with deterministic cleanup.

    Attributes:
        name:
            Absolute filesystem path for the scenario workspace.
    """

    name: str


def managed_temporary_directory(context: object) -> ManagedTemporaryDirectory:
    """Create a temporary directory tied to Behave scenario cleanup.

    Args:
        context:
            Behave context receiving the cleanup registration.

    Returns:
        ManagedTemporaryDirectory:
            Reference exposing the path consumed by scenario setup.

    Side Effects:
        Creates a directory and registers recursive removal after the
        scenario finishes.
    """
    directory = tempfile.mkdtemp()
    cleanup_registrar = cast(CleanupRegistrar, attrgetter("add_cleanup")(context))
    cleanup_registrar(shutil.rmtree, directory)
    return ManagedTemporaryDirectory(name=directory)


def sqlite_frontend_shell(
    context: object,
) -> tuple[ManagedTemporaryDirectory, FrontendShell]:
    """Build a real frontend shell backed by temporary SQLite settings.

    Args:
        context:
            Behave context receiving cleanup for its temporary settings root.

    Returns:
        tuple[ManagedTemporaryDirectory, FrontendShell]:
            Managed settings directory and production-wired shell.
    """
    settings_temp_dir = managed_temporary_directory(context)
    settings_service = build_default_settings_service(
        config_dir=Path(settings_temp_dir.name)
    )
    return settings_temp_dir, create_frontend_shell(
        build_default_frontend_services(settings_service=settings_service)
    )


def ftp_site_editor(
    *,
    name: str,
    framework_type: str,
    local_path: str,
    default_locale: str = "en_US",
    use_adapter_sync_filters: bool = False,
) -> SiteEditorViewModel:
    """Build a project editor draft with the standard BDD FTP endpoint.

    Args:
        name:
            Operator-facing project name.
        framework_type:
            Framework selected or detected for the scenario.
        local_path:
            Local workspace path.
        default_locale:
            Project locale selection.
        use_adapter_sync_filters:
            Whether adapter-defined sync filtering is enabled.

    Returns:
        SiteEditorViewModel:
            Draft configured for the deterministic FTP fixture.
    """
    return SiteEditorViewModel(
        site_id=None,
        name=name,
        framework_type=framework_type,
        local_path=local_path,
        default_locale=default_locale,
        compile_mo=True,
        connection_type="ftp",
        remote_host="ftp.example.com",
        remote_port="21",
        remote_username="deploy",
        remote_password="super-secret",
        remote_path="/public_html",
        is_active=True,
        use_adapter_sync_filters=use_adapter_sync_filters,
    )


def local_only_site_editor(
    *,
    name: str,
    local_path: str,
    framework_type: str = "unknown",
) -> SiteEditorViewModel:
    """Build a project editor draft without a remote connection.

    Args:
        name:
            Operator-facing project name.
        local_path:
            Local workspace path.
        framework_type:
            Framework selected for the local-only project.

    Returns:
        SiteEditorViewModel:
            Draft explicitly configured without remote access.
    """
    return SiteEditorViewModel(
        site_id=None,
        name=name,
        framework_type=framework_type,
        local_path=local_path,
        default_locale="en_US",
        connection_type="none",
        remote_host="",
        remote_port="",
        remote_username="",
        remote_password="",
        remote_path="",
        is_active=True,
    )
