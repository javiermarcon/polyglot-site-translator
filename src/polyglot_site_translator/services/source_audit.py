"""Application service for dry-run source audits."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from polyglot_site_translator.domain.po_processing.errors import (
    POProcessingInfrastructureError,
)
from polyglot_site_translator.domain.po_processing.models import POFileData
from polyglot_site_translator.domain.site_registry.models import RegisteredSite
from polyglot_site_translator.domain.source_audit.contracts import (
    SourceAuditPORepository,
    SourceAuditScannerRegistry,
)
from polyglot_site_translator.domain.source_audit.errors import SourceAuditError
from polyglot_site_translator.domain.source_audit.models import (
    FindingKind,
    FindingSeverity,
    MissingTranslationEntry,
    SourceAuditProgress,
    SourceAuditResult,
    SourceAuditSummary,
    SourceFinding,
    SourceStringCandidate,
)


class SourceAuditService:
    """Orchestrate source scanning and PO catalog comparison in dry-run mode.

    Attributes:
        None:
            Runtime dependencies are stored privately and injected through the
            constructor.
    """

    def __init__(
        self,
        *,
        scanner_registry: SourceAuditScannerRegistry,
        po_repository: SourceAuditPORepository,
    ) -> None:
        """Store scanner and PO repository dependencies.

        Args:
            self:
                Service instance.
            scanner_registry:
                Registry resolving framework-specific source scanners.
            po_repository:
                Shared PO repository used only for read-only discovery.

        Returns:
            None:
                Dependencies are stored for later workflow execution.
        """
        self._scanner_registry = scanner_registry
        self._po_repository = po_repository

    def audit_site(
        self,
        site: RegisteredSite,
        progress_callback: Callable[[SourceAuditProgress], None] | None = None,
    ) -> SourceAuditResult:
        """Scan source strings and compare gettext candidates against PO files.

        Args:
            self:
                Source-audit service instance.
            site:
                Registered site whose workspace should be inspected.
            progress_callback:
                Optional observer receiving source-discovery and file progress.

        Returns:
            SourceAuditResult:
                Dry-run result with candidates, findings, missing entries, and
                aggregate summary counts.

        Raises:
            SourceAuditError:
                Raised when PO discovery or scanner execution cannot complete.
        """
        project_path = Path(site.local_path)
        _emit_source_audit_progress(
            progress_callback,
            SourceAuditProgress(
                scanned_files=0,
                total_files=0,
                current_file=None,
                message="Discovering PO catalogs before source scanning.",
            ),
        )
        try:
            po_files = self._po_repository.discover_po_files(project_path)
        except POProcessingInfrastructureError as error:
            msg = f"Source audit could not read PO catalogs for '{site.name}'."
            raise SourceAuditError(msg) from error
        candidates = self._scan_candidates(
            site=site,
            project_path=project_path,
            progress_callback=progress_callback,
        )
        findings, missing_entries = _build_findings(
            candidates=candidates,
            po_files=po_files,
        )
        return SourceAuditResult(
            candidates=candidates,
            findings=findings,
            missing_entries=missing_entries,
            summary=SourceAuditSummary.from_findings(
                candidates=candidates,
                findings=findings,
                dry_run=True,
            ),
            dry_run=True,
        )

    def _scan_candidates(
        self,
        *,
        site: RegisteredSite,
        project_path: Path,
        progress_callback: Callable[[SourceAuditProgress], None] | None,
    ) -> tuple[SourceStringCandidate, ...]:
        """Run all scanners selected for the site's framework.

        Args:
            self:
                Source-audit service instance.
            site:
                Registered site whose framework controls scanner selection.
            project_path:
                Local project workspace.
            progress_callback:
                Optional observer receiving scanner progress snapshots.

        Returns:
            tuple[SourceStringCandidate, ...]:
                Deduplicated scanner candidates in deterministic order.
        """
        candidates: list[SourceStringCandidate] = []
        for scanner in self._scanner_registry.resolve(site.framework_type):
            candidates.extend(
                scanner.scan(project_path, progress_callback=progress_callback)
            )
        return _deduplicate_candidates(tuple(candidates))


def _emit_source_audit_progress(
    progress_callback: Callable[[SourceAuditProgress], None] | None,
    progress: SourceAuditProgress,
) -> None:
    """Emit one source-audit progress snapshot when an observer exists.

    Args:
        progress_callback:
            Optional observer receiving immutable progress snapshots.
        progress:
            Source-audit progress snapshot to publish.

    Returns:
        None:
            The callback is invoked only when configured.
    """
    if progress_callback is not None:
        progress_callback(progress)


def _build_findings(
    *,
    candidates: tuple[SourceStringCandidate, ...],
    po_files: tuple[POFileData, ...],
) -> tuple[tuple[SourceFinding, ...], tuple[MissingTranslationEntry, ...]]:
    """Build hardcoded and missing-PO findings from scanner candidates.

    Args:
        candidates:
            Source-string candidates emitted by scanners.
        po_files:
            Read-only PO catalogs discovered for the project.

    Returns:
        tuple[tuple[SourceFinding, ...], tuple[MissingTranslationEntry, ...]]:
            Normalized findings and structured missing gettext entries.
    """
    checked_locales = tuple(sorted({file_data.locale for file_data in po_files}))
    known_msgids_by_locale = {
        locale: {
            entry.entry_id.msgid
            for file_data in po_files
            if file_data.locale == locale
            for entry in file_data.entries
        }
        for locale in checked_locales
    }
    findings: list[SourceFinding] = []
    missing_entries: list[MissingTranslationEntry] = []
    for candidate in candidates:
        if candidate.is_gettext_wrapped:
            missing_locales = tuple(
                locale
                for locale in checked_locales
                if candidate.value not in known_msgids_by_locale[locale]
            )
            if checked_locales and not missing_locales:
                continue
            missing_entry = MissingTranslationEntry(
                msgid=candidate.value,
                candidate=candidate,
                checked_locales=checked_locales,
                missing_locales=missing_locales,
            )
            missing_entries.append(missing_entry)
            findings.append(
                SourceFinding(
                    kind=FindingKind.MISSING_PO_ENTRY,
                    severity=FindingSeverity.ERROR,
                    message=f"Missing PO entry: {candidate.value}",
                    candidate=candidate,
                    missing_entry=missing_entry,
                )
            )
            continue
        findings.append(
            SourceFinding(
                kind=FindingKind.HARDCODED_TEXT,
                severity=FindingSeverity.WARNING,
                message=f"Hardcoded visible text: {candidate.value}",
                candidate=candidate,
            )
        )
    return tuple(findings), tuple(missing_entries)


def _deduplicate_candidates(
    candidates: tuple[SourceStringCandidate, ...],
) -> tuple[SourceStringCandidate, ...]:
    """Remove repeated scanner candidates while preserving first occurrence.

    Args:
        candidates:
            Candidates emitted by selected scanners.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Deduplicated candidates.
    """
    seen: set[tuple[str, str, int, str, bool, str]] = set()
    unique: list[SourceStringCandidate] = []
    for candidate in candidates:
        key = (
            candidate.location.relative_path,
            candidate.value,
            candidate.location.line,
            candidate.context,
            candidate.is_gettext_wrapped,
            candidate.scanner,
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(candidate)
    return tuple(unique)
