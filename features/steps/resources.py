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
from polyglot_site_translator.domain.po_processing.contracts import (
    POTranslationProvider,
)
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


@dataclass(frozen=True)
class LocalOnlySiteOptions:
    """Configure optional local-only project editor workflow flags.

    Attributes:
        framework_type:
            Framework selected for the local-only project.
        default_locale:
            Locale selection persisted for local workflows.
        compile_mo:
            Whether generated catalogs should compile sibling MO files.
        dry_run:
            Whether write workflows should return previews only.
        stats_only:
            Whether local workflows should calculate metrics without mutation.
        use_external_translator:
            Whether local workflows may call the injected translation provider.
        use_translation_cache:
            Whether local workflows may reuse persistent translation cache values.
        scan_source_strings:
            Whether translation scans sources before PO processing.
        generate_source_entries:
            Whether translation persists source findings into PO catalogs.
    """

    framework_type: str = "unknown"
    default_locale: str = "en_US"
    compile_mo: bool = True
    dry_run: bool = False
    stats_only: bool = False
    use_external_translator: bool = False
    use_translation_cache: bool = True
    scan_source_strings: bool = False
    generate_source_entries: bool = False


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
    *,
    translation_provider: POTranslationProvider | None = None,
) -> tuple[ManagedTemporaryDirectory, FrontendShell]:
    """Build a real frontend shell backed by temporary SQLite settings.

    Args:
        context:
            Behave context receiving cleanup for its temporary settings root.
        translation_provider:
            Optional deterministic provider injected by source-audit scenarios.

    Returns:
        tuple[ManagedTemporaryDirectory, FrontendShell]:
            Managed settings directory and production-wired shell.
    """
    settings_temp_dir = managed_temporary_directory(context)
    settings_service = build_default_settings_service(
        config_dir=Path(settings_temp_dir.name)
    )
    return settings_temp_dir, create_frontend_shell(
        build_default_frontend_services(
            settings_service=settings_service,
            translation_provider=translation_provider,
        )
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
    options: LocalOnlySiteOptions | None = None,
) -> SiteEditorViewModel:
    """Build a project editor draft without a remote connection.

    Args:
        name:
            Operator-facing project name.
        local_path:
            Local workspace path.
        options:
            Optional local-only workflow settings. Defaults are created inside
            the helper to avoid shared argument state.

    Returns:
        SiteEditorViewModel:
            Draft explicitly configured without remote access.
    """
    resolved_options = options or LocalOnlySiteOptions()
    return SiteEditorViewModel(
        site_id=None,
        name=name,
        framework_type=resolved_options.framework_type,
        local_path=local_path,
        default_locale=resolved_options.default_locale,
        compile_mo=resolved_options.compile_mo,
        dry_run=resolved_options.dry_run,
        stats_only=resolved_options.stats_only,
        use_external_translator=resolved_options.use_external_translator,
        use_translation_cache=resolved_options.use_translation_cache,
        scan_source_strings=resolved_options.scan_source_strings,
        generate_source_entries=resolved_options.generate_source_entries,
        connection_type="none",
        remote_host="",
        remote_port="",
        remote_username="",
        remote_password="",
        remote_path="",
        is_active=True,
    )


def write_django_detection_markers(project_path: Path) -> None:
    """Create minimal files required for Django framework detection.

    Args:
        project_path:
            Project root to populate.

    Returns:
        None:
            Django marker files are written under ``project_path``.
    """
    project_path.mkdir()
    (project_path / "manage.py").write_text("print('manage')\n", encoding="utf-8")
    config_dir = project_path / "config"
    config_dir.mkdir()
    (config_dir / "settings.py").write_text("DEBUG = True\n", encoding="utf-8")
