"""Application service for the site registry use cases."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from polyglot_site_translator.domain.framework_detection.models import (
    FrameworkDescriptor,
    FrameworkDetectionResult,
    unknown_framework_descriptor,
)
from polyglot_site_translator.domain.remote_connections.models import (
    RemoteConnectionConfig,
    RemoteConnectionTestResult,
    RemoteConnectionTypeDescriptor,
)
from polyglot_site_translator.domain.site_registry.contracts import (
    SiteRegistryRepository,
)
from polyglot_site_translator.domain.site_registry.errors import (
    SiteRegistryValidationError,
)
from polyglot_site_translator.domain.site_registry.locales import (
    normalize_default_locale,
)
from polyglot_site_translator.domain.site_registry.models import (
    RegisteredSite,
    SiteProject,
    SiteRegistrationInput,
)
from polyglot_site_translator.domain.site_registry.validation import require_text
from polyglot_site_translator.services.framework_detection import (
    FrameworkDetectionService,
)
from polyglot_site_translator.services.remote_connections import RemoteConnectionService


class SiteRegistryService:
    """Orchestrate site registry validation and CRUD workflows.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(
        self,
        repository: SiteRegistryRepository,
        framework_detection_service: FrameworkDetectionService | None = None,
        remote_connection_service: RemoteConnectionService | None = None,
    ) -> None:
        """Store persistence and optional helper services used by registry workflows.

        Args:
            self:
                Value supplied to this callable.
            repository:
                Value supplied to this callable.
            framework_detection_service:
                Value supplied to this callable.
            remote_connection_service:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._repository = repository
        self._framework_detection_service = framework_detection_service
        self._remote_connection_service = remote_connection_service

    def create_site(self, registration: SiteRegistrationInput) -> RegisteredSite:
        """Validate and create a new site registry record.

        Args:
            self:
                Value supplied to this callable.
            registration:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        site_id = f"site-{uuid4().hex}"
        return self._repository.create_site(
            RegisteredSite(
                project=SiteProject(
                    id=site_id,
                    name=require_text(registration.name, "Site name"),
                    framework_type=_resolve_framework_type(
                        registration=registration,
                        framework_detection_service=self._framework_detection_service,
                    ),
                    local_path=require_text(registration.local_path, "Local path"),
                    default_locale=normalize_default_locale(
                        registration.default_locale
                    ),
                    compile_mo=registration.compile_mo,
                    use_external_translator=registration.use_external_translator,
                    use_translation_cache=registration.use_translation_cache,
                    only_fuzzy=registration.only_fuzzy,
                    dry_run=registration.dry_run,
                    stats_only=registration.stats_only,
                    report_inconsistencies=registration.report_inconsistencies,
                    scan_source_strings=registration.scan_source_strings,
                    generate_source_entries=registration.generate_source_entries,
                    catalog_destination_override=(
                        registration.catalog_destination_override
                    ),
                    is_active=registration.is_active,
                ),
                remote_connection=_resolve_remote_connection(
                    site_project_id=site_id,
                    registration=registration,
                    remote_connection_service=self._remote_connection_service,
                ),
            )
        )

    def list_sites(self) -> list[RegisteredSite]:
        """Return persisted site registry records.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self._repository.list_sites()

    def get_site(self, site_id: str) -> RegisteredSite:
        """Return a persisted site registry record.

        Args:
            self:
                Value supplied to this callable.
            site_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self._repository.get_site(site_id)

    def update_site(
        self,
        *,
        site_id: str,
        registration: SiteRegistrationInput,
    ) -> RegisteredSite:
        """Validate and update an existing site registry record.

        Args:
            self:
                Value supplied to this callable.
            site_id:
                Value supplied to this callable.
            registration:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        existing_site = self._repository.get_site(site_id)
        return self._repository.update_site(
            RegisteredSite(
                project=SiteProject(
                    id=existing_site.id,
                    name=require_text(registration.name, "Site name"),
                    framework_type=_resolve_framework_type(
                        registration=registration,
                        framework_detection_service=self._framework_detection_service,
                    ),
                    local_path=require_text(registration.local_path, "Local path"),
                    default_locale=normalize_default_locale(
                        registration.default_locale
                    ),
                    compile_mo=registration.compile_mo,
                    use_external_translator=registration.use_external_translator,
                    use_translation_cache=registration.use_translation_cache,
                    only_fuzzy=registration.only_fuzzy,
                    dry_run=registration.dry_run,
                    stats_only=registration.stats_only,
                    report_inconsistencies=registration.report_inconsistencies,
                    scan_source_strings=registration.scan_source_strings,
                    generate_source_entries=registration.generate_source_entries,
                    catalog_destination_override=(
                        registration.catalog_destination_override
                    ),
                    is_active=registration.is_active,
                ),
                remote_connection=_resolve_remote_connection(
                    site_project_id=existing_site.id,
                    registration=registration,
                    remote_connection_service=self._remote_connection_service,
                ),
            )
        )

    def delete_site(self, site_id: str) -> None:
        """Delete a persisted site registry record.

        Args:
            self:
                Value supplied to this callable.
            site_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._repository.delete_site(site_id)

    def detect_framework(self, project_path: str) -> FrameworkDetectionResult:
        """Return the current framework detection result for a local path.

        Args:
            self:
                Value supplied to this callable.
            project_path:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        if self._framework_detection_service is None:
            return FrameworkDetectionResult.unmatched(
                project_path=project_path,
                warnings=["Framework detection is not configured."],
            )
        return self._framework_detection_service.detect_project(Path(project_path))

    def list_supported_frameworks(self) -> list[FrameworkDescriptor]:
        """Return framework metadata from the configured detection service.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        if self._framework_detection_service is None:
            return [unknown_framework_descriptor()]
        return self._framework_detection_service.list_supported_frameworks()

    def list_supported_connection_types(self) -> list[RemoteConnectionTypeDescriptor]:
        """Return the discoverable remote connection catalog.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        if self._remote_connection_service is None:
            return []
        return self._remote_connection_service.list_supported_connection_types()

    def can_test_remote_connection(self, registration: SiteRegistrationInput) -> bool:
        """Return whether the given registration has a complete remote config.

        Args:
            self:
                Value supplied to this callable.
            registration:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        if self._remote_connection_service is None:
            return False
        return self._remote_connection_service.can_test_connection(
            registration.remote_connection
        )

    def test_remote_connection(
        self,
        registration: SiteRegistrationInput,
    ) -> RemoteConnectionTestResult:
        """Validate and test a remote connection draft without persisting it.

        Args:
            self:
                Value supplied to this callable.
            registration:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            SiteRegistryValidationError:
                Raised when this callable hits the corresponding error path.
        """
        if self._remote_connection_service is None:
            msg = "Remote connection testing is not configured."
            raise SiteRegistryValidationError(msg)
        remote_connection = self._remote_connection_service.validate_optional_config(
            registration.remote_connection
        )
        if remote_connection is None:
            msg = "Remote connection test requires a configured remote connection."
            raise SiteRegistryValidationError(msg)
        return self._remote_connection_service.test_connection(remote_connection)


def _resolve_framework_type(
    *,
    registration: SiteRegistrationInput,
    framework_detection_service: FrameworkDetectionService | None,
) -> str:
    """Resolve framework type.

    Args:
        registration:
            Value supplied to this callable.
        framework_detection_service:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    provided_framework_type = require_text(
        registration.framework_type, "Framework type"
    )
    if framework_detection_service is None:
        return provided_framework_type
    detected = framework_detection_service.detect_project(registration.local_path)
    if detected.matched:
        return detected.framework_type
    return provided_framework_type


def _resolve_remote_connection(
    *,
    site_project_id: str,
    registration: SiteRegistrationInput,
    remote_connection_service: RemoteConnectionService | None,
) -> RemoteConnectionConfig | None:
    """Resolve remote connection.

    Args:
        site_project_id:
            Value supplied to this callable.
        registration:
            Value supplied to this callable.
        remote_connection_service:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    if remote_connection_service is None:
        return None
    validated_config = remote_connection_service.validate_optional_config(
        registration.remote_connection
    )
    if validated_config is None:
        return None
    return RemoteConnectionConfig(
        id=f"remote-{site_project_id}",
        site_project_id=site_project_id,
        connection_type=validated_config.connection_type,
        host=validated_config.host,
        port=validated_config.port,
        username=validated_config.username,
        password=validated_config.password,
        remote_path=validated_config.remote_path,
        flags=validated_config.flags,
    )
