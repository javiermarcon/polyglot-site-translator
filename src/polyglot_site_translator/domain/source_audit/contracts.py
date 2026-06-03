"""Contracts for source-audit scanners and orchestration."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from polyglot_site_translator.domain.po_processing.contracts import POCatalogRepository
from polyglot_site_translator.domain.po_processing.models import POFileData
from polyglot_site_translator.domain.site_registry.models import RegisteredSite
from polyglot_site_translator.domain.source_audit.catalog_destinations import (
    POCatalogDestination,
)
from polyglot_site_translator.domain.source_audit.models import (
    SourceAuditProgress,
    SourceCatalogCommandResult,
    SourceCatalogEntryDraft,
    SourceCatalogWriteResult,
    SourceStringCandidate,
)

SourceAuditProgressCallback = Callable[[SourceAuditProgress], None]


class SourceAuditScanner(Protocol):
    """Framework or language-specific source scanner contract.

    Attributes:
        framework_type:
            Stable framework or language key reported by the scanner.
        scanner_name:
            Stable scanner identifier included in findings.
    """

    @property
    def framework_type(self) -> str:
        """Return the scanner framework or language key.

        Args:
            self:
                Scanner implementation.

        Returns:
            str:
                Stable framework or language key.
        """

    @property
    def scanner_name(self) -> str:
        """Return the scanner identifier.

        Args:
            self:
                Scanner implementation.

        Returns:
            str:
                Stable scanner identifier.
        """

    def scan(
        self,
        project_path: Path,
        progress_callback: SourceAuditProgressCallback | None = None,
    ) -> tuple[SourceStringCandidate, ...]:
        """Return translatable source-string candidates for one project.

        Args:
            self:
                Scanner implementation.
            project_path:
                Local project workspace to inspect.
            progress_callback:
                Optional observer receiving bounded file-scan snapshots.

        Returns:
            tuple[SourceStringCandidate, ...]:
                Detected visible or gettext-wrapped source strings.
        """


class SourceAuditScannerRegistry(Protocol):
    """Resolve source-audit scanners for a framework type.

    Attributes:
        None:
            This protocol declares behavior only.
    """

    def resolve(self, framework_type: str) -> tuple[SourceAuditScanner, ...]:
        """Return scanners that should run for ``framework_type``.

        Args:
            self:
                Registry implementation.
            framework_type:
                Framework type resolved for the project.

        Returns:
            tuple[SourceAuditScanner, ...]:
                Framework-specific scanners plus shared language scanners.
        """


class SourceAuditPORepository(Protocol):
    """Read-only PO repository boundary required by source audit.

    Attributes:
        None:
            This protocol declares behavior only.
    """

    def discover_po_files(self, workspace_root: Path) -> tuple[POFileData, ...]:
        """Discover PO catalogs for read-only source-audit comparison.

        Args:
            self:
                Repository implementation.
            workspace_root:
                Project workspace to inspect.

        Returns:
            tuple[POFileData, ...]:
                Discovered PO catalogs.
        """


class SourceCatalogPORepository(
    SourceAuditPORepository,
    POCatalogRepository,
    Protocol,
):
    """Shared PO persistence boundary for source-catalog generation.

    Attributes:
        None:
            This protocol declares behavior only.
    """

    def add_entries(
        self,
        *,
        files: tuple[POFileData, ...],
        entries: tuple[SourceCatalogEntryDraft, ...],
    ) -> SourceCatalogWriteResult:
        """Append missing gettext entries while preserving existing catalog data.

        Args:
            self:
                Repository implementation.
            files:
                Catalogs selected for entry insertion.
            entries:
                Normalized gettext entries requested by source audit.

        Returns:
            SourceCatalogWriteResult:
                Generated, skipped, and written catalog counts.
        """

    def create_catalog(
        self,
        *,
        workspace_root: Path,
        destination: POCatalogDestination,
    ) -> POFileData:
        """Create one explicitly authorized empty PO catalog.

        Args:
            self:
                Repository implementation.
            workspace_root:
                Project workspace receiving the new catalog.
            destination:
                Validated resolved destination authorizing creation.

        Returns:
            POFileData:
                Parsed domain representation of the created catalog.
        """


class SourceCatalogGenerationStrategy(Protocol):
    """Framework-specific catalog preparation strategy.

    Attributes:
        None:
            This protocol declares behavior only.
    """

    def prepare_catalogs(
        self,
        *,
        site: RegisteredSite,
        locales: tuple[str, ...],
        dry_run: bool,
    ) -> tuple[SourceCatalogCommandResult, ...]:
        """Prepare framework catalogs before shared PO entry insertion.

        Args:
            self:
                Strategy implementation.
            site:
                Registered project receiving generated catalogs.
            locales:
                Locales selected for generation.
            dry_run:
                Whether subprocess and filesystem changes must be skipped.

        Returns:
            tuple[SourceCatalogCommandResult, ...]:
                Observable command outcomes.
        """


class SourceCatalogGenerationStrategyResolver(Protocol):
    """Resolve framework-specific catalog preparation strategies.

    Attributes:
        None:
            This protocol declares behavior only.
    """

    def resolve(self, framework_type: str) -> SourceCatalogGenerationStrategy:
        """Return catalog preparation strategy for a framework.

        Args:
            self:
                Resolver implementation.
            framework_type:
                Persisted framework type.

        Returns:
            SourceCatalogGenerationStrategy:
                Framework-specific or no-op strategy.
        """
