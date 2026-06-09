"""Typed domain models for the site registry subsystem."""

from __future__ import annotations

from dataclasses import dataclass, field

from polyglot_site_translator.domain.remote_connections.models import (
    RemoteConnectionConfig,
    RemoteConnectionConfigInput,
)
from polyglot_site_translator.domain.source_audit.catalog_destinations import (
    POCatalogDestinationPolicy,
)


@dataclass(frozen=True)
class SiteRegistrationInput:
    """Validated input payload for create/update site registry workflows.

    Attributes:
        name:
            Documented attribute exposed by this type.
        framework_type:
            Documented attribute exposed by this type.
        local_path:
            Documented attribute exposed by this type.
        default_locale:
            Documented attribute exposed by this type.
        remote_connection:
            Documented attribute exposed by this type.
        is_active:
            Documented attribute exposed by this type.
        compile_mo:
            Documented attribute exposed by this type.
        use_external_translator:
            Documented attribute exposed by this type.
        use_translation_cache:
            Documented attribute exposed by this type.
        only_fuzzy:
            Documented attribute exposed by this type.
        dry_run:
            Documented attribute exposed by this type.
        stats_only:
            Documented attribute exposed by this type.
        report_inconsistencies:
            Documented attribute exposed by this type.
        scan_source_strings:
            Whether translation should discover missing gettext source strings.
        generate_source_entries:
            Whether translation should persist discovered source strings.
        catalog_destination_override:
            Optional explicit project-level PO catalog destination policy.
    """

    name: str
    framework_type: str
    local_path: str
    default_locale: str
    remote_connection: RemoteConnectionConfigInput | None
    is_active: bool
    compile_mo: bool = field(default=True)
    use_external_translator: bool = field(default=True)
    use_translation_cache: bool = field(default=True)
    only_fuzzy: bool = field(default=False)
    dry_run: bool = field(default=False)
    stats_only: bool = field(default=False)
    report_inconsistencies: bool = field(default=False)
    scan_source_strings: bool = field(default=False)
    generate_source_entries: bool = field(default=False)
    catalog_destination_override: POCatalogDestinationPolicy | None = None


@dataclass(frozen=True)
class SiteProject:
    """A site or project persisted in the local site registry.

    Attributes:
        id:
            Documented attribute exposed by this type.
        name:
            Documented attribute exposed by this type.
        framework_type:
            Documented attribute exposed by this type.
        local_path:
            Documented attribute exposed by this type.
        default_locale:
            Documented attribute exposed by this type.
        is_active:
            Documented attribute exposed by this type.
        compile_mo:
            Documented attribute exposed by this type.
        use_external_translator:
            Documented attribute exposed by this type.
        use_translation_cache:
            Documented attribute exposed by this type.
        only_fuzzy:
            Documented attribute exposed by this type.
        dry_run:
            Documented attribute exposed by this type.
        stats_only:
            Documented attribute exposed by this type.
        report_inconsistencies:
            Documented attribute exposed by this type.
        scan_source_strings:
            Whether translation should discover missing gettext source strings.
        generate_source_entries:
            Whether translation should persist discovered source strings.
        catalog_destination_override:
            Optional explicit project-level PO catalog destination policy.
    """

    id: str
    name: str
    framework_type: str
    local_path: str
    default_locale: str
    is_active: bool
    compile_mo: bool = field(default=True)
    use_external_translator: bool = field(default=True)
    use_translation_cache: bool = field(default=True)
    only_fuzzy: bool = field(default=False)
    dry_run: bool = field(default=False)
    stats_only: bool = field(default=False)
    report_inconsistencies: bool = field(default=False)
    scan_source_strings: bool = field(default=False)
    generate_source_entries: bool = field(default=False)
    catalog_destination_override: POCatalogDestinationPolicy | None = None


@dataclass(frozen=True)
class RegisteredSite:
    """Aggregate of a persisted site project and its optional remote config.

    Attributes:
        project:
            Documented attribute exposed by this type.
        remote_connection:
            Documented attribute exposed by this type.
    """

    project: SiteProject
    remote_connection: RemoteConnectionConfig | None

    @property
    def id(self) -> str:
        """Return the persisted project identifier.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self.project.id

    @property
    def name(self) -> str:
        """Return the project name.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self.project.name

    @property
    def framework_type(self) -> str:
        """Return the project framework type.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self.project.framework_type

    @property
    def local_path(self) -> str:
        """Return the local workspace path.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self.project.local_path

    @property
    def default_locale(self) -> str:
        """Return the configured default locale.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self.project.default_locale

    @property
    def compile_mo(self) -> bool:
        """Return whether MO compilation is enabled for this project.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self.project.compile_mo

    @property
    def use_external_translator(self) -> bool:
        """Return whether external translation is enabled for this project.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self.project.use_external_translator

    @property
    def dry_run(self) -> bool:
        """Return whether translation runs in dry-run mode for this project.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self.project.dry_run

    @property
    def use_translation_cache(self) -> bool:
        """Return whether the translation cache is enabled for this project.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self.project.use_translation_cache

    @property
    def only_fuzzy(self) -> bool:
        """Return whether translation should process only fuzzy entries.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self.project.only_fuzzy

    @property
    def stats_only(self) -> bool:
        """Return whether translation runs in stats-only mode for this project.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self.project.stats_only

    @property
    def report_inconsistencies(self) -> bool:
        """Return whether variant inconsistencies are reported for this project.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self.project.report_inconsistencies

    @property
    def scan_source_strings(self) -> bool:
        """Return whether translation scans source strings before PO processing.

        Args:
            self:
                Aggregate exposing persisted project options.

        Returns:
            bool:
                Whether source-catalog generation is enabled for translation.
        """
        return self.project.scan_source_strings

    @property
    def generate_source_entries(self) -> bool:
        """Return whether translation persists discovered source strings.

        Args:
            self:
                Aggregate exposing project-level translation settings.

        Returns:
            bool:
                Persisted source-catalog generation preference.
        """
        return self.project.generate_source_entries

    @property
    def catalog_destination_override(self) -> POCatalogDestinationPolicy | None:
        """Return the optional project-level PO destination policy.

        Args:
            self:
                Registered site aggregate.

        Returns:
            POCatalogDestinationPolicy | None:
                Explicit project override or ``None``.
        """
        return self.project.catalog_destination_override

    @property
    def is_active(self) -> bool:
        """Return whether the project is active.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self.project.is_active
