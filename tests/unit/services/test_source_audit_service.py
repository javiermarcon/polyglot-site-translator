"""Unit tests for source-audit orchestration."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from polyglot_site_translator.adapters.django_source_audit import (
    DjangoSourceAuditScanner,
)
from polyglot_site_translator.adapters.source_audit_registry import (
    SourceAuditScannerRegistry,
)
from polyglot_site_translator.domain.po_processing.errors import (
    POProcessingInfrastructureError,
)
from polyglot_site_translator.domain.po_processing.models import (
    POEntryData,
    POEntryId,
    POFileData,
)
from polyglot_site_translator.domain.site_registry.models import (
    RegisteredSite,
    SiteProject,
)
from polyglot_site_translator.domain.source_audit.errors import SourceAuditError
from polyglot_site_translator.domain.source_audit.models import (
    FindingKind,
    SourceAuditProgress,
    SourceLocation,
    SourceStringCandidate,
)
from polyglot_site_translator.services.source_audit import SourceAuditService


class StaticPORepository:
    """PO repository test double for source-audit comparison.

    Attributes:
        files:
            Catalogs returned to the service without touching disk.
    """

    def __init__(self, files: tuple[POFileData, ...]) -> None:
        """Store static PO files for the service test.

        Args:
            files:
                Catalogs returned by ``discover_po_files``.

        Returns:
            None:
                The instance stores in-memory catalogs only.
        """
        self.files = files

    def discover_po_files(self, workspace_root: Path) -> tuple[POFileData, ...]:
        """Return predefined PO files for any workspace root.

        Args:
            workspace_root:
                Project path accepted to satisfy the repository contract.

        Returns:
            tuple[POFileData, ...]:
                Static catalogs supplied by the test.
        """
        return self.files


class FailingPORepository:
    """PO repository test double that raises a controlled infrastructure error.

    Attributes:
        None:
            This double is stateless.
    """

    @staticmethod
    def discover_po_files(workspace_root: Path) -> tuple[POFileData, ...]:
        """Raise a PO infrastructure error for any workspace.

        Args:
            workspace_root:
                Project path accepted to satisfy the repository contract.

        Returns:
            tuple[POFileData, ...]:
                This method never returns a catalog.

        Raises:
            POProcessingInfrastructureError:
                Always raised to exercise source-audit wrapping.
        """
        msg = f"PO discovery failed for {workspace_root}"
        raise POProcessingInfrastructureError(msg)


class StaticScanner:
    """Source scanner test double returning static candidates.

    Attributes:
        framework_type:
            Framework key accepted by the registry.
        scanner_name:
            Scanner identifier used for deduplication.
        candidates:
            Candidates returned by the scanner.
    """

    framework_type = "django"
    scanner_name = "static-source-scanner"

    def __init__(self, candidates: tuple[SourceStringCandidate, ...]) -> None:
        """Store candidates returned by the scanner.

        Args:
            candidates:
                Static candidates to return.

        Returns:
            None:
                Candidates are stored in memory.
        """
        self.candidates = candidates

    def scan(
        self,
        project_path: Path,
        progress_callback: Callable[[SourceAuditProgress], None] | None = None,
    ) -> tuple[SourceStringCandidate, ...]:
        """Return static candidates for any project path.

        Args:
            project_path:
                Project path accepted by the scanner contract.
            progress_callback:
                Optional observer accepted by the scanner contract.

        Returns:
            tuple[SourceStringCandidate, ...]:
                Static candidates.
        """
        return self.candidates


def test_source_audit_service_reports_missing_and_hardcoded_entries(
    tmp_path: Path,
) -> None:
    """Verify source audit service compares scanner candidates against PO msgids.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    source_path = tmp_path / "shop" / "models.py"
    source_path.parent.mkdir()
    source_path.write_text(
        "\n".join(
            [
                "from django.utils.translation import gettext, gettext_lazy",
                "title = gettext('Existing title')",
                "subtitle = gettext_lazy('Missing title')",
                "help_text = 'Hardcoded title'",
            ]
        ),
        encoding="utf-8",
    )
    repository = StaticPORepository(
        (
            POFileData(
                source_path=str(tmp_path / "locale/es/LC_MESSAGES/django.po"),
                relative_path="locale/es/LC_MESSAGES/django.po",
                locale="es",
                family_key="locale/LC_MESSAGES/django",
                nplurals=2,
                entries=(
                    POEntryData(
                        entry_id=POEntryId(
                            context=None,
                            msgid="Existing title",
                            msgid_plural=None,
                        ),
                        msgstr="Titulo existente",
                        msgstr_plural={},
                    ),
                ),
            ),
        )
    )
    service = SourceAuditService(
        scanner_registry=SourceAuditScannerRegistry(
            framework_scanners=(DjangoSourceAuditScanner(),),
            shared_scanners=(),
        ),
        po_repository=repository,
    )
    site = RegisteredSite(
        project=SiteProject(
            id="site-1",
            name="Site",
            framework_type="django",
            local_path=str(tmp_path),
            default_locale="es",
            is_active=True,
        ),
        remote_connection=None,
    )

    progress_events: list[SourceAuditProgress] = []

    result = service.audit_site(site, progress_callback=progress_events.append)

    assert progress_events[0].message == (
        "Discovering PO catalogs before source scanning."
    )
    assert progress_events[1].current_file == "shop/models.py"
    assert result.summary.total_candidates == 3
    assert result.summary.total_findings == 2
    assert result.summary.count_for_kind(FindingKind.MISSING_PO_ENTRY) == 1
    assert result.summary.count_for_kind(FindingKind.HARDCODED_TEXT) == 1
    assert [entry.msgid for entry in result.missing_entries] == ["Missing title"]
    assert result.dry_run is True


def test_source_audit_service_wraps_po_discovery_failures(tmp_path: Path) -> None:
    """Verify source audit service wraps PO discovery failures.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    service = SourceAuditService(
        scanner_registry=SourceAuditScannerRegistry(
            framework_scanners=(DjangoSourceAuditScanner(),),
            shared_scanners=(),
        ),
        po_repository=FailingPORepository(),
    )
    site = RegisteredSite(
        project=SiteProject(
            id="site-1",
            name="Broken Site",
            framework_type="django",
            local_path=str(tmp_path),
            default_locale="es",
            is_active=True,
        ),
        remote_connection=None,
    )

    with pytest.raises(SourceAuditError, match=r"could not read PO catalogs"):
        service.audit_site(site)


def test_source_audit_service_deduplicates_scanner_candidates(tmp_path: Path) -> None:
    """Verify source audit service removes duplicate scanner candidates.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    candidate = SourceStringCandidate(
        value="Repeated title",
        location=SourceLocation(relative_path="shop/models.py", line=1, column=0),
        framework="django",
        scanner="static-source-scanner",
        is_gettext_wrapped=True,
        context="gettext",
    )
    scanner = StaticScanner((candidate, candidate))
    service = SourceAuditService(
        scanner_registry=SourceAuditScannerRegistry(
            framework_scanners=(scanner,),
            shared_scanners=(),
        ),
        po_repository=StaticPORepository(()),
    )
    site = RegisteredSite(
        project=SiteProject(
            id="site-1",
            name="Site",
            framework_type="django",
            local_path=str(tmp_path),
            default_locale="es",
            is_active=True,
        ),
        remote_connection=None,
    )

    result = service.audit_site(site)

    assert result.summary.total_candidates == 1
    assert result.summary.total_findings == 1


def test_source_audit_service_reports_locale_specific_catalog_gap(
    tmp_path: Path,
) -> None:
    """Verify one locale cannot hide a missing entry in another catalog.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate locale-specific missing-entry reporting.
    """
    candidate = SourceStringCandidate(
        value="Localized title",
        location=SourceLocation(relative_path="shop/models.py", line=1, column=0),
        framework="django",
        scanner="static-source-scanner",
        is_gettext_wrapped=True,
        context="gettext",
    )
    translated_entry = POEntryData(
        entry_id=POEntryId(
            context=None,
            msgid="Localized title",
            msgid_plural=None,
        ),
        msgstr="Titulo localizado",
        msgstr_plural={},
    )
    service = SourceAuditService(
        scanner_registry=SourceAuditScannerRegistry(
            framework_scanners=(StaticScanner((candidate,)),),
            shared_scanners=(),
        ),
        po_repository=StaticPORepository(
            (
                _po_file_data(tmp_path, locale="es", entries=(translated_entry,)),
                _po_file_data(tmp_path, locale="pt", entries=()),
            )
        ),
    )

    result = service.audit_site(_site(tmp_path))

    assert len(result.missing_entries) == 1
    assert result.missing_entries[0].missing_locales == ("pt",)


def _po_file_data(
    tmp_path: Path,
    *,
    locale: str,
    entries: tuple[POEntryData, ...],
) -> POFileData:
    """Build one locale-specific PO file domain fixture.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.
        locale:
            Catalog locale key.
        entries:
            Catalog entries included in the fixture.

    Returns:
        POFileData:
            In-memory PO catalog fixture.
    """
    relative_path = f"locale/{locale}/LC_MESSAGES/django.po"
    return POFileData(
        source_path=str(tmp_path / relative_path),
        relative_path=relative_path,
        locale=locale,
        family_key="locale/LC_MESSAGES/django",
        nplurals=2,
        entries=entries,
    )


def _site(tmp_path: Path) -> RegisteredSite:
    """Build one Django source-audit site fixture.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        RegisteredSite:
            Django site pointing at the temporary workspace.
    """
    return RegisteredSite(
        project=SiteProject(
            id="site-1",
            name="Site",
            framework_type="django",
            local_path=str(tmp_path),
            default_locale="es,pt",
            is_active=True,
        ),
        remote_connection=None,
    )
