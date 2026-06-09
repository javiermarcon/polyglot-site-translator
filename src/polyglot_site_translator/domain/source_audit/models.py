"""Typed models for source-audit findings and summaries."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from enum import StrEnum

from polyglot_site_translator.domain.po_processing.models import (
    POCompilationFailure,
    POProcessingFailure,
)
from polyglot_site_translator.domain.source_audit.catalog_destinations import (
    POCatalogDestination,
)


class FindingKind(StrEnum):
    """Kinds of findings emitted by source-audit workflows.

    Attributes:
        None:
            Enum values are the stable serialized representation.
    """

    HARDCODED_TEXT = "hardcoded_text"
    MISSING_PO_ENTRY = "missing_po_entry"


class FindingSeverity(StrEnum):
    """Severity levels used by source-audit findings.

    Attributes:
        None:
            Enum values are the stable serialized representation.
    """

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True)
class SourceLocation:
    """Location of a source-string candidate.

    Attributes:
        relative_path:
            Workspace-relative file path.
        line:
            One-based line number when available.
        column:
            Zero-based source column when available.
    """

    relative_path: str
    line: int
    column: int | None = None


@dataclass(frozen=True)
class SourceAuditProgress:
    """Observable progress snapshot emitted while source files are scanned.

    Attributes:
        scanned_files:
            Number of source files completed in the current scanner phase.
        total_files:
            Number of source files scheduled in the current scanner phase.
        current_file:
            Workspace-relative source file currently completed.
        message:
            Operator-facing progress description.
    """

    scanned_files: int
    total_files: int
    current_file: str | None
    message: str


@dataclass(frozen=True)
class SourceStringCandidate:
    """One visible or gettext-wrapped string detected in source code.

    Attributes:
        value:
            Literal source text.
        location:
            File location where the string was found.
        framework:
            Framework or language scanner family.
        scanner:
            Concrete scanner identifier.
        is_gettext_wrapped:
            Whether the source string already uses a gettext/i18n call.
        context:
            Scanner-specific extraction context such as ``gettext`` or
            ``verbose_name``.
    """

    value: str
    location: SourceLocation
    framework: str
    scanner: str
    is_gettext_wrapped: bool
    context: str


@dataclass(frozen=True)
class MissingTranslationEntry:
    """Gettext-wrapped source string absent from discovered PO catalogs.

    Attributes:
        msgid:
            Missing gettext message identifier.
        candidate:
            Source candidate that introduced the missing entry.
        checked_locales:
            Locales from the catalogs compared during dry-run.
        context:
            Optional gettext message context.
        msgid_plural:
            Optional gettext plural message identifier.
        missing_locales:
            Catalog locales where the entry still needs to be generated.
    """

    msgid: str
    candidate: SourceStringCandidate
    checked_locales: tuple[str, ...]
    context: str | None = None
    msgid_plural: str | None = None
    missing_locales: tuple[str, ...] = ()


@dataclass(frozen=True)
class SourceCatalogEntryDraft:
    """One gettext entry requested for shared PO catalog generation.

    Attributes:
        msgid:
            Singular gettext message identifier.
        context:
            Optional gettext message context.
        msgid_plural:
            Optional gettext plural message identifier.
    """

    msgid: str
    context: str | None = None
    msgid_plural: str | None = None


@dataclass(frozen=True)
class SourceCatalogGenerationFailure:
    """One controlled source-catalog generation failure.

    Attributes:
        stage:
            Workflow stage that could not complete.
        target:
            Locale, catalog path, or project identifier affected.
        error_message:
            Operator-facing failure detail.
    """

    stage: str
    target: str
    error_message: str


@dataclass(frozen=True)
class SourceCatalogWriteResult:
    """Typed result for shared PO repository entry insertion.

    Attributes:
        generated_entries:
            Number of new entries appended to catalogs.
        skipped_entries:
            Number of duplicate entries left unchanged.
        files_written:
            Catalogs persisted after insertion.
        written_relative_paths:
            Relative paths of catalogs changed by the operation.
    """

    generated_entries: int
    skipped_entries: int
    files_written: int
    written_relative_paths: tuple[str, ...]


@dataclass(frozen=True)
class SourceCatalogCommandResult:
    """Observable result for one framework catalog-generation command.

    Attributes:
        locale:
            Locale passed to the framework command.
        domain:
            Catalog domain passed to the framework command.
        command:
            Argument-vector command attempted by the strategy.
        succeeded:
            Whether the command completed successfully.
        detail:
            Controlled stdout, stderr, or failure summary.
    """

    locale: str
    domain: str
    command: tuple[str, ...]
    succeeded: bool
    detail: str


@dataclass(frozen=True)
class SourceCatalogGenerationResult:
    """Typed result for applying source-audit findings to PO catalogs.

    Attributes:
        audit:
            Dry-run source audit used as generation input.
        planned_entries:
            Number of catalog-entry writes considered by the workflow.
        generated_entries:
            Number of new PO entries persisted.
        skipped_entries:
            Number of existing entries left unchanged.
        failed_entries:
            Number of catalog-entry writes that could not be completed.
        files_written:
            Number of PO catalogs persisted.
        mo_files_compiled:
            Number of MO artifacts compiled through the existing strategy.
        failures:
            Controlled generation failures collected during the workflow.
        command_results:
            Framework catalog-generation subprocess results.
        compilation_failures:
            Existing MO compilation failures returned by the reused strategy.
        dry_run:
            Whether the workflow returned a preview without side effects.
        stats_only:
            Whether the workflow returned statistics without side effects.
        translated_entries:
            Number of entries translated through shared PO processing.
        entries_translated_from_cache:
            Number of translations resolved from persistent cache.
        entries_translated_from_provider:
            Number of translations resolved by the external provider.
        translation_failures:
            Item-level failures reported by shared PO processing.
        catalog_destinations:
            Explicit existing or configured catalogs selected by resolution.
    """

    audit: SourceAuditResult
    planned_entries: int
    generated_entries: int
    skipped_entries: int
    failed_entries: int
    files_written: int
    mo_files_compiled: int
    failures: tuple[SourceCatalogGenerationFailure, ...]
    command_results: tuple[SourceCatalogCommandResult, ...]
    compilation_failures: tuple[POCompilationFailure, ...]
    dry_run: bool
    stats_only: bool = False
    translated_entries: int = 0
    entries_translated_from_cache: int = 0
    entries_translated_from_provider: int = 0
    translation_failures: tuple[POProcessingFailure, ...] = ()
    catalog_destinations: tuple[POCatalogDestination, ...] = ()


@dataclass(frozen=True)
class SourceFinding:
    """Normalized source-audit finding.

    Attributes:
        kind:
            Finding classification.
        severity:
            Operator-facing severity.
        message:
            Human-readable summary.
        candidate:
            Source candidate that produced the finding.
        missing_entry:
            Structured missing-entry detail when ``kind`` is
            ``MISSING_PO_ENTRY``.
    """

    kind: FindingKind
    severity: FindingSeverity
    message: str
    candidate: SourceStringCandidate
    missing_entry: MissingTranslationEntry | None = None


@dataclass(frozen=True)
class SourceAuditCount:
    """Named count used by source-audit summaries.

    Attributes:
        key:
            Group key, such as a framework or finding kind.
        count:
            Number of findings or candidates in that group.
    """

    key: str
    count: int


@dataclass(frozen=True)
class SourceAuditSummary:
    """Aggregate counts for one dry-run source audit.

    Attributes:
        total_candidates:
            Number of source strings detected before PO comparison.
        total_findings:
            Number of operator-visible findings.
        gettext_candidates:
            Number of candidates already wrapped in gettext/i18n calls.
        hardcoded_strings:
            Number of hardcoded visible strings reported.
        missing_po_entries:
            Number of gettext-wrapped strings absent from PO catalogs.
        by_framework:
            Candidate counts grouped by scanner framework/language key.
        by_kind:
            Finding counts grouped by finding kind.
        dry_run:
            Always true for this first stage; no PO files are modified.
    """

    total_candidates: int
    total_findings: int
    gettext_candidates: int
    hardcoded_strings: int
    missing_po_entries: int
    by_framework: tuple[SourceAuditCount, ...]
    by_kind: tuple[SourceAuditCount, ...]
    dry_run: bool

    @classmethod
    def from_findings(
        cls,
        *,
        candidates: tuple[SourceStringCandidate, ...],
        findings: tuple[SourceFinding, ...],
        dry_run: bool,
    ) -> SourceAuditSummary:
        """Build deterministic summary counts from candidates and findings.

        Args:
            cls:
                Class receiving the constructed summary.
            candidates:
                All scanner candidates emitted before comparison.
            findings:
                Operator-visible findings emitted by the audit service.
            dry_run:
                Whether the workflow avoided all writes.

        Returns:
            SourceAuditSummary:
                Summary grouped by framework and finding kind.
        """
        framework_counts = Counter(candidate.framework for candidate in candidates)
        kind_counts = Counter(finding.kind.value for finding in findings)
        return cls(
            total_candidates=len(candidates),
            total_findings=len(findings),
            gettext_candidates=sum(
                1 for candidate in candidates if candidate.is_gettext_wrapped
            ),
            hardcoded_strings=kind_counts[FindingKind.HARDCODED_TEXT.value],
            missing_po_entries=kind_counts[FindingKind.MISSING_PO_ENTRY.value],
            by_framework=tuple(
                SourceAuditCount(key=key, count=framework_counts[key])
                for key in sorted(framework_counts)
            ),
            by_kind=tuple(
                SourceAuditCount(key=key, count=kind_counts[key])
                for key in sorted(kind_counts)
            ),
            dry_run=dry_run,
        )

    def count_for_kind(self, kind: FindingKind) -> int:
        """Return the finding count for ``kind``.

        Args:
            self:
                Summary being queried.
            kind:
                Finding kind to look up.

        Returns:
            int:
                Count for the requested kind, or zero when absent.
        """
        return _count_for_key(self.by_kind, kind.value)

    def count_for_framework(self, framework: str) -> int:
        """Return the candidate count for ``framework``.

        Args:
            self:
                Summary being queried.
            framework:
                Framework or language key to look up.

        Returns:
            int:
                Count for the requested framework, or zero when absent.
        """
        return _count_for_key(self.by_framework, framework)


@dataclass(frozen=True)
class SourceAuditResult:
    """Complete dry-run result for one source audit.

    Attributes:
        candidates:
            All source strings accepted by scanner false-positive policies.
        findings:
            Operator-visible hardcoded and missing-PO findings.
        missing_entries:
            Structured missing gettext entries.
        summary:
            Aggregate dry-run counts.
        dry_run:
            Always true for this first source-audit stage.
    """

    candidates: tuple[SourceStringCandidate, ...]
    findings: tuple[SourceFinding, ...]
    missing_entries: tuple[MissingTranslationEntry, ...]
    summary: SourceAuditSummary
    dry_run: bool


def _count_for_key(counts: tuple[SourceAuditCount, ...], key: str) -> int:
    """Return a named count from a deterministic count tuple.

    Args:
        counts:
            Summary count tuple.
        key:
            Key to find.

    Returns:
        int:
            Matching count, or zero when absent.
    """
    for item in counts:
        if item.key == key:
            return item.count
    return 0
