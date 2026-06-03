"""Unit tests for source-audit catalog generation orchestration."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import cast

import polib

from polyglot_site_translator.adapters.django_source_audit import (
    DjangoSourceAuditScanner,
)
from polyglot_site_translator.adapters.source_audit_registry import (
    SourceAuditScannerRegistry,
)
from polyglot_site_translator.domain.po_processing.contracts import (
    POCatalogRepository,
    POCompilationStrategy,
)
from polyglot_site_translator.domain.po_processing.errors import (
    POProcessingInfrastructureError,
    POProcessingTranslationError,
)
from polyglot_site_translator.domain.po_processing.models import (
    POCompilationFailure,
    POFileData,
    POProcessingCacheSettings,
    POProcessingResult,
)
from polyglot_site_translator.domain.site_registry.models import (
    RegisteredSite,
    SiteProject,
)
from polyglot_site_translator.domain.source_audit.catalog_destinations import (
    POCatalogDestinationPolicy,
)
from polyglot_site_translator.domain.source_audit.models import (
    SourceCatalogCommandResult,
    SourceCatalogEntryDraft,
    SourceCatalogWriteResult,
)
from polyglot_site_translator.infrastructure.po_files import PolibPOCatalogRepository
from polyglot_site_translator.infrastructure.po_translation_cache_shelve import (
    ShelvePOTranslationCache,
)
from polyglot_site_translator.services.po_processing import POProcessingService
from polyglot_site_translator.services.source_audit import SourceAuditService
from polyglot_site_translator.services.source_catalog_generation import (
    SourceCatalogGenerationService,
    SourceCatalogPOProcessingService,
    _framework_domain,
)


class RecordingGenerationStrategy:
    """Record framework catalog preparation requests.

    Attributes:
        calls:
            Captured site, locales, and dry-run values.
        results:
            Structured command results returned by the strategy.
    """

    def __init__(
        self,
        results: tuple[SourceCatalogCommandResult, ...] = (),
    ) -> None:
        """Initialize strategy test state.

        Args:
            results:
                Structured command results returned by preparation.

        Returns:
            None:
                Test-only state is initialized.
        """
        self.calls: list[tuple[RegisteredSite, tuple[str, ...], bool]] = []
        self.results = results

    def prepare_catalogs(
        self,
        *,
        site: RegisteredSite,
        locales: tuple[str, ...],
        dry_run: bool,
    ) -> tuple[SourceCatalogCommandResult, ...]:
        """Record preparation parameters and return configured results.

        Args:
            site:
                Site received by the strategy.
            locales:
                Selected locale list.
            dry_run:
                Whether writes must be skipped.

        Returns:
            tuple[SourceCatalogCommandResult, ...]:
                Configured command results.
        """
        self.calls.append((site, locales, dry_run))
        return self.results


class StaticGenerationStrategyResolver:
    """Return one predefined framework generation strategy.

    Attributes:
        strategy:
            Strategy returned for any framework.
    """

    def __init__(self, strategy: RecordingGenerationStrategy) -> None:
        """Store strategy returned by the resolver.

        Args:
            strategy:
                Generation strategy used by service tests.

        Returns:
            None:
                Strategy is stored for later resolution.
        """
        self.strategy = strategy

    def resolve(self, framework_type: str) -> RecordingGenerationStrategy:
        """Return the configured generation strategy.

        Args:
            framework_type:
                Framework key accepted by the resolver contract.

        Returns:
            RecordingGenerationStrategy:
                Configured strategy.
        """
        return self.strategy


class RecordingCompilationStrategy:
    """Record reuse of the existing MO compilation strategy.

    Attributes:
        calls:
            Captured compilation requests.
    """

    def __init__(self) -> None:
        """Initialize empty captured compilation calls.

        Returns:
            None:
                Test-only mutable state is initialized.
        """
        self.calls: list[tuple[RegisteredSite, tuple[POFileData, ...]]] = []

    def compile_mo_files(
        self,
        *,
        site: RegisteredSite,
        files: tuple[POFileData, ...],
        fallback_repository: POCatalogRepository,
    ) -> tuple[int, list[POCompilationFailure]]:
        """Record compilation request and return successful file count.

        Args:
            site:
                Site requesting compilation.
            files:
                Updated PO catalogs.
            fallback_repository:
                Shared repository accepted by the existing strategy contract.

        Returns:
            tuple[int, list[POCompilationFailure]]:
                Successful compiled-file count and no failures.
        """
        self.calls.append((site, files))
        return len(files), []


class RecordingTranslationProvider:
    """Record deterministic translation-provider requests.

    Attributes:
        translations:
            Successful translation values keyed by source text.
        failures:
            Source texts configured to raise controlled failures.
        requests:
            Captured target-locale and text requests.
    """

    def __init__(
        self,
        *,
        translations: dict[str, str] | None = None,
        failures: set[str] | None = None,
    ) -> None:
        """Initialize deterministic translation-provider state.

        Args:
            translations:
                Successful translations keyed by source msgid.
            failures:
                Source texts configured to fail.

        Returns:
            None:
                Mutable test-only state is initialized.
        """
        self.translations = {} if translations is None else translations
        self.failures = set() if failures is None else failures
        self.requests: list[tuple[str, str]] = []

    def translate_text(self, *, text: str, target_locale: str) -> str:
        """Return configured translation or raise a controlled item failure.

        Args:
            text:
                Source text requested by shared PO processing.
            target_locale:
                Translation locale requested by shared PO processing.

        Returns:
            str:
                Configured deterministic translation.

        Raises:
            POProcessingTranslationError:
                Raised when the text is configured as a failure.
        """
        self.requests.append((target_locale, text))
        if text in self.failures:
            msg = f"translation failed for {target_locale}:{text}"
            raise POProcessingTranslationError(msg)
        return self.translations[text]


class StaticCompilationStrategyResolver:
    """Return one predefined MO compilation strategy.

    Attributes:
        strategy:
            Strategy returned for any framework.
    """

    def __init__(self, strategy: RecordingCompilationStrategy) -> None:
        """Store compilation strategy returned by the resolver.

        Args:
            strategy:
                Existing MO compilation strategy test double.

        Returns:
            None:
                Strategy is stored for later resolution.
        """
        self.strategy = strategy

    def resolve(self, framework_type: str) -> POCompilationStrategy:
        """Return configured compilation strategy.

        Args:
            framework_type:
                Framework key accepted by the resolver contract.

        Returns:
            RecordingCompilationStrategy:
                Configured compilation strategy.
        """
        return self.strategy


class FailingAddEntriesRepository(PolibPOCatalogRepository):
    """Raise one controlled infrastructure error during shared PO insertion.

    Attributes:
        None:
            This test repository keeps real discovery and fails only mutation.
    """

    @staticmethod
    def add_entries(
        *,
        files: tuple[POFileData, ...],
        entries: tuple[SourceCatalogEntryDraft, ...],
    ) -> SourceCatalogWriteResult:
        """Raise a deterministic shared PO insertion failure.

        Args:
            files:
                Real discovered target catalogs.
            entries:
                Real source-audit entry drafts.

        Returns:
            SourceCatalogWriteResult:
                This test repository never returns a result.

        Raises:
            POProcessingInfrastructureError:
                Always raised to exercise controlled workflow reporting.
        """
        msg = f"cannot write {len(entries)} entries into {len(files)} catalogs"
        raise POProcessingInfrastructureError(msg)


class FailingPOProcessingService:
    """Raise one controlled shared PO-processing infrastructure failure.

    Attributes:
        None:
            This test service is stateless.
    """

    @staticmethod
    def process_site(
        site: RegisteredSite,
        cache_settings: POProcessingCacheSettings | None = None,
    ) -> POProcessingResult:
        """Raise a deterministic shared PO-processing failure.

        Args:
            site:
                Site whose generated catalogs would be translated.
            cache_settings:
                Effective cache configuration accepted by the contract.

        Returns:
            POProcessingResult:
                This test service never returns a result.

        Raises:
            POProcessingInfrastructureError:
                Always raised to exercise structured generation reporting.
        """
        cache_label = "configured" if cache_settings is not None else "default"
        msg = f"cannot process {site.id} with {cache_label} cache"
        raise POProcessingInfrastructureError(msg)


def test_generation_service_writes_missing_entry_and_reuses_mo_compilation(
    tmp_path: Path,
) -> None:
    """Verify source findings become PO entries before existing MO compilation.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate catalog persistence and compilation reuse.
    """
    po_path = _write_django_fixture(tmp_path)
    generation_strategy = RecordingGenerationStrategy()
    compilation_strategy = RecordingCompilationStrategy()
    service = _build_service(
        generation_strategy=generation_strategy,
        compilation_strategy=compilation_strategy,
    )

    result = service.generate_missing_entries(_build_site(tmp_path))

    catalog = polib.pofile(str(po_path))
    generated = catalog.find("Missing title")
    assert generated is not None
    assert generated.msgstr == ""
    assert result.generated_entries == 1
    assert result.skipped_entries == 0
    assert result.files_written == 1
    assert result.mo_files_compiled == 1
    assert len(compilation_strategy.calls) == 1


def test_generation_service_dry_run_does_not_write_or_compile(tmp_path: Path) -> None:
    """Verify dry-run returns a plan without PO writes or MO compilation.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate side-effect isolation.
    """
    po_path = _write_django_fixture(tmp_path)
    before = po_path.read_text(encoding="utf-8")
    generation_strategy = RecordingGenerationStrategy()
    compilation_strategy = RecordingCompilationStrategy()
    service = _build_service(
        generation_strategy=generation_strategy,
        compilation_strategy=compilation_strategy,
    )

    result = service.generate_missing_entries(_build_site(tmp_path, dry_run=True))

    assert po_path.read_text(encoding="utf-8") == before
    assert result.dry_run is True
    assert result.planned_entries == 1
    assert result.generated_entries == 0
    assert compilation_strategy.calls == []
    assert generation_strategy.calls[0][2] is True


def test_generation_service_creates_catalog_from_explicit_project_default(
    tmp_path: Path,
) -> None:
    """Verify source generation creates only an explicitly configured target.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate authorized creation and entry persistence.
    """
    _write_django_fixture(tmp_path).unlink()
    service = _build_service(
        generation_strategy=RecordingGenerationStrategy(),
        compilation_strategy=RecordingCompilationStrategy(),
    )
    site = _build_site(tmp_path, compile_mo=False)
    site = replace(
        site,
        project=replace(
            site.project,
            catalog_destination_override=POCatalogDestinationPolicy(
                layout="custom-django",
                relative_path_template="custom/{locale}/django.po",
                allow_create=True,
            ),
        ),
    )

    result = service.generate_missing_entries(site)

    po_path = tmp_path / "custom" / "es" / "django.po"
    assert polib.pofile(str(po_path)).find("Missing title") is not None
    assert result.generated_entries == 1
    assert result.catalog_destinations[0].relative_path == "custom/es/django.po"


def test_generation_service_dry_run_previews_catalog_without_creating_it(
    tmp_path: Path,
) -> None:
    """Verify dry-run reports an explicit target without creating its file.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate side-effect-free destination preview.
    """
    _write_django_fixture(tmp_path).unlink()
    service = _build_service(
        generation_strategy=RecordingGenerationStrategy(),
        compilation_strategy=RecordingCompilationStrategy(),
    )
    site = _build_site(tmp_path, dry_run=True)
    site = replace(
        site,
        project=replace(
            site.project,
            catalog_destination_override=POCatalogDestinationPolicy(
                layout="custom-django",
                relative_path_template="custom/{locale}/django.po",
                allow_create=True,
            ),
        ),
    )

    result = service.generate_missing_entries(site)

    assert not (tmp_path / "custom" / "es" / "django.po").exists()
    assert result.dry_run is True
    assert result.catalog_destinations[0].create_required is True


def test_generation_service_reports_makemessages_failure_and_continues(
    tmp_path: Path,
) -> None:
    """Verify framework preparation failures do not prevent shared PO insertion.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate partial-failure reporting.
    """
    po_path = _write_django_fixture(tmp_path)
    command_result = SourceCatalogCommandResult(
        locale="es",
        domain="django",
        command=("python", "manage.py", "makemessages"),
        succeeded=False,
        detail="stderr=django unavailable",
    )
    service = _build_service(
        generation_strategy=RecordingGenerationStrategy((command_result,)),
        compilation_strategy=RecordingCompilationStrategy(),
    )

    result = service.generate_missing_entries(_build_site(tmp_path, compile_mo=False))

    assert polib.pofile(str(po_path)).find("Missing title") is not None
    assert result.generated_entries == 1
    assert result.failed_entries == 1
    assert result.failures[0].stage == "makemessages"


def test_generation_service_reports_missing_target_catalog(tmp_path: Path) -> None:
    """Verify locale selection failures return structured workflow output.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate controlled catalog-selection failure.
    """
    _write_django_fixture(tmp_path)
    service = _build_service(
        generation_strategy=RecordingGenerationStrategy(),
        compilation_strategy=RecordingCompilationStrategy(),
    )

    result = service.generate_missing_entries(
        _build_site(tmp_path, default_locale="pt_BR")
    )

    assert result.generated_entries == 0
    assert result.failed_entries == 1
    assert result.failures[0].stage == "catalog-selection"


def test_generation_service_reports_shared_po_write_failure(tmp_path: Path) -> None:
    """Verify shared persistence failures remain structured and observable.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate controlled PO-write failure.
    """
    _write_django_fixture(tmp_path)
    service = _build_service(
        generation_strategy=RecordingGenerationStrategy(),
        compilation_strategy=RecordingCompilationStrategy(),
        repository=FailingAddEntriesRepository(),
    )

    result = service.generate_missing_entries(_build_site(tmp_path))

    assert result.generated_entries == 0
    assert result.failed_entries == 1
    assert result.failures[0].stage == "po-write"


def test_generation_service_skips_compilation_when_no_new_entries(
    tmp_path: Path,
) -> None:
    """Verify repeat generation performs no MO compilation after no-op writes.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate duplicate-safe repeat execution.
    """
    _write_django_fixture(tmp_path)
    compilation_strategy = RecordingCompilationStrategy()
    service = _build_service(
        generation_strategy=RecordingGenerationStrategy(),
        compilation_strategy=compilation_strategy,
    )
    site = _build_site(tmp_path)

    first_result = service.generate_missing_entries(site)
    second_result = service.generate_missing_entries(site)

    assert first_result.generated_entries == 1
    assert second_result.generated_entries == 0
    assert len(compilation_strategy.calls) == 1


def test_generation_service_translates_generated_entry_when_opted_in(
    tmp_path: Path,
) -> None:
    """Verify generated entries reuse shared provider-backed PO processing.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate persisted translation and source metrics.
    """
    po_path = _write_django_fixture(tmp_path)
    provider = RecordingTranslationProvider(
        translations={"Missing title": "Titulo faltante"}
    )
    service = _build_service(
        generation_strategy=RecordingGenerationStrategy(),
        compilation_strategy=RecordingCompilationStrategy(),
        translation_provider=provider,
    )

    result = service.generate_missing_entries(
        _build_site(tmp_path, compile_mo=False, use_external_translator=True)
    )

    assert _msgstr(po_path, "Missing title") == "Titulo faltante"
    assert result.translated_entries == 1
    assert result.entries_translated_from_provider == 1
    assert result.entries_translated_from_cache == 0
    assert result.translation_failures == ()
    assert provider.requests == [("es", "Missing title")]


def test_generation_service_keeps_generated_entry_empty_when_translation_is_off(
    tmp_path: Path,
) -> None:
    """Verify opt-out generation never invokes the shared translation provider.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate empty msgstr persistence and provider isolation.
    """
    po_path = _write_django_fixture(tmp_path)
    provider = RecordingTranslationProvider(
        translations={"Missing title": "Titulo faltante"}
    )
    service = _build_service(
        generation_strategy=RecordingGenerationStrategy(),
        compilation_strategy=RecordingCompilationStrategy(),
        translation_provider=provider,
    )

    result = service.generate_missing_entries(
        _build_site(tmp_path, compile_mo=False, use_external_translator=False)
    )

    assert _msgstr(po_path, "Missing title") == ""
    assert result.translated_entries == 0
    assert provider.requests == []


def test_generation_service_uses_shared_translation_cache_before_provider(
    tmp_path: Path,
) -> None:
    """Verify source generation reuses persistent PO cache hits.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate cache metrics and provider isolation.
    """
    po_path = _write_django_fixture(tmp_path)
    cache_path = tmp_path / "cache" / "translations"
    cache = ShelvePOTranslationCache(cache_path=cache_path, enabled=True)
    cache.open()
    cache.set(
        base_language="es",
        text="Missing title",
        translated_text="Titulo desde cache",
    )
    cache.close()
    provider = RecordingTranslationProvider()
    service = _build_service(
        generation_strategy=RecordingGenerationStrategy(),
        compilation_strategy=RecordingCompilationStrategy(),
        translation_provider=provider,
    )

    result = service.generate_missing_entries(
        _build_site(tmp_path, compile_mo=False, use_external_translator=True),
        cache_settings=POProcessingCacheSettings(
            enabled=True,
            cache_path=str(cache_path),
        ),
    )

    assert _msgstr(po_path, "Missing title") == "Titulo desde cache"
    assert result.translated_entries == 1
    assert result.entries_translated_from_cache == 1
    assert result.entries_translated_from_provider == 0
    assert provider.requests == []


def test_generation_service_reports_partial_translation_failure_per_item(
    tmp_path: Path,
) -> None:
    """Verify provider failures remain item-scoped and preserve generated PO entry.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate structured translation failure reporting.
    """
    po_path = _write_django_fixture(tmp_path)
    provider = RecordingTranslationProvider(failures={"Missing title"})
    service = _build_service(
        generation_strategy=RecordingGenerationStrategy(),
        compilation_strategy=RecordingCompilationStrategy(),
        translation_provider=provider,
    )

    result = service.generate_missing_entries(
        _build_site(tmp_path, compile_mo=False, use_external_translator=True)
    )

    assert _msgstr(po_path, "Missing title") == ""
    assert result.translated_entries == 0
    assert result.failed_entries == 1
    assert result.translation_failures[0].msgid == "Missing title"


def test_generation_service_reports_shared_translation_workflow_failure(
    tmp_path: Path,
) -> None:
    """Verify shared PO workflow failures remain structured after insertion.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate source-generation failure reporting.
    """
    po_path = _write_django_fixture(tmp_path)
    service = _build_service(
        generation_strategy=RecordingGenerationStrategy(),
        compilation_strategy=RecordingCompilationStrategy(),
        po_processing_service=FailingPOProcessingService(),
    )

    result = service.generate_missing_entries(
        _build_site(tmp_path, compile_mo=False, use_external_translator=True)
    )

    assert _msgstr(po_path, "Missing title") == ""
    assert result.generated_entries == 1
    assert result.failed_entries == 1
    assert result.failures[0].stage == "automatic-translation"


def test_generation_service_dry_run_does_not_invoke_translation_provider(
    tmp_path: Path,
) -> None:
    """Verify dry-run prevents source-catalog translation side effects.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate provider isolation and dry-run metrics.
    """
    _write_django_fixture(tmp_path)
    provider = RecordingTranslationProvider(
        translations={"Missing title": "Titulo faltante"}
    )
    service = _build_service(
        generation_strategy=RecordingGenerationStrategy(),
        compilation_strategy=RecordingCompilationStrategy(),
        translation_provider=provider,
    )

    result = service.generate_missing_entries(
        _build_site(tmp_path, dry_run=True, use_external_translator=True)
    )

    assert result.dry_run is True
    assert result.translated_entries == 0
    assert provider.requests == []


def test_generation_service_stats_only_does_not_write_or_translate(
    tmp_path: Path,
) -> None:
    """Verify stats-only source generation reports plans without mutations.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate stats-only write and provider isolation.
    """
    po_path = _write_django_fixture(tmp_path)
    before = po_path.read_text(encoding="utf-8")
    provider = RecordingTranslationProvider(
        translations={"Missing title": "Titulo faltante"}
    )
    strategy = RecordingGenerationStrategy()
    service = _build_service(
        generation_strategy=strategy,
        compilation_strategy=RecordingCompilationStrategy(),
        translation_provider=provider,
    )

    result = service.generate_missing_entries(
        _build_site(tmp_path, stats_only=True, use_external_translator=True)
    )

    assert po_path.read_text(encoding="utf-8") == before
    assert result.stats_only is True
    assert result.translated_entries == 0
    assert strategy.calls[0][2] is True
    assert provider.requests == []


def test_framework_domain_supports_flask_and_shared_catalogs() -> None:
    """Verify target catalog domain selection remains framework-specific.

    Returns:
        None:
            Assertions validate Flask and shared WordPress domain behavior.
    """
    assert _framework_domain("flask") == "messages"
    assert _framework_domain("wordpress") is None


def _build_service(
    *,
    generation_strategy: RecordingGenerationStrategy,
    compilation_strategy: RecordingCompilationStrategy,
    repository: PolibPOCatalogRepository | None = None,
    translation_provider: RecordingTranslationProvider | None = None,
    po_processing_service: SourceCatalogPOProcessingService | None = None,
) -> SourceCatalogGenerationService:
    """Build source-catalog generation service with controlled strategies.

    Args:
        generation_strategy:
            Framework catalog preparation strategy.
        compilation_strategy:
            Existing MO compilation strategy.
        repository:
            Optional shared PO repository override.
        translation_provider:
            Optional shared PO translation provider.
        po_processing_service:
            Optional shared PO workflow override for infrastructure failures.

    Returns:
        SourceCatalogGenerationService:
            Service wired to real polib persistence.
    """
    resolved_repository = repository or PolibPOCatalogRepository()
    return SourceCatalogGenerationService(
        source_audit_service=SourceAuditService(
            scanner_registry=SourceAuditScannerRegistry(
                framework_scanners=(DjangoSourceAuditScanner(),),
                shared_scanners=(),
            ),
            po_repository=resolved_repository,
        ),
        po_repository=resolved_repository,
        generation_strategy_resolver=StaticGenerationStrategyResolver(
            generation_strategy
        ),
        mo_compilation_strategy_resolver=StaticCompilationStrategyResolver(
            compilation_strategy
        ),
        po_processing_service=(
            po_processing_service
            or POProcessingService(
                repository=resolved_repository,
                translation_provider=translation_provider,
                mo_compilation_strategy_resolver=StaticCompilationStrategyResolver(
                    compilation_strategy
                ),
            )
        ),
    )


def _msgstr(po_path: Path, msgid: str) -> str:
    """Return one required fixture translation with explicit missing handling.

    Args:
        po_path:
            PO fixture path to parse.
        msgid:
            Required gettext message identifier.

    Returns:
        str:
            Persisted singular translation value.

    Raises:
        AssertionError:
            Raised when the fixture entry is unexpectedly absent.
    """
    entry = polib.pofile(str(po_path)).find(msgid)
    if entry is None:
        msg = f"Expected PO fixture entry {msgid!r}."
        raise AssertionError(msg)
    return entry.msgstr


def _write_django_fixture(tmp_path: Path) -> Path:
    """Write Django source and PO fixtures with one missing gettext entry.

    Args:
        tmp_path:
            Temporary workspace root.

    Returns:
        Path:
            Written PO catalog path.
    """
    source_path = tmp_path / "shop" / "models.py"
    source_path.parent.mkdir()
    source_path.write_text(
        "from django.utils.translation import gettext\n"
        "title = gettext('Missing title')\n",
        encoding="utf-8",
    )
    po_path = tmp_path / "locale" / "es" / "LC_MESSAGES" / "django.po"
    po_path.parent.mkdir(parents=True)
    catalog = polib.POFile()
    catalog.metadata = {"Language": "es"}
    catalog.save(str(po_path))
    return po_path


def _build_site(
    tmp_path: Path,
    **overrides: bool | str,
) -> RegisteredSite:
    """Build a Django site fixture for source-catalog generation.

    Args:
        tmp_path:
            Temporary workspace root.
        **overrides:
            Optional site settings replacing deterministic defaults.

    Returns:
        RegisteredSite:
            Site fixture with selected generation options.
    """
    settings: dict[str, bool | str] = {
        "dry_run": False,
        "compile_mo": True,
        "default_locale": "es",
        "stats_only": False,
        "use_external_translator": False,
    }
    settings.update(overrides)
    return RegisteredSite(
        project=SiteProject(
            id="site-1",
            name="Site",
            framework_type="django",
            local_path=str(tmp_path),
            default_locale=cast(str, settings["default_locale"]),
            is_active=True,
            compile_mo=cast(bool, settings["compile_mo"]),
            dry_run=cast(bool, settings["dry_run"]),
            stats_only=cast(bool, settings["stats_only"]),
            use_external_translator=cast(
                bool,
                settings["use_external_translator"],
            ),
        ),
        remote_connection=None,
    )
