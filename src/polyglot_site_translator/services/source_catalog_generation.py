"""Application service for applying source-audit findings to PO catalogs."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Protocol

from polyglot_site_translator.domain.po_processing.contracts import (
    POCompilationStrategyResolver,
)
from polyglot_site_translator.domain.po_processing.errors import (
    POProcessingError,
    POProcessingInfrastructureError,
)
from polyglot_site_translator.domain.po_processing.models import (
    POCompilationFailure,
    POFileData,
    POProcessingCacheSettings,
    POProcessingFailure,
    POProcessingResult,
)
from polyglot_site_translator.domain.site_registry.locales import (
    parse_default_locale_list,
)
from polyglot_site_translator.domain.site_registry.models import RegisteredSite
from polyglot_site_translator.domain.source_audit.catalog_destinations import (
    POCatalogDestination,
    POCatalogDestinationSettings,
)
from polyglot_site_translator.domain.source_audit.contracts import (
    SourceCatalogGenerationStrategyResolver,
    SourceCatalogPORepository,
)
from polyglot_site_translator.domain.source_audit.models import (
    SourceAuditProgress,
    SourceAuditResult,
    SourceCatalogCommandResult,
    SourceCatalogEntryDraft,
    SourceCatalogGenerationFailure,
    SourceCatalogGenerationResult,
)
from polyglot_site_translator.infrastructure.po_compilation import (
    FrameworkMOCompilationStrategyResolver,
)
from polyglot_site_translator.infrastructure.po_generation import (
    FrameworkSourceCatalogGenerationStrategyResolver,
)
from polyglot_site_translator.services.po_catalog_destination import (
    POCatalogDestinationResolver,
    framework_catalog_domain,
)
from polyglot_site_translator.services.source_audit import SourceAuditService


@dataclass(frozen=True)
class _GenerationTranslationState:
    """Accumulate immutable shared PO-translation result state.

    Attributes:
        translated:
            Entries translated by shared PO processing.
        cache_hits:
            Translations resolved by the persistent cache.
        provider_hits:
            Translations resolved by the external provider.
        failures:
            Item-level translation failures from shared PO processing.
    """

    translated: int = 0
    cache_hits: int = 0
    provider_hits: int = 0
    failures: tuple[POProcessingFailure, ...] = ()


@dataclass(frozen=True)
class _GenerationResultState:
    """Accumulate immutable source-catalog generation result state.

    Attributes:
        audit:
            Dry-run source audit used as generation input.
        planned_entries:
            Number of catalog writes considered.
        generated_entries:
            New entries persisted.
        skipped_entries:
            Existing entries left unchanged.
        files_written:
            Catalog files persisted.
        mo_files_compiled:
            MO artifacts compiled by the existing strategy.
        failures:
            Controlled catalog-generation failures.
        command_results:
            Framework command outcomes.
        compilation_failures:
            Existing MO compilation failures.
        dry_run:
            Whether all mutations were skipped.
        stats_only:
            Whether statistics-only mode skipped all mutations.
        translation:
            Shared PO-translation metrics and failures.
        catalog_destinations:
            Existing or explicitly configured catalogs selected for the run.
    """

    audit: SourceAuditResult
    planned_entries: int
    generated_entries: int = 0
    skipped_entries: int = 0
    files_written: int = 0
    mo_files_compiled: int = 0
    failures: tuple[SourceCatalogGenerationFailure, ...] = ()
    command_results: tuple[SourceCatalogCommandResult, ...] = ()
    compilation_failures: tuple[POCompilationFailure, ...] = ()
    dry_run: bool = False
    stats_only: bool = False
    translation: _GenerationTranslationState = field(
        default_factory=_GenerationTranslationState
    )
    catalog_destinations: tuple[POCatalogDestination, ...] = ()

    def build(self) -> SourceCatalogGenerationResult:
        """Build the public immutable generation result.

        Returns:
            SourceCatalogGenerationResult:
                Typed workflow result exposed outside the service.
        """
        return SourceCatalogGenerationResult(
            audit=self.audit,
            planned_entries=self.planned_entries,
            generated_entries=self.generated_entries,
            skipped_entries=self.skipped_entries,
            failed_entries=len(self.failures) + len(self.translation.failures),
            files_written=self.files_written,
            mo_files_compiled=self.mo_files_compiled,
            failures=self.failures,
            command_results=self.command_results,
            compilation_failures=self.compilation_failures,
            dry_run=self.dry_run,
            stats_only=self.stats_only,
            translated_entries=self.translation.translated,
            entries_translated_from_cache=self.translation.cache_hits,
            entries_translated_from_provider=self.translation.provider_hits,
            translation_failures=self.translation.failures,
            catalog_destinations=self.catalog_destinations,
        )


class SourceCatalogPOProcessingService(Protocol):
    """Expose shared PO processing required after source-catalog insertion.

    Attributes:
        None:
            This protocol declares behavior only.
    """

    def process_site(
        self,
        site: RegisteredSite,
        cache_settings: POProcessingCacheSettings | None = None,
    ) -> POProcessingResult:
        """Translate persisted catalogs through the existing shared workflow.

        Args:
            self:
                Shared PO processing implementation.
            site:
                Site whose generated entries should be processed.
            cache_settings:
                Effective persistent-cache configuration for the run.

        Returns:
            POProcessingResult:
                Existing shared translation and compilation metrics.
        """


class SourceCatalogGenerationService:
    """Generate missing PO entries from source-audit findings.

    Attributes:
        None:
            Runtime dependencies are injected and stored privately.
    """

    def __init__(
        self,
        *,
        source_audit_service: SourceAuditService,
        po_repository: SourceCatalogPORepository,
        generation_strategy_resolver: (
            SourceCatalogGenerationStrategyResolver | None
        ) = None,
        mo_compilation_strategy_resolver: POCompilationStrategyResolver | None = None,
        po_processing_service: SourceCatalogPOProcessingService | None = None,
    ) -> None:
        """Store audit, persistence, preparation, and compilation dependencies.

        Args:
            self:
                Service instance.
            source_audit_service:
                Existing dry-run source-audit service.
            po_repository:
                Shared PO persistence repository.
            generation_strategy_resolver:
                Optional framework catalog preparation resolver.
            mo_compilation_strategy_resolver:
                Optional existing MO compilation resolver.
            po_processing_service:
                Optional shared PO workflow reused for automatic translation.

        Returns:
            None:
                Dependencies are stored for later workflow execution.
        """
        self._source_audit_service = source_audit_service
        self._po_repository = po_repository
        self._generation_strategy_resolver = (
            generation_strategy_resolver
            or FrameworkSourceCatalogGenerationStrategyResolver()
        )
        self._mo_compilation_strategy_resolver = (
            mo_compilation_strategy_resolver or FrameworkMOCompilationStrategyResolver()
        )
        self._po_processing_service = po_processing_service
        self._destination_resolver = POCatalogDestinationResolver()

    def generate_missing_entries(
        self,
        site: RegisteredSite,
        cache_settings: POProcessingCacheSettings | None = None,
        destination_settings: POCatalogDestinationSettings | None = None,
        progress_callback: Callable[[SourceAuditProgress], None] | None = None,
    ) -> SourceCatalogGenerationResult:
        """Generate missing PO entries and optionally compile sibling MO files.

        Args:
            self:
                Service instance.
            site:
                Registered site providing framework, locale, and execution
                preferences.
            cache_settings:
                Effective global/project cache configuration for translation.
            destination_settings:
                Effective global and framework-specific PO creation defaults.
            progress_callback:
                Optional observer receiving source-audit preflight progress.

        Returns:
            SourceCatalogGenerationResult:
                Typed generated, skipped, failed, and compiled counts.
        """
        audit = self._source_audit_service.audit_site(
            site,
            progress_callback=progress_callback,
        )
        locales = parse_default_locale_list(site.default_locale)
        planned_entries = len(audit.missing_entries) * len(locales)
        strategy = self._generation_strategy_resolver.resolve(site.framework_type)
        command_results = strategy.prepare_catalogs(
            site=site,
            locales=locales,
            dry_run=site.dry_run or site.stats_only,
        )
        failures = _command_failures(command_results)
        state = _GenerationResultState(
            audit=audit,
            planned_entries=planned_entries,
            failures=failures,
            command_results=command_results,
        )
        workspace_root = Path(site.local_path)
        try:
            discovered_files = self._po_repository.discover_po_files(workspace_root)
            resolution = self._destination_resolver.resolve(
                site=site,
                files=discovered_files,
                locales=locales,
                settings=destination_settings or POCatalogDestinationSettings(),
            )
            state = replace(
                state,
                failures=(*failures, *_destination_failures(resolution.failures)),
                catalog_destinations=resolution.destinations,
            )
            if site.dry_run or site.stats_only:
                return replace(
                    state,
                    dry_run=site.dry_run,
                    stats_only=site.stats_only,
                ).build()
            target_files = _materialize_target_files(
                repository=self._po_repository,
                workspace_root=workspace_root,
                discovered_files=discovered_files,
                destinations=resolution.destinations,
            )
            if not target_files:
                return state.build()
            write_result = self._po_repository.add_entries(
                files=target_files,
                entries=_entry_drafts(audit),
            )
        except POProcessingInfrastructureError as error:
            return replace(
                state,
                failures=(
                    *failures,
                    SourceCatalogGenerationFailure(
                        stage="po-write",
                        target=site.id,
                        error_message=str(error),
                    ),
                ),
            ).build()
        write_state = replace(
            state,
            generated_entries=write_result.generated_entries,
            skipped_entries=write_result.skipped_entries,
            files_written=write_result.files_written,
        )
        po_processing_service = self._po_processing_service
        if (
            site.use_external_translator
            and po_processing_service is not None
            and write_result.written_relative_paths
        ):
            return self._translate_written_catalogs(
                state=write_state,
                site=site,
                cache_settings=cache_settings,
                po_processing_service=po_processing_service,
            )
        if not site.compile_mo or not write_result.written_relative_paths:
            return write_state.build()
        written_files = tuple(
            file_data
            for file_data in target_files
            if file_data.relative_path in write_result.written_relative_paths
        )
        compilation_strategy = self._mo_compilation_strategy_resolver.resolve(
            site.framework_type
        )
        mo_files_compiled, compilation_failures = compilation_strategy.compile_mo_files(
            site=site,
            files=written_files,
            fallback_repository=self._po_repository,
        )
        return replace(
            write_state,
            mo_files_compiled=mo_files_compiled,
            compilation_failures=tuple(compilation_failures),
        ).build()

    @staticmethod
    def _translate_written_catalogs(
        *,
        state: _GenerationResultState,
        site: RegisteredSite,
        cache_settings: POProcessingCacheSettings | None,
        po_processing_service: SourceCatalogPOProcessingService,
    ) -> SourceCatalogGenerationResult:
        """Translate generated entries through the existing shared PO workflow.

        Args:
            state:
                Generation state after shared PO insertion.
            site:
                Site whose effective flags control shared PO processing.
            cache_settings:
                Effective persistent-cache configuration for the run.
            po_processing_service:
                Existing shared PO workflow selected by the caller.

        Returns:
            SourceCatalogGenerationResult:
                Source-catalog result enriched with shared translation metrics.
        """
        try:
            processing_result = po_processing_service.process_site(
                site,
                cache_settings=cache_settings,
            )
        except POProcessingError as error:
            return replace(
                state,
                failures=(
                    *state.failures,
                    SourceCatalogGenerationFailure(
                        stage="automatic-translation",
                        target=site.id,
                        error_message=str(error),
                    ),
                ),
            ).build()
        return replace(
            state,
            mo_files_compiled=processing_result.mo_files_compiled,
            compilation_failures=processing_result.compilation_failures,
            translation=_GenerationTranslationState(
                translated=processing_result.entries_translated,
                cache_hits=processing_result.entries_translated_from_cache,
                provider_hits=processing_result.entries_translated_from_provider,
                failures=processing_result.failures,
            ),
        ).build()


def _entry_drafts(audit: SourceAuditResult) -> tuple[SourceCatalogEntryDraft, ...]:
    """Return deduplicated PO entry drafts from source-audit missing entries.

    Args:
        audit:
            Dry-run source-audit result.

    Returns:
        tuple[SourceCatalogEntryDraft, ...]:
            Deterministically deduplicated entry drafts.
    """
    drafts = {
        SourceCatalogEntryDraft(
            msgid=entry.msgid,
            context=entry.context,
            msgid_plural=entry.msgid_plural,
        )
        for entry in audit.missing_entries
    }
    return tuple(sorted(drafts, key=lambda item: (item.context or "", item.msgid)))


def _materialize_target_files(
    *,
    repository: SourceCatalogPORepository,
    workspace_root: Path,
    discovered_files: tuple[POFileData, ...],
    destinations: tuple[POCatalogDestination, ...],
) -> tuple[POFileData, ...]:
    """Return existing targets and create only explicitly authorized catalogs.

    Args:
        repository:
            Shared PO persistence boundary.
        workspace_root:
            Project workspace receiving authorized new catalogs.
        discovered_files:
            Discovered PO catalogs.
        destinations:
            Explicit destinations selected by the resolver.

    Returns:
        tuple[POFileData, ...]:
            Materialized catalogs eligible for source-audit insertion.
    """
    by_relative_path = {
        file_data.relative_path: file_data for file_data in discovered_files
    }
    targets: list[POFileData] = []
    for destination in destinations:
        existing = by_relative_path.get(destination.relative_path)
        if existing is not None:
            targets.append(existing)
            continue
        targets.append(
            repository.create_catalog(
                workspace_root=workspace_root,
                destination=destination,
            )
        )
    return tuple(targets)


def _framework_domain(framework_type: str) -> str | None:
    """Return default gettext catalog domain for known framework layouts.

    Args:
        framework_type:
            Persisted framework key.

    Returns:
        str | None:
            Domain filename stem or ``None`` for shared WordPress layouts.
    """
    return framework_catalog_domain(framework_type)


def _destination_failures(
    errors: tuple[ValueError, ...],
) -> tuple[SourceCatalogGenerationFailure, ...]:
    """Convert typed destination errors into public generation failures.

    Args:
        errors:
            Structured selection errors emitted by the resolver.

    Returns:
        tuple[SourceCatalogGenerationFailure, ...]:
            Operator-facing catalog-selection failures.
    """
    return tuple(
        SourceCatalogGenerationFailure(
            stage="catalog-selection",
            target=str(error),
            error_message=str(error),
        )
        for error in errors
    )


def _command_failures(
    results: tuple[SourceCatalogCommandResult, ...],
) -> tuple[SourceCatalogGenerationFailure, ...]:
    """Convert failed framework command results into generation failures.

    Args:
        results:
            Framework command results.

    Returns:
        tuple[SourceCatalogGenerationFailure, ...]:
            Controlled failures for unsuccessful commands.
    """
    return tuple(
        SourceCatalogGenerationFailure(
            stage="makemessages",
            target=result.locale,
            error_message=result.detail,
        )
        for result in results
        if not result.succeeded
    )
