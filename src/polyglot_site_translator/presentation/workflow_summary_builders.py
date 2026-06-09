"""Presentation summary builders for workflow result view models.

This module keeps textual workflow-result mapping separate from service
orchestration. The helpers are pure mappers that receive typed domain results
and return typed presentation view models or summary fragments.
"""

from __future__ import annotations

from polyglot_site_translator.domain.po_processing.models import (
    POProcessingCacheSettings,
    POProcessingResult,
)
from polyglot_site_translator.domain.site_registry.models import RegisteredSite
from polyglot_site_translator.domain.source_audit.models import (
    SourceCatalogGenerationResult,
)
from polyglot_site_translator.presentation.view_models import (
    AuditSummaryViewModel,
    POProcessingSummaryViewModel,
)


def enabled_label(value: bool) -> str:
    """Return the standard enabled/disabled label for boolean settings.

    Args:
        value:
            Boolean setting value to render.

    Returns:
        str:
            ``enabled`` when true, otherwise ``disabled``.
    """
    if value:
        return "enabled"
    return "disabled"


def build_unconfigured_po_processing_summary() -> POProcessingSummaryViewModel:
    """Return the summary used when PO processing is not wired.

    Returns:
        POProcessingSummaryViewModel:
            Completed no-op summary that keeps the UI deterministic in runtimes
            where translation infrastructure is intentionally absent.
    """
    return POProcessingSummaryViewModel(
        status="completed",
        processed_families=0,
        progress_current=0,
        progress_total=0,
        progress_is_indeterminate=False,
        summary=(
            "PO processing service is not configured in this runtime. "
            "Families processed: 0 | Synchronized entries: 0 | "
            "Translated entries: 0 | Failed entries: 0 | Compiled MO files: 0"
        ),
        current_file=None,
        current_entry=None,
    )


def build_po_processing_summary_view_model(
    *,
    result: POProcessingResult,
    processing_site: RegisteredSite,
    cache_settings: POProcessingCacheSettings,
    source_preflight_summary: list[str],
) -> POProcessingSummaryViewModel:
    """Map a PO processing result into the translation screen view model.

    Args:
        result:
            Domain result returned by the shared PO workflow.
        processing_site:
            Effective site settings used for this run.
        cache_settings:
            Cache settings used by the workflow.
        source_preflight_summary:
            Optional source-scan or source-generation summary lines.

    Returns:
        POProcessingSummaryViewModel:
            Presentation summary with progress totals and operator-facing text.
    """
    summary_lines = _build_po_processing_summary_lines(
        result=result,
        processing_site=processing_site,
        cache_settings=cache_settings,
        source_preflight_summary=source_preflight_summary,
    )
    return POProcessingSummaryViewModel(
        status=_po_processing_status(result),
        processed_families=result.families_processed,
        progress_current=result.entries_synchronized + result.entries_translated,
        progress_total=result.entries_pending,
        progress_is_indeterminate=False,
        summary="\n".join(summary_lines),
        current_file=None,
        current_entry=None,
    )


def build_source_catalog_generation_summary_view_model(
    result: SourceCatalogGenerationResult,
) -> AuditSummaryViewModel:
    """Map catalog generation results into the existing audit panel model.

    Args:
        result:
            Typed shared and framework-specific generation outcome.

    Returns:
        AuditSummaryViewModel:
            UI-facing generation summary without parsing or persistence logic.
    """
    summary_lines = [
        f"Source catalog dry-run: {enabled_label(result.dry_run)}",
        f"Source catalog stats only: {enabled_label(result.stats_only)}",
        f"Planned entries: {result.planned_entries}",
        f"Generated entries: {result.generated_entries}",
        f"Skipped entries: {result.skipped_entries}",
        f"Failed entries: {result.failed_entries}",
        f"Translated entries: {result.translated_entries}",
        f"Translated from cache: {result.entries_translated_from_cache}",
        f"Translated via provider: {result.entries_translated_from_provider}",
        f"Written PO files: {result.files_written}",
        f"Compiled MO files: {result.mo_files_compiled}",
    ]
    summary_lines.extend(_format_source_generation_command_lines(result))
    summary_lines.extend(_format_source_generation_destination_lines(result))
    summary_lines.extend(_format_source_generation_failure_lines(result))
    failed_items = _source_generation_failed_items(result)
    return AuditSummaryViewModel(
        status="completed_with_errors" if failed_items else "completed",
        findings_count=failed_items,
        findings_summary="\n".join(summary_lines),
    )


def _build_po_processing_summary_lines(
    *,
    result: POProcessingResult,
    processing_site: RegisteredSite,
    cache_settings: POProcessingCacheSettings,
    source_preflight_summary: list[str],
) -> list[str]:
    """Build all textual summary lines for PO processing.

    Args:
        result:
            Domain result returned by the shared PO workflow.
        processing_site:
            Effective site settings used for this run.
        cache_settings:
            Cache settings used by the workflow.
        source_preflight_summary:
            Optional source-scan or source-generation summary lines.

    Returns:
        list[str]:
            Ordered text lines rendered by the translation summary screen.
    """
    summary_lines = _build_po_processing_base_lines(
        result=result,
        processing_site=processing_site,
        cache_settings=cache_settings,
    )
    summary_lines.extend(source_preflight_summary)
    summary_lines.extend(
        _build_po_processing_inconsistency_lines(
            result=result,
            report_inconsistencies=processing_site.report_inconsistencies,
        )
    )
    summary_lines.extend(_build_po_processing_failure_lines(result))
    summary_lines.extend(_build_mo_compilation_failure_lines(result))
    return summary_lines


def _build_po_processing_base_lines(
    *,
    result: POProcessingResult,
    processing_site: RegisteredSite,
    cache_settings: POProcessingCacheSettings,
) -> list[str]:
    """Build baseline PO workflow metrics and effective option lines.

    Args:
        result:
            Domain result returned by the shared PO workflow.
        processing_site:
            Effective site settings used for this run.
        cache_settings:
            Cache settings used by the workflow.

    Returns:
        list[str]:
            Stable summary lines that are always present.
    """
    return [
        f"Files found: {result.files_found}",
        f"Families found: {result.families_found}",
        f"Families processed: {result.families_processed}",
        f"PO files discovered: {result.files_discovered}",
        f"Total entries: {result.entries_total}",
        f"Missing entries: {result.entries_missing}",
        f"Fuzzy entries: {result.entries_fuzzy}",
        f"Completed from initial sync: {result.entries_completed_from_sync}",
        f"Reused from other variant: {result.entries_reused_from_other_variant}",
        f"Synchronized entries: {result.entries_synchronized}",
        f"Translated entries: {result.entries_translated}",
        f"Translated from cache: {result.entries_translated_from_cache}",
        f"Translated via provider: {result.entries_translated_from_provider}",
        f"Skipped by sync-only: {result.entries_skipped_sync_only}",
        f"Failed entries: {result.entries_failed}",
        f"Written PO files: {result.files_written}",
        f"Compiled MO files: {result.mo_files_compiled}",
        f"Translation cache: {enabled_label(result.cache_enabled)}",
        f"Translation cache path: {cache_settings.cache_path}",
        f"Only fuzzy: {enabled_label(processing_site.only_fuzzy)}",
        f"Dry-run: {enabled_label(processing_site.dry_run)}",
        f"Stats only: {enabled_label(processing_site.stats_only)}",
        "Report inconsistencies: "
        f"{enabled_label(processing_site.report_inconsistencies)}",
        f"Scan source strings: {enabled_label(processing_site.scan_source_strings)}",
        "Generate source entries: "
        f"{enabled_label(processing_site.generate_source_entries)}",
    ]


def _build_po_processing_inconsistency_lines(
    *,
    result: POProcessingResult,
    report_inconsistencies: bool,
) -> list[str]:
    """Build optional inconsistency-reporting summary lines.

    Args:
        result:
            Domain result returned by the shared PO workflow.
        report_inconsistencies:
            Whether the current workflow requested inconsistency reporting.

    Returns:
        list[str]:
            Empty when the section is not visible, otherwise summary/detail
            lines for detected variant differences.
    """
    summary_lines: list[str] = []
    if report_inconsistencies:
        summary_lines.extend(
            [
                f"Translation inconsistencies: {result.variant_inconsistencies_found}",
                f"Variant differences found: {result.variant_differences_found}",
            ]
        )
    if result.variant_differences_found > 0:
        summary_lines.append("Variant difference details:")
        summary_lines.extend(result.variant_inconsistency_details)
    return summary_lines


def _build_po_processing_failure_lines(result: POProcessingResult) -> list[str]:
    """Build optional per-entry PO processing failure lines.

    Args:
        result:
            Domain result returned by the shared PO workflow.

    Returns:
        list[str]:
            Empty when no entry failed, otherwise a titled failure section.
    """
    if not result.failures:
        return []
    return [
        "Failed items:",
        *[
            (
                f"- {failure.relative_path} | locale {failure.locale} | "
                f"msgid '{failure.msgid}' | {failure.error_message}"
            )
            for failure in result.failures
        ],
    ]


def _build_mo_compilation_failure_lines(result: POProcessingResult) -> list[str]:
    """Build optional MO compilation failure lines.

    Args:
        result:
            Domain result returned by the shared PO workflow.

    Returns:
        list[str]:
            Empty when no MO compilation failed, otherwise a titled section.
    """
    if not result.compilation_failures:
        return []
    return [
        "Failed MO files:",
        *[
            (
                f"- {failure.relative_path} | locale {failure.locale} | "
                f"mo '{failure.mo_path}' | {failure.error_message}"
            )
            for failure in result.compilation_failures
        ],
    ]


def _po_processing_status(result: POProcessingResult) -> str:
    """Return the UI status for one PO processing result.

    Args:
        result:
            Domain result returned by the shared PO workflow.

    Returns:
        str:
            ``completed_with_errors`` when entry or MO failures occurred,
            otherwise ``completed``.
    """
    if result.entries_failed > 0 or result.compilation_failures:
        return "completed_with_errors"
    return "completed"


def _format_source_generation_command_lines(
    result: SourceCatalogGenerationResult,
) -> list[str]:
    """Format optional Django makemessages command results.

    Args:
        result:
            Typed shared and framework-specific generation outcome.

    Returns:
        list[str]:
            Empty when no framework commands ran, otherwise one titled section.
    """
    if not result.command_results:
        return []
    return [
        f"makemessages commands: {len(result.command_results)}",
        *[
            (
                f"- {command.locale} | {command.domain} | "
                f"{'completed' if command.succeeded else 'failed'} | "
                f"{command.detail}"
            )
            for command in result.command_results
        ],
    ]


def _format_source_generation_destination_lines(
    result: SourceCatalogGenerationResult,
) -> list[str]:
    """Format optional generated-entry catalog destinations.

    Args:
        result:
            Typed shared and framework-specific generation outcome.

    Returns:
        list[str]:
            Empty when no catalog destination was resolved, otherwise one
            titled destination section.
    """
    if not result.catalog_destinations:
        return []
    return [
        "Catalog destinations:",
        *[
            (
                f"- Catalog destination: {destination.relative_path} | "
                f"{destination.source.value} | "
                f"{'create' if destination.create_required else 'existing'}"
            )
            for destination in result.catalog_destinations
        ],
    ]


def _format_source_generation_failure_lines(
    result: SourceCatalogGenerationResult,
) -> list[str]:
    """Format all optional source-generation failure sections.

    Args:
        result:
            Typed shared and framework-specific generation outcome.

    Returns:
        list[str]:
            Ordered failure sections for generation, MO compilation, and
            optional automatic translation failures.
    """
    summary_lines: list[str] = []
    summary_lines.extend(_format_generation_failure_lines(result))
    summary_lines.extend(_format_generation_mo_failure_lines(result))
    summary_lines.extend(_format_generation_translation_failure_lines(result))
    return summary_lines


def _format_generation_failure_lines(
    result: SourceCatalogGenerationResult,
) -> list[str]:
    """Format source-catalog generation failures.

    Args:
        result:
            Typed shared and framework-specific generation outcome.

    Returns:
        list[str]:
            Empty when no generation stage failed, otherwise a titled section.
    """
    if not result.failures:
        return []
    return [
        "Generation failures:",
        *[
            f"- {failure.stage} | {failure.target} | {failure.error_message}"
            for failure in result.failures
        ],
    ]


def _format_generation_mo_failure_lines(
    result: SourceCatalogGenerationResult,
) -> list[str]:
    """Format source-generation MO compilation failures.

    Args:
        result:
            Typed shared and framework-specific generation outcome.

    Returns:
        list[str]:
            Empty when no MO compilation failed, otherwise a titled section.
    """
    if not result.compilation_failures:
        return []
    return [
        "MO compilation failures:",
        *[
            f"- {failure.relative_path} | {failure.locale} | {failure.error_message}"
            for failure in result.compilation_failures
        ],
    ]


def _format_generation_translation_failure_lines(
    result: SourceCatalogGenerationResult,
) -> list[str]:
    """Format optional automatic translation failures.

    Args:
        result:
            Typed shared and framework-specific generation outcome.

    Returns:
        list[str]:
            Empty when no automatic translation failed, otherwise one titled
            section with file, locale, msgid, and failure message.
    """
    if not result.translation_failures:
        return []
    return [
        "Translation failures:",
        *[
            (
                f"- {failure.relative_path} | locale {failure.locale} | "
                f"msgid '{failure.msgid}' | {failure.error_message}"
            )
            for failure in result.translation_failures
        ],
    ]


def _source_generation_failed_items(result: SourceCatalogGenerationResult) -> int:
    """Return the failure count used by the audit summary view model.

    Args:
        result:
            Typed shared and framework-specific generation outcome.

    Returns:
        int:
            Failed source entries plus failed MO compilations.
    """
    return result.failed_entries + len(result.compilation_failures)
