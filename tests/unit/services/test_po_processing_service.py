"""Unit tests for PO processing service orchestration."""

from __future__ import annotations

from pathlib import Path
from typing import cast

import polib
import pytest

from polyglot_site_translator.domain.po_processing.errors import (
    POProcessingCacheError,
    POProcessingCompilationError,
    POProcessingInfrastructureError,
    POProcessingTranslationError,
)
from polyglot_site_translator.domain.po_processing.models import (
    POCompilationFailure,
    POEntryData,
    POEntryId,
    POFileData,
    POProcessingCacheSettings,
    POProcessingFailure,
    POProcessingProgress,
)
from polyglot_site_translator.domain.site_registry.models import (
    RegisteredSite,
    SiteProject,
)
from polyglot_site_translator.infrastructure.po_files import PolibPOCatalogRepository
from polyglot_site_translator.services.po_processing import (
    POProcessingService,
    _canonical_translation_value,
    _detect_variant_inconsistencies,
    _FamilyProcessingRuntime,
    _find_entry,
    _group_locales_by_base,
    _is_effectively_empty_translation,
    _is_translated,
    _resolve_processing_locales,
    _synchronize_family,
    _translate_missing_entries,
    _translate_text,
)


class StubTranslationProvider:
    """Test helper for StubTranslationProvider.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(self, translations: dict[tuple[str, str], str] | None = None) -> None:
        """Initialize the test helper state.

        Args:
            self:
                Value supplied to this callable.
            translations:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.translations = translations or {}
        self.requests: list[tuple[str, str]] = []

    def translate_text(self, *, text: str, target_locale: str) -> str:
        """Handle translate text.

        Args:
            self:
                Value supplied to this callable.
            text:
                Value supplied to this callable.
            target_locale:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        request = (target_locale, text)
        self.requests.append(request)
        return self.translations[request]


class FailingTranslationProvider:
    """Test helper for FailingTranslationProvider.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    @staticmethod
    def translate_text(*, text: str, target_locale: str) -> str:
        """Handle translate text.

        Args:
            text:
                Value supplied to this callable.
            target_locale:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            POProcessingTranslationError:
                Raised when this callable hits the corresponding error path.
        """
        msg = f"translation failed for {target_locale}:{text}"
        raise POProcessingTranslationError(msg)


class PartiallyFailingTranslationProvider:
    """Test helper for PartiallyFailingTranslationProvider.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(self) -> None:
        """Initialize the test helper state.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.requests: list[tuple[str, str]] = []

    def translate_text(self, *, text: str, target_locale: str) -> str:
        """Handle translate text.

        Args:
            self:
                Value supplied to this callable.
            text:
                Value supplied to this callable.
            target_locale:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            POProcessingTranslationError:
                Raised when this callable hits the corresponding error path.
        """
        request = (target_locale, text)
        self.requests.append(request)
        if text == "Broken":
            msg = f"translation failed for {target_locale}:{text}"
            raise POProcessingTranslationError(msg)
        return "Guardar"


class PartiallyFailingCompileRepository(PolibPOCatalogRepository):
    """Test helper for PartiallyFailingCompileRepository.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(self, failing_locale: str) -> None:
        """Initialize the test helper state.

        Args:
            self:
                Value supplied to this callable.
            failing_locale:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        super().__init__()
        self.failing_locale = failing_locale

    def compile_mo_file(self, file_data: POFileData) -> None:
        """Handle compile mo file.

        Args:
            self:
                Value supplied to this callable.
            file_data:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            POProcessingCompilationError:
                Raised when this callable hits the corresponding error path.
        """
        if file_data.locale == self.failing_locale:
            msg = (
                f"MO file '{file_data.source_path}' could not be compiled for locale "
                f"'{file_data.locale}'."
            )
            raise POProcessingCompilationError(msg)
        super().compile_mo_file(file_data)


class StubTranslationCache:
    """Test helper for StubTranslationCache.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(
        self,
        *,
        seed: dict[tuple[str, str], str] | None = None,
        enabled: bool = True,
        fail_on_set: bool = False,
    ) -> None:
        """Initialize the test helper state.

        Args:
            self:
                Value supplied to this callable.
            seed:
                Value supplied to this callable.
            enabled:
                Value supplied to this callable.
            fail_on_set:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.enabled = enabled
        self.fail_on_set = fail_on_set
        self.store = {} if seed is None else dict(seed)
        self.open_calls = 0
        self.close_calls = 0
        self.get_requests: list[tuple[str, str]] = []
        self.set_requests: list[tuple[str, str, str]] = []

    def open(self) -> None:
        """Handle open.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.open_calls += 1

    def close(self) -> None:
        """Handle close.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.close_calls += 1

    def get(self, *, base_language: str, text: str) -> str | None:
        """Handle get.

        Args:
            self:
                Value supplied to this callable.
            base_language:
                Value supplied to this callable.
            text:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self.get_requests.append((base_language, text))
        if not self.enabled:
            return None
        return self.store.get((base_language, text))

    def set(self, *, base_language: str, text: str, translated_text: str) -> None:
        """Handle set.

        Args:
            self:
                Value supplied to this callable.
            base_language:
                Value supplied to this callable.
            text:
                Value supplied to this callable.
            translated_text:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            POProcessingCacheError:
                Raised when this callable hits the corresponding error path.
        """
        self.set_requests.append((base_language, text, translated_text))
        if self.fail_on_set:
            msg = "cache write failed"
            raise POProcessingCacheError(msg)
        if self.enabled:
            self.store[(base_language, text)] = translated_text


def test_process_site_syncs_missing_variant_entries(tmp_path: Path) -> None:
    """Verify process site syncs missing variant entries.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(
        locale_dir / "messages-es_ES.po",
        [
            ("Hello", "Hola"),
        ],
    )
    _write_po(
        locale_dir / "messages-es_AR.po",
        [
            ("Hello", ""),
        ],
    )

    service = POProcessingService(repository=PolibPOCatalogRepository())

    result = service.process_site(_build_site(str(workspace), "es_ES"))

    synced_po = polib.pofile(str(locale_dir / "messages-es_AR.po"))
    compiled_es_es = polib.mofile(str(locale_dir / "messages-es_ES.mo"))
    compiled_es_ar = polib.mofile(str(locale_dir / "messages-es_AR.mo"))
    assert result.families_processed == 1
    assert result.files_found == 2
    assert result.entries_synchronized == 1
    assert result.mo_compiled == 2
    synced_entry = synced_po.find("Hello")
    compiled_es_es_entry = compiled_es_es.find("Hello")
    compiled_es_ar_entry = compiled_es_ar.find("Hello")
    assert result.families_found == 1
    assert result.entries_total == 2
    assert result.entries_missing == 1
    assert result.entries_fuzzy == 0
    assert result.entries_completed_from_sync == 1
    assert result.entries_reused_from_other_variant == 0
    assert result.entries_skipped_sync_only == 0
    assert synced_entry is not None
    assert compiled_es_es_entry is not None
    assert compiled_es_ar_entry is not None
    assert synced_entry.msgstr == "Hola"
    assert compiled_es_es_entry.msgstr == "Hola"
    assert compiled_es_ar_entry.msgstr == "Hola"


def test_process_site_handles_plural_entries_with_same_key(tmp_path: Path) -> None:
    """Verify process site handles plural entries with same key.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    es_es = polib.POFile()
    es_es.metadata = {"Language": "es_ES", "Plural-Forms": "nplurals=2; plural=n != 1;"}
    es_es.append(
        polib.POEntry(
            msgid="file",
            msgid_plural="files",
            msgstr_plural={0: "archivo", 1: "archivos"},
        )
    )
    es_es.save(str(locale_dir / "messages-es_ES.po"))
    es_ar = polib.POFile()
    es_ar.metadata = {"Language": "es_AR", "Plural-Forms": "nplurals=2; plural=n != 1;"}
    es_ar.append(
        polib.POEntry(
            msgid="file",
            msgid_plural="files",
            msgstr_plural={0: "", 1: ""},
        )
    )
    es_ar.save(str(locale_dir / "messages-es_AR.po"))

    service = POProcessingService(repository=PolibPOCatalogRepository())

    result = service.process_site(_build_site(str(workspace), "es_ES"))

    synced_po = polib.pofile(str(locale_dir / "messages-es_AR.po"))
    plural_entry = synced_po.find("file")
    assert result.entries_synchronized == 1
    assert plural_entry is not None
    assert plural_entry.msgstr_plural[0] == "archivo"
    assert plural_entry.msgstr_plural[1] == "archivos"


def test_process_site_reports_progress_by_family(tmp_path: Path) -> None:
    """Verify process site reports progress by family.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po(locale_dir / "messages-es_AR.po", [("Hello", "")])
    progress_events: list[POProcessingProgress] = []

    service = POProcessingService(repository=PolibPOCatalogRepository())

    result = service.process_site(
        _build_site(str(workspace), "es_ES"),
        progress_callback=progress_events.append,
    )

    assert result.families_processed == 1
    assert len(progress_events) == 2
    assert progress_events[0].processed_families == 0
    assert progress_events[0].completed_entries == 0
    assert progress_events[0].total_entries == 1
    assert progress_events[1].processed_families == 1
    assert progress_events[1].completed_entries == 1
    assert progress_events[1].total_entries == 1
    assert progress_events[1].entries_synchronized == 1
    assert progress_events[1].entries_translated == 0


def test_process_site_reports_entry_progress_for_partial_completion(
    tmp_path: Path,
) -> None:
    """Verify process site reports entry progress for partial completion.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "")])
    progress_events: list[POProcessingProgress] = []

    service = POProcessingService(repository=PolibPOCatalogRepository())

    result = service.process_site(
        _build_site(str(workspace), "es_ES"),
        progress_callback=progress_events.append,
    )

    assert result.entries_synchronized == 0
    assert result.entries_translated == 0
    assert len(progress_events) == 3
    assert progress_events[0].total_entries == 1
    assert progress_events[1].completed_entries == 0
    assert progress_events[1].total_entries == 1
    assert progress_events[1].current_file == "locale/messages-es_ES.po"
    assert progress_events[1].current_entry == "Save"
    assert progress_events[2].completed_entries == 0


def test_process_site_skips_hashtag_like_tokens_for_external_translation(
    tmp_path: Path,
) -> None:
    """Verify process site skips hashtag like tokens for external translation.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("#tag1", ""), ("Save", "")])
    provider = StubTranslationProvider({("es_ES", "Save"): "Guardar"})

    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=provider,
    )

    result = service.process_site(_build_site(str(workspace), "es_ES"))

    translated_po = polib.pofile(str(locale_dir / "messages-es_ES.po"))
    assert result.entries_translated == 1
    assert result.entries_failed == 0
    assert provider.requests == [("es_ES", "Save")]
    assert cast(polib.POEntry, translated_po.find("#tag1")).msgstr == ""
    assert cast(polib.POEntry, translated_po.find("Save")).msgstr == "Guardar"


def test_process_site_translates_django_lc_messages_layout(
    tmp_path: Path,
) -> None:
    """Verify process site translates Django LC_MESSAGES PO files.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "django_tables2" / "locale" / "es" / "LC_MESSAGES"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "django.po", [("previous", ""), ("next", "")])
    provider = StubTranslationProvider(
        {
            ("es", "previous"): "anterior",
            ("es", "next"): "siguiente",
        }
    )

    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=provider,
    )

    result = service.process_site(_build_site(str(workspace), "es"))

    translated_po = polib.pofile(str(locale_dir / "django.po"))
    assert result.files_discovered == 1
    assert result.families_processed == 1
    assert result.entries_total == 2
    assert result.entries_missing == 2
    assert result.entries_translated == 2
    assert provider.requests == [("es", "previous"), ("es", "next")]
    assert cast(polib.POEntry, translated_po.find("previous")).msgstr == "anterior"
    assert cast(polib.POEntry, translated_po.find("next")).msgstr == "siguiente"


def test_process_site_translates_common_framework_po_layouts(
    tmp_path: Path,
) -> None:
    """Verify process site translates Django, Flask, and WordPress PO layouts.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    django_dir = workspace / "django_app" / "locale" / "es" / "LC_MESSAGES"
    flask_dir = workspace / "flask_app" / "translations" / "es" / "LC_MESSAGES"
    wordpress_plugin_dir = workspace / "wp-content" / "languages" / "plugins"
    wordpress_theme_dir = workspace / "wp-content" / "languages" / "themes"
    django_dir.mkdir(parents=True, exist_ok=True)
    flask_dir.mkdir(parents=True, exist_ok=True)
    wordpress_plugin_dir.mkdir(parents=True, exist_ok=True)
    wordpress_theme_dir.mkdir(parents=True, exist_ok=True)
    _write_po(django_dir / "django.po", [("previous", ""), ("next", "")])
    _write_po(flask_dir / "messages.po", [("Save", "")])
    _write_po(wordpress_plugin_dir / "shop-checkout-es_ES.po", [("Cart", "")])
    _write_po(wordpress_theme_dir / "es_ES.po", [("Previous", "")])
    provider = StubTranslationProvider(
        {
            ("es", "previous"): "anterior",
            ("es", "next"): "siguiente",
            ("es", "Save"): "Guardar",
            ("es_ES", "Cart"): "Carrito",
            ("es_ES", "Previous"): "Anterior",
        }
    )

    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=provider,
    )

    result = service.process_site(_build_site(str(workspace), "es,es_ES"))

    django_po = polib.pofile(str(django_dir / "django.po"))
    flask_po = polib.pofile(str(flask_dir / "messages.po"))
    wordpress_plugin_po = polib.pofile(
        str(wordpress_plugin_dir / "shop-checkout-es_ES.po")
    )
    wordpress_theme_po = polib.pofile(str(wordpress_theme_dir / "es_ES.po"))
    assert result.files_discovered == 4
    assert result.families_processed == 4
    assert result.entries_translated == 5
    assert provider.requests == [
        ("es", "previous"),
        ("es", "next"),
        ("es", "Save"),
        ("es_ES", "Cart"),
        ("es_ES", "Previous"),
    ]
    assert cast(polib.POEntry, django_po.find("previous")).msgstr == "anterior"
    assert cast(polib.POEntry, django_po.find("next")).msgstr == "siguiente"
    assert cast(polib.POEntry, flask_po.find("Save")).msgstr == "Guardar"
    assert cast(polib.POEntry, wordpress_plugin_po.find("Cart")).msgstr == "Carrito"
    assert cast(polib.POEntry, wordpress_theme_po.find("Previous")).msgstr == "Anterior"


def test_process_site_skips_external_translation_when_site_disables_it(
    tmp_path: Path,
) -> None:
    """Verify process site skips external translation when site disables it.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "")])
    provider = StubTranslationProvider({("es_ES", "Save"): "Guardar"})

    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=provider,
    )

    result = service.process_site(
        _build_site(
            str(workspace),
            "es_ES",
            modes={"use_external_translator": False},
        )
    )

    translated_po = polib.pofile(str(locale_dir / "messages-es_ES.po"))
    assert result.entries_translated == 0
    assert result.entries_skipped_sync_only == 1
    assert provider.requests == []
    assert cast(polib.POEntry, translated_po.find("Save")).msgstr == ""


def test_process_site_translates_only_fuzzy_entries_when_enabled(
    tmp_path: Path,
) -> None:
    """Verify process site translates only fuzzy entries when enabled.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    po_file = polib.POFile()
    po_file.metadata = {"Language": "es_ES"}
    po_file.append(polib.POEntry(msgid="Save", msgstr="", flags=["fuzzy"]))
    po_file.append(polib.POEntry(msgid="Title", msgstr=""))
    po_file.save(str(locale_dir / "messages-es_ES.po"))
    provider = StubTranslationProvider({("es_ES", "Save"): "Guardar"})

    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=provider,
    )

    result = service.process_site(
        _build_site(str(workspace), "es_ES", modes={"only_fuzzy": True})
    )

    translated_po = polib.pofile(str(locale_dir / "messages-es_ES.po"))
    assert result.entries_pending == 1
    assert result.entries_total == 2
    assert result.entries_missing == 2
    assert result.entries_fuzzy == 1
    assert result.entries_translated == 1
    assert provider.requests == [("es_ES", "Save")]
    assert cast(polib.POEntry, translated_po.find("Save")).msgstr == "Guardar"
    assert cast(polib.POEntry, translated_po.find("Title")).msgstr == ""


def test_process_site_reuses_cached_translations_before_calling_provider(
    tmp_path: Path,
) -> None:
    """Verify process site reuses cached translations before calling provider.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "")])
    provider = StubTranslationProvider({("es_ES", "Save"): "Guardar-api"})
    cache = StubTranslationCache(seed={("es", "Save"): "Guardar-cache"})

    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=provider,
        translation_cache_factory=lambda *, cache_path, enabled: cache,
    )

    result = service.process_site(
        _build_site(str(workspace), "es_ES"),
        cache_settings=POProcessingCacheSettings(
            enabled=True,
            cache_path=str(tmp_path / "cache.db"),
        ),
    )

    translated_po = polib.pofile(str(locale_dir / "messages-es_ES.po"))
    assert result.entries_translated == 1
    assert result.entries_translated_from_cache == 1
    assert result.entries_translated_from_provider == 0
    assert result.cache_enabled is True
    assert provider.requests == []
    assert cache.open_calls == 1
    assert cache.close_calls == 1
    assert cast(polib.POEntry, translated_po.find("Save")).msgstr == "Guardar-cache"


def test_process_site_can_disable_cache_per_run_and_fall_back_to_provider(
    tmp_path: Path,
) -> None:
    """Verify process site can disable cache per run and fall back to provider.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "")])
    provider = StubTranslationProvider({("es_ES", "Save"): "Guardar"})
    cache = StubTranslationCache(seed={("es", "Save"): "Guardar-cache"}, enabled=False)

    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=provider,
        translation_cache_factory=lambda *, cache_path, enabled: cache,
    )

    result = service.process_site(
        _build_site(str(workspace), "es_ES", modes={"use_translation_cache": False}),
        cache_settings=POProcessingCacheSettings(
            enabled=False,
            cache_path=str(tmp_path / "cache.db"),
        ),
    )

    translated_po = polib.pofile(str(locale_dir / "messages-es_ES.po"))
    assert result.entries_translated == 1
    assert result.entries_translated_from_cache == 0
    assert result.entries_translated_from_provider == 1
    assert result.cache_enabled is False
    assert provider.requests == [("es_ES", "Save")]
    assert cast(polib.POEntry, translated_po.find("Save")).msgstr == "Guardar"


def test_process_site_collects_cache_failures_and_continues(tmp_path: Path) -> None:
    """Verify process site collects cache failures and continues.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "")])
    provider = StubTranslationProvider({("es_ES", "Save"): "Guardar"})
    cache = StubTranslationCache(fail_on_set=True)

    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=provider,
        translation_cache_factory=lambda *, cache_path, enabled: cache,
    )

    result = service.process_site(
        _build_site(str(workspace), "es_ES"),
        cache_settings=POProcessingCacheSettings(
            enabled=True,
            cache_path=str(tmp_path / "cache.db"),
        ),
    )

    translated_po = polib.pofile(str(locale_dir / "messages-es_ES.po"))
    assert result.entries_translated == 0
    assert result.entries_failed == 1
    assert result.failures[0].error_message == "cache write failed"
    assert cast(polib.POEntry, translated_po.find("Save")).msgstr == ""


def test_translate_text_without_cache_uses_provider_only() -> None:
    """Verify direct translation without cache skips cache branches.

    Returns:
        value:
            Structured value returned by this callable.
    """
    provider = StubTranslationProvider({("es_AR", "Save"): "Guardar"})

    translated_text, source = _translate_text(
        text="Save",
        locale="es_AR",
        translation_provider=provider,
        translation_cache=None,
    )

    assert translated_text == "Guardar"
    assert source == "provider"
    assert provider.requests == [("es_AR", "Save")]


def test_process_site_dry_run_reports_changes_without_writing_files(
    tmp_path: Path,
) -> None:
    """Verify process site dry run reports changes without writing files.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "")])
    provider = StubTranslationProvider({("es_ES", "Save"): "Guardar"})

    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=provider,
    )

    result = service.process_site(
        _build_site(str(workspace), "es_ES", modes={"dry_run": True})
    )

    translated_po = polib.pofile(str(locale_dir / "messages-es_ES.po"))
    assert result.entries_translated == 1
    assert result.files_written == 0
    assert result.mo_files_compiled == 0
    assert result.dry_run is True
    assert result.stats_only is False
    assert cast(polib.POEntry, translated_po.find("Save")).msgstr == ""


def test_process_site_stats_only_reports_changes_without_writing_files(
    tmp_path: Path,
) -> None:
    """Verify process site stats only reports changes without writing files.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "")])
    provider = StubTranslationProvider({("es_ES", "Save"): "Guardar"})

    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=provider,
    )

    result = service.process_site(
        _build_site(str(workspace), "es_ES", modes={"stats_only": True})
    )

    translated_po = polib.pofile(str(locale_dir / "messages-es_ES.po"))
    assert result.entries_translated == 1
    assert result.files_written == 0
    assert result.mo_files_compiled == 0
    assert result.stats_only is True
    assert cast(polib.POEntry, translated_po.find("Save")).msgstr == ""


def test_process_site_reports_variant_inconsistencies(tmp_path: Path) -> None:
    """Verify process site reports variant inconsistencies.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po(locale_dir / "messages-es_AR.po", [("Hello", "Che hola")])

    service = POProcessingService(repository=PolibPOCatalogRepository())

    result = service.process_site(
        _build_site(
            str(workspace),
            "es_ES",
            modes={"report_inconsistencies": True},
        )
    )

    assert result.variant_inconsistencies_found == 1
    assert result.variant_differences_found == 1
    assert len(result.variant_inconsistency_details) == 1
    assert result.variant_inconsistency_details == result.variant_difference_details
    assert result.variant_inconsistency_details[0].startswith(
        "Diferencia entre variantes: "
    )
    assert "msgid='Hello'" in result.variant_inconsistency_details[0]
    assert "es_AR, es_ES" in result.variant_inconsistency_details[0]


def test_process_site_returns_before_compiling_mo_when_project_disables_it(
    tmp_path: Path,
) -> None:
    """Verify process site returns before compiling mo when project disables it.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "Guardar")])
    service = POProcessingService(repository=PolibPOCatalogRepository())

    result = service.process_site(
        RegisteredSite(
            project=SiteProject(
                id="site-1",
                name="Site One",
                framework_type="wordpress",
                local_path=str(workspace),
                default_locale="es_ES",
                is_active=True,
                compile_mo=False,
            ),
            remote_connection=None,
        )
    )

    assert result.mo_files_compiled == 0
    assert result.compilation_failures == ()
    assert not (locale_dir / "messages-es_ES.mo").exists()


def test_process_site_collects_translation_failures_and_continues(
    tmp_path: Path,
) -> None:
    """Verify process site collects translation failures and continues.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Broken", ""), ("Save", "")])
    provider = PartiallyFailingTranslationProvider()

    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=provider,
    )

    result = service.process_site(_build_site(str(workspace), "es_ES"))

    translated_po = polib.pofile(str(locale_dir / "messages-es_ES.po"))
    assert result.entries_translated == 1
    assert result.entries_failed == 1
    assert result.failures == (
        POProcessingFailure(
            relative_path="locale/messages-es_ES.po",
            locale="es_ES",
            msgid="Broken",
            error_message="translation failed for es_ES:Broken",
        ),
    )
    assert cast(polib.POEntry, translated_po.find("Broken")).msgstr == ""
    assert cast(polib.POEntry, translated_po.find("Save")).msgstr == "Guardar"


def test_process_site_translates_multiple_entries_in_one_file(tmp_path: Path) -> None:
    """Verify process site translates multiple entries in one file.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(
        locale_dir / "messages-es_ES.po",
        [("Save", ""), ("Title", ""), ("Price", "")],
    )
    provider = StubTranslationProvider(
        {
            ("es_ES", "Save"): "Guardar",
            ("es_ES", "Title"): "Titulo",
            ("es_ES", "Price"): "Precio",
        }
    )

    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=provider,
    )

    result = service.process_site(_build_site(str(workspace), "es_ES"))

    translated_po = polib.pofile(str(locale_dir / "messages-es_ES.po"))
    assert result.entries_translated == 3
    assert provider.requests == [
        ("es_ES", "Save"),
        ("es_ES", "Title"),
        ("es_ES", "Price"),
    ]
    assert cast(polib.POEntry, translated_po.find("Save")).msgstr == "Guardar"
    assert cast(polib.POEntry, translated_po.find("Title")).msgstr == "Titulo"
    assert cast(polib.POEntry, translated_po.find("Price")).msgstr == "Precio"


def test_process_site_progress_reports_current_file_and_entry(tmp_path: Path) -> None:
    """Verify process site progress reports current file and entry.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", ""), ("Title", "")])
    provider = StubTranslationProvider(
        {
            ("es_ES", "Save"): "Guardar",
            ("es_ES", "Title"): "Titulo",
        }
    )
    progress_events: list[POProcessingProgress] = []

    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=provider,
    )

    service.process_site(
        _build_site(str(workspace), "es_ES"),
        progress_callback=progress_events.append,
    )

    assert any(
        event.current_file == "locale/messages-es_ES.po"
        and event.current_entry == "Save"
        for event in progress_events
    )
    assert any(
        event.current_file == "locale/messages-es_ES.po"
        and event.current_entry == "Title"
        for event in progress_events
    )


def test_process_site_accepts_multiple_configured_default_locales(
    tmp_path: Path,
) -> None:
    """Verify process site accepts multiple configured default locales.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(
        locale_dir / "messages-es_ES.po",
        [
            ("Hello", "Hola"),
        ],
    )
    _write_po(
        locale_dir / "messages-es_AR.po",
        [
            ("Hello", ""),
        ],
    )
    _write_po(
        locale_dir / "messages-pt_BR.po",
        [
            ("Hello", "Ola"),
        ],
    )

    service = POProcessingService(repository=PolibPOCatalogRepository())

    result = service.process_site(_build_site(str(workspace), "pt_BR, es_ES, es_AR"))

    synced_po = polib.pofile(str(locale_dir / "messages-es_AR.po"))
    assert result.families_processed == 1
    assert result.entries_synchronized == 1
    synced_entry = synced_po.find("Hello")
    assert synced_entry is not None
    assert synced_entry.msgstr == "Hola"


def test_process_site_returns_zero_result_when_no_matching_locale_files(
    tmp_path: Path,
) -> None:
    """Verify process site returns zero result when no matching locale files.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    _write_po(workspace / "messages-en_US.po", [("Hello", "Hello")])
    service = POProcessingService(repository=PolibPOCatalogRepository())

    result = service.process_site(_build_site(str(workspace), "es_ES"))

    assert result.files_discovered == 0
    assert result.families_processed == 0
    assert result.mo_files_compiled == 0
    assert result.entries_synchronized == 0
    assert result.entries_translated == 0


def test_process_site_raises_when_po_file_is_invalid(tmp_path: Path) -> None:
    """Verify process site raises when po file is invalid.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    invalid_file = workspace / "messages-es_ES.po"
    invalid_file.write_bytes(b"\xff\xfe\x00\x00")
    service = POProcessingService(repository=PolibPOCatalogRepository())

    with pytest.raises(POProcessingInfrastructureError):
        service.process_site(_build_site(str(workspace), "es_ES"))


def test_process_site_reuses_translation_memory_across_families(tmp_path: Path) -> None:
    """Verify process site reuses translation memory across families.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    first_dir = workspace / "plugin_a"
    second_dir = workspace / "plugin_b"
    first_dir.mkdir(parents=True, exist_ok=True)
    second_dir.mkdir(parents=True, exist_ok=True)
    _write_po(first_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po(first_dir / "messages-es_AR.po", [("Hello", "")])
    _write_po(second_dir / "checkout-es_ES.po", [("Hello", "")])
    _write_po(second_dir / "checkout-es_AR.po", [("Hello", "")])

    service = POProcessingService(repository=PolibPOCatalogRepository())

    result = service.process_site(_build_site(str(workspace), "es_ES,es_AR"))

    synced_po = polib.pofile(str(second_dir / "checkout-es_AR.po"))
    synced_entry = synced_po.find("Hello")
    assert result.families_processed == 2
    assert result.families_found == 2
    assert result.entries_completed_from_sync == 1
    assert result.entries_reused_from_other_variant == 1
    assert result.entries_synchronized == 3
    assert result.entries_translated == 0
    assert synced_entry is not None
    assert synced_entry.msgstr == "Hola"


def test_process_site_translates_missing_entries_with_external_provider(
    tmp_path: Path,
) -> None:
    """Verify process site translates missing entries with external provider.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "")])
    _write_po(locale_dir / "messages-es_AR.po", [("Save", "")])
    provider = StubTranslationProvider({("es_ES", "Save"): "Guardar"})

    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=provider,
    )

    result = service.process_site(_build_site(str(workspace), "es_ES,es_AR"))

    es_es_po = polib.pofile(str(locale_dir / "messages-es_ES.po"))
    es_ar_po = polib.pofile(str(locale_dir / "messages-es_AR.po"))
    assert result.entries_synchronized == 1
    assert result.entries_translated == 1
    assert result.entries_translated_from_api == 1
    assert provider.requests == [("es_ES", "Save")]
    assert cast(polib.POEntry, es_es_po.find("Save")).msgstr == "Guardar"
    assert cast(polib.POEntry, es_ar_po.find("Save")).msgstr == "Guardar"


def test_process_site_translates_plural_entries_with_external_provider(
    tmp_path: Path,
) -> None:
    """Verify process site translates plural entries with external provider.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    es_es = polib.POFile()
    es_es.metadata = {"Language": "es_ES", "Plural-Forms": "nplurals=3; plural=n > 1;"}
    es_es.append(
        polib.POEntry(
            msgid="day",
            msgid_plural="days",
            msgstr_plural={0: "", 1: "", 2: ""},
        )
    )
    es_es.save(str(locale_dir / "messages-es_ES.po"))
    provider = StubTranslationProvider(
        {
            ("es_ES", "day"): "dia",
            ("es_ES", "days"): "dias",
        }
    )

    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=provider,
    )

    result = service.process_site(_build_site(str(workspace), "es_ES"))

    translated_po = polib.pofile(str(locale_dir / "messages-es_ES.po"))
    translated_entry = translated_po.find("day")
    assert result.entries_synchronized == 0
    assert result.entries_translated == 1
    assert translated_entry is not None
    assert translated_entry.msgstr_plural[0] == "dia"
    assert translated_entry.msgstr_plural[1] == "dias"
    assert translated_entry.msgstr_plural[2] == "dias"


def test_process_site_filters_by_exact_selected_locales(tmp_path: Path) -> None:
    """Verify process site filters by exact selected locales.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po(locale_dir / "messages-es_AR.po", [("Hello", "")])
    _write_po(locale_dir / "messages-es_MX.po", [("Hello", "")])

    service = POProcessingService(repository=PolibPOCatalogRepository())

    result = service.process_site(_build_site(str(workspace), "es_ES,es_AR"))

    es_ar_po = polib.pofile(str(locale_dir / "messages-es_AR.po"))
    es_mx_po = polib.pofile(str(locale_dir / "messages-es_MX.po"))
    assert result.files_discovered == 2
    assert result.entries_synchronized == 1
    assert cast(polib.POEntry, es_ar_po.find("Hello")).msgstr == "Hola"
    assert cast(polib.POEntry, es_mx_po.find("Hello")).msgstr == ""


def test_process_site_raises_every_external_translat_f_3d2d(
    tmp_path: Path,
) -> None:
    """Verify process site raises when every external translation fails and no file.

    can….

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "")])
    service = POProcessingService(
        repository=PolibPOCatalogRepository(),
        translation_provider=FailingTranslationProvider(),
    )

    result = service.process_site(_build_site(str(workspace), "es_ES"))

    assert result.entries_translated == 0
    assert result.entries_failed == 1
    assert result.failures[0].relative_path == "locale/messages-es_ES.po"


def test_process_site_collects_mo_compilation_failures_and_continues(
    tmp_path: Path,
) -> None:
    """Verify process site collects mo compilation failures and continues.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    workspace = tmp_path / "workspace"
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po(locale_dir / "messages-es_AR.po", [("Hello", "")])
    service = POProcessingService(repository=PartiallyFailingCompileRepository("es_AR"))

    result = service.process_site(_build_site(str(workspace), "es_ES"))

    assert result.entries_synchronized == 1
    assert result.mo_files_compiled == 1
    assert result.compilation_failures == (
        POCompilationFailure(
            relative_path="locale/messages-es_AR.po",
            locale="es_AR",
            mo_path="locale/messages-es_AR.mo",
            error_message=(
                f"MO file '{locale_dir / 'messages-es_AR.po'}' could not be compiled "
                "for locale 'es_AR'."
            ),
        ),
    )
    assert (locale_dir / "messages-es_ES.mo").exists()
    assert not (locale_dir / "messages-es_AR.mo").exists()


def test_find_entry_returns_matching_entry_and_none_for_missing() -> None:
    """Verify find entry returns matching entry and none for missing.

    Returns:
        value:
            Structured value returned by this callable.
    """
    entry = POEntryData(
        entry_id=POEntryId(context=None, msgid="Save", msgid_plural=None),
        msgstr="Guardar",
        msgstr_plural={},
    )

    assert _find_entry([entry], entry.entry_id) is entry
    assert (
        _find_entry(
            [entry], POEntryId(context=None, msgid="Missing", msgid_plural=None)
        )
        is None
    )


def test_resolve_processi_locales_keeps_first_configur_e094() -> None:
    """Verify resolve processing locales keeps first configured locale and appends new.

    ones.

    Returns:
        value:
            Structured value returned by this callable.
    """
    resolved = _resolve_processing_locales(
        target_files=(
            POFileData(
                source_path="workspace/messages-es_ES.po",
                relative_path="locale/messages-es_ES.po",
                locale="es_ES",
                family_key="messages",
                nplurals=2,
                entries=(),
            ),
            POFileData(
                source_path="workspace/messages-es_AR.po",
                relative_path="locale/messages-es_AR.po",
                locale="es_AR",
                family_key="messages",
                nplurals=2,
                entries=(),
            ),
        ),
        configured_locales=("es_ES",),
    )

    assert resolved == ("es_ES", "es_AR")


def test_detect_variant_inconsistencies_ignores_single_translated_variant() -> None:
    """Verify detect variant inconsistencies ignores single translated variant.

    Returns:
        value:
            Structured value returned by this callable.
    """
    grouped_files = (
        POFileData(
            source_path="workspace/messages-es_ES.po",
            relative_path="locale/messages-es_ES.po",
            locale="es_ES",
            family_key="messages",
            nplurals=2,
            entries=(
                POEntryData(
                    entry_id=POEntryId(context=None, msgid="Hello", msgid_plural=None),
                    msgstr="Hola",
                    msgstr_plural={},
                ),
            ),
        ),
        POFileData(
            source_path="workspace/messages-es_AR.po",
            relative_path="locale/messages-es_AR.po",
            locale="es_AR",
            family_key="messages",
            nplurals=2,
            entries=(
                POEntryData(
                    entry_id=POEntryId(context=None, msgid="Hello", msgid_plural=None),
                    msgstr="",
                    msgstr_plural={},
                ),
            ),
        ),
    )

    assert (
        _detect_variant_inconsistencies(grouped_files=grouped_files, enabled=True) == []
    )


def test_detect_variant_inconsistencies_ignores_matching_translated_variants() -> None:
    """Verify detect variant inconsistencies ignores matching translations.

    Returns:
        value:
            Structured value returned by this callable.
    """
    grouped_files = (
        POFileData(
            source_path="workspace/messages-es_ES.po",
            relative_path="locale/messages-es_ES.po",
            locale="es_ES",
            family_key="messages",
            nplurals=2,
            entries=(
                POEntryData(
                    entry_id=POEntryId(context=None, msgid="Hello", msgid_plural=None),
                    msgstr="Hola",
                    msgstr_plural={},
                ),
            ),
        ),
        POFileData(
            source_path="workspace/messages-es_AR.po",
            relative_path="locale/messages-es_AR.po",
            locale="es_AR",
            family_key="messages",
            nplurals=2,
            entries=(
                POEntryData(
                    entry_id=POEntryId(context=None, msgid="Hello", msgid_plural=None),
                    msgstr="Hola",
                    msgstr_plural={},
                ),
            ),
        ),
    )

    assert (
        _detect_variant_inconsistencies(grouped_files=grouped_files, enabled=True) == []
    )


def test_canonical_translation_value_normalizes_plural_maps() -> None:
    """Verify canonical translation value normalizes plural maps.

    Returns:
        value:
            Structured value returned by this callable.
    """
    canonical = _canonical_translation_value({"1": "dias", "0": "dia"})

    assert canonical == "0=dia\x1f1=dias"


def test_is_effectively_empty_translation_treats_blank_plural_maps_as_empty() -> None:
    """Verify is effectively empty translation treats blank plural maps as empty.

    Returns:
        value:
            Structured value returned by this callable.
    """
    assert _is_effectively_empty_translation({"0": " ", "1": ""}) is True
    assert _is_effectively_empty_translation({"0": "uno"}) is False


def test_is_translated_requires_plural_map_entries_for_plural_po_entries() -> None:
    """Verify is translated requires plural map entries for plural po entries.

    Returns:
        value:
            Structured value returned by this callable.
    """
    untranslated = POEntryData(
        entry_id=POEntryId(context=None, msgid="day", msgid_plural="days"),
        msgstr="",
        msgstr_plural={},
    )
    translated = POEntryData(
        entry_id=POEntryId(context=None, msgid="day", msgid_plural="days"),
        msgstr="",
        msgstr_plural={"0": "dia", "1": "dias"},
    )

    assert _is_translated(untranslated) is False
    assert _is_translated(translated) is True


def test_synchronize_family_does_not_overwrite_existing_target_translation() -> None:
    """Verify synchronize family does not overwrite existing target translation.

    Returns:
        value:
            Structured value returned by this callable.
    """
    entry_id = POEntryId(context=None, msgid="Hello", msgid_plural=None)
    source_entry = POEntryData(entry_id=entry_id, msgstr="Hola", msgstr_plural={})
    translated_target = POEntryData(
        entry_id=entry_id, msgstr="Che hola", msgstr_plural={}
    )
    family_entries = {
        "es_ES": [source_entry],
        "es_AR": [translated_target],
    }

    synchronized = _synchronize_family(
        family_entries=family_entries,
        selected_locales=("es_ES", "es_AR"),
        locale_groups=_group_locales_by_base(("es_ES", "es_AR")),
        translation_memory={"es_ES": {entry_id: "Hola"}},
    )

    assert synchronized == 0
    assert translated_target.msgstr == "Che hola"


def test_translate_missing_entries_skips_selected_locales_without_a_file() -> None:
    """Verify translate missing entries skips selected locales without a file.

    Returns:
        value:
            Structured value returned by this callable.
    """
    entry = POEntryData(
        entry_id=POEntryId(context=None, msgid="Save", msgid_plural=None),
        msgstr="",
        msgstr_plural={},
    )
    family_entries = {"es_ES": [entry]}
    file_by_locale = {
        "es_ES": POFileData(
            source_path="workspace/messages-es_ES.po",
            relative_path="locale/messages-es_ES.po",
            locale="es_ES",
            family_key="locale/messages",
            nplurals=2,
            entries=(entry,),
        )
    }

    outcome = _translate_missing_entries(
        family_entries=family_entries,
        selected_locales=("es_ES", "es_AR"),
        translation_memory={},
        file_by_locale=file_by_locale,
        runtime=_FamilyProcessingRuntime(translation_provider=None),
    )

    assert outcome.synchronized_entries == 0
    assert outcome.reused_from_other_variant == 0
    assert outcome.translated_entries == 0
    assert outcome.translated_from_cache == 0
    assert outcome.translated_from_provider == 0
    assert outcome.skipped_sync_only == 1
    assert outcome.failures == ()


def _build_site(
    local_path: str,
    default_locale: str,
    *,
    modes: dict[str, bool] | None = None,
) -> RegisteredSite:
    """Handle build site.

    Args:
        local_path:
            Value supplied to this callable.
        default_locale:
            Value supplied to this callable.
        modes:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    resolved_modes = {
        "compile_mo": True,
        "use_external_translator": True,
        "use_translation_cache": True,
        "only_fuzzy": False,
        "dry_run": False,
        "stats_only": False,
        "report_inconsistencies": False,
    }
    if modes is not None:
        resolved_modes.update(modes)
    return RegisteredSite(
        project=SiteProject(
            id="site-1",
            name="Site One",
            framework_type="wordpress",
            local_path=local_path,
            default_locale=default_locale,
            is_active=True,
            compile_mo=resolved_modes["compile_mo"],
            use_external_translator=resolved_modes["use_external_translator"],
            use_translation_cache=resolved_modes["use_translation_cache"],
            only_fuzzy=resolved_modes["only_fuzzy"],
            dry_run=resolved_modes["dry_run"],
            stats_only=resolved_modes["stats_only"],
            report_inconsistencies=resolved_modes["report_inconsistencies"],
        ),
        remote_connection=None,
    )


def _write_po(path: Path, entries: list[tuple[str, str]]) -> None:
    """Handle write po.

    Args:
        path:
            Value supplied to this callable.
        entries:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    po_file = polib.POFile()
    po_file.metadata = {"Language": path.stem.split("-")[-1]}
    for msgid, msgstr in entries:
        po_file.append(polib.POEntry(msgid=msgid, msgstr=msgstr))
    po_file.save(str(path))
