"""Unit tests for source-audit domain models."""

from __future__ import annotations

from polyglot_site_translator.domain.source_audit.models import (
    FindingKind,
    FindingSeverity,
    SourceAuditSummary,
    SourceFinding,
    SourceLocation,
    SourceStringCandidate,
)


def test_source_audit_summary_counts_by_kind_and_framework() -> None:
    """Verify source audit summary groups findings deterministically.

    Returns:
        value:
            Structured value returned by this callable.
    """
    location = SourceLocation(relative_path="app/models.py", line=12, column=8)
    missing_candidate = SourceStringCandidate(
        value="Missing title",
        location=location,
        framework="django",
        scanner="django-python",
        is_gettext_wrapped=True,
        context="gettext",
    )
    hardcoded_candidate = SourceStringCandidate(
        value="Hardcoded title",
        location=location,
        framework="django",
        scanner="django-python",
        is_gettext_wrapped=False,
        context="verbose_name",
    )
    summary = SourceAuditSummary.from_findings(
        candidates=(missing_candidate, hardcoded_candidate),
        findings=(
            SourceFinding(
                kind=FindingKind.MISSING_PO_ENTRY,
                severity=FindingSeverity.ERROR,
                message="Missing PO entry: Missing title",
                candidate=missing_candidate,
            ),
            SourceFinding(
                kind=FindingKind.HARDCODED_TEXT,
                severity=FindingSeverity.WARNING,
                message="Hardcoded visible text: Hardcoded title",
                candidate=hardcoded_candidate,
            ),
        ),
        dry_run=True,
    )

    assert summary.total_candidates == 2
    assert summary.total_findings == 2
    assert summary.missing_po_entries == 1
    assert summary.hardcoded_strings == 1
    assert summary.gettext_candidates == 1
    assert summary.dry_run is True
    assert summary.count_for_kind(FindingKind.MISSING_PO_ENTRY) == 1
    assert summary.count_for_framework("django") == 2


def test_source_audit_summary_returns_zero_for_unknown_groups() -> None:
    """Verify source audit summary handles absent groups explicitly.

    Returns:
        value:
            Structured value returned by this callable.
    """
    summary = SourceAuditSummary.from_findings(
        candidates=(),
        findings=(),
        dry_run=True,
    )

    assert summary.count_for_kind(FindingKind.HARDCODED_TEXT) == 0
    assert summary.count_for_framework("wordpress") == 0
