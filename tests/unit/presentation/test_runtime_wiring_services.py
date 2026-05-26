"""Additional tests for runtime wiring and frontend test doubles."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest

from polyglot_site_translator.infrastructure.remote_connections.registry import (
    RemoteConnectionRegistry,
)
from polyglot_site_translator.infrastructure.settings import (
    build_default_settings_service,
)
from polyglot_site_translator.presentation.errors import ControlledServiceError
from polyglot_site_translator.presentation.runtime_wiring import (
    build_default_frontend_services,
)
from polyglot_site_translator.presentation.view_models import SiteEditorViewModel
from polyglot_site_translator.services.remote_connections import RemoteConnectionService
from tests.support.frontend_doubles import (
    FailingSiteRegistryCatalogService,
    InMemoryProjectRegistryManagementService,
    build_seeded_services,
)


def _build_editor(*, connection_type: str, remote_host: str) -> SiteEditorViewModel:
    """Build a site editor draft for remote-connection tests.

    Args:
        connection_type:
            Remote connection type selected by the operator.
        remote_host:
            Remote host value entered by the operator.

    Returns:
        Site editor view model with deterministic defaults for the test.
    """
    return SiteEditorViewModel(
        site_id=None,
        name="Site",
        framework_type="wordpress",
        local_path="/workspace/site",
        default_locale="en_US",
        connection_type=connection_type,
        remote_host=remote_host,
        remote_port="21",
        remote_username="deploy",
        remote_password="secret",
        remote_path="/remote/path",
        is_active=True,
    )


def _seeded_registry() -> InMemoryProjectRegistryManagementService:
    """Return the concrete seeded registry test double.

    Returns:
        Concrete registry management test double used by seeded services.
    """
    services = build_seeded_services()
    return cast(InMemoryProjectRegistryManagementService, services.registry)


def test_seeded_registry_fake_reports_success_for_configured_remote_connection() -> (
    None
):
    """Verify seeded registry fake reports success for configured connection.

    Returns:
        None.
    """
    registry = _seeded_registry()

    result = registry.test_remote_connection(
        _build_editor(connection_type="ftp", remote_host="ftp.example.com")
    )

    assert result.success is True
    assert result.error_code is None


def test_seeded_registry_fake_reports_invalid_configuration_without_remote() -> None:
    """Verify seeded registry fake reports invalid configuration without remote.

    Returns:
        None.
    """
    registry = _seeded_registry()

    result = registry.test_remote_connection(
        _build_editor(connection_type="none", remote_host="")
    )

    assert result.success is False
    assert result.error_code == "invalid_remote_config"
    assert (
        result.message
        == "Remote connection test requires a configured remote connection."
    )


def test_runtime_services_allow_catalog_replacement_with_failure_double(
    tmp_path: Path,
) -> None:
    """Verify runtime services allow catalog replacement with failure double.

    Args:
        tmp_path:
            Temporary directory supplied by pytest.

    Returns:
        None.
    """
    settings_service = build_default_settings_service(config_dir=tmp_path / "config")

    services = replace(
        build_default_frontend_services(settings_service=settings_service),
        catalog=FailingSiteRegistryCatalogService(),
    )

    with pytest.raises(ControlledServiceError, match="temporarily unavailable"):
        services.catalog.list_projects()


def test_build_default_frontend_services_accepts_injected_remote_connection_service(
    tmp_path: Path,
) -> None:
    """Verify runtime wiring accepts an injected remote connection service.

    Args:
        tmp_path:
            Temporary directory supplied by pytest.

    Returns:
        None.
    """
    settings_service = build_default_settings_service(config_dir=tmp_path / "config")
    injected_remote_service = RemoteConnectionService(
        registry=RemoteConnectionRegistry.discover_installed()
    )

    services = build_default_frontend_services(
        settings_service=settings_service,
        remote_connection_service=injected_remote_service,
    )

    assert services.catalog.list_projects() == []


def test_failing_site_registry_catalog_service_raises_controlled_errors() -> None:
    """Verify failing site registry catalog service raises controlled errors.

    Returns:
        None.
    """
    service = FailingSiteRegistryCatalogService()

    with pytest.raises(ControlledServiceError, match="temporarily unavailable\\."):
        service.list_projects()

    with pytest.raises(
        ControlledServiceError, match="temporarily unavailable for missing-site\\."
    ):
        service.get_project_detail("missing-site")
