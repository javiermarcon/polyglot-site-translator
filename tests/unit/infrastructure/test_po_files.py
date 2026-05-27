"""Unit tests for PO file infrastructure helpers."""

from __future__ import annotations

from pathlib import Path

import polib
import pytest

from polyglot_site_translator.domain.po_processing.errors import (
    POProcessingCompilationError,
    POProcessingInfrastructureError,
)
from polyglot_site_translator.domain.po_processing.models import (
    POEntryData,
    POEntryId,
    POFileData,
)
from polyglot_site_translator.infrastructure.po_files import (
    PolibPOCatalogRepository,
    _apply_entries_to_polib,
    _build_family_key,
    _domain_msgstr_plural_from_polib,
    _entry_from_polib,
    _locale_from_filename,
    _nplurals_from_po,
)


def test_domain_msgstr_plural_from_polib_dict_int_keys() -> None:
    """Verify domain msgstr plural from polib dict int keys.

    Returns:
        value:
            Structured value returned by this callable.
    """
    entry = polib.POEntry(
        msgid="file",
        msgid_plural="files",
        msgstr_plural={0: "archivo", 1: "archivos"},
    )
    assert _domain_msgstr_plural_from_polib(entry) == {
        "0": "archivo",
        "1": "archivos",
    }


def test_domain_msgstr_plural_from_polib_list_positions() -> None:
    """Verify domain msgstr plural from polib list positions.

    Returns:
        value:
            Structured value returned by this callable.
    """
    entry = polib.POEntry(msgid="x")
    object.__setattr__(entry, "msgstr_plural", ["a", "b"])
    assert _domain_msgstr_plural_from_polib(entry) == {"0": "a", "1": "b"}


def test_domain_msgstr_plural_from_polib_empty_dict() -> None:
    """Verify domain msgstr plural from polib empty dict.

    Returns:
        value:
            Structured value returned by this callable.
    """
    entry = polib.POEntry(msgid="x", msgstr_plural={})
    assert _domain_msgstr_plural_from_polib(entry) == {}


def test_domain_msgstr_plural_from_polib_falsey_non_mapping_returns_empty_dict() -> (
    None
):
    """Verify domain msgstr plural from polib falsey non mapping returns empty dict.

    Returns:
        value:
            Structured value returned by this callable.
    """
    entry = polib.POEntry(msgid="x")
    object.__setattr__(entry, "msgstr_plural", None)
    assert _domain_msgstr_plural_from_polib(entry) == {}


def test_domain_msgstr_plural_from_polib_rejects_unsupported_type() -> None:
    """Verify domain msgstr plural from polib rejects unsupported type.

    Returns:
        value:
            Structured value returned by this callable.
    """
    entry = polib.POEntry(msgid="odd")
    object.__setattr__(entry, "msgstr_plural", 99)
    with pytest.raises(TypeError, match="Unexpected msgstr_plural type"):
        _domain_msgstr_plural_from_polib(entry)


def test_nplurals_from_po_reads_plural_forms_metadata() -> None:
    """Verify nplurals from po reads plural forms metadata.

    Returns:
        value:
            Structured value returned by this callable.
    """
    po_file = polib.POFile()
    po_file.metadata = {"Plural-Forms": "nplurals=3; plural=n > 1;"}

    assert _nplurals_from_po(po_file) == 3


def test_nplurals_from_po_defaults_to_two_when_metadata_missing() -> None:
    """Verify nplurals from po defaults to two when metadata missing.

    Returns:
        value:
            Structured value returned by this callable.
    """
    po_file = polib.POFile()

    assert _nplurals_from_po(po_file) == 2


def test_catalog_repository_discovers_sorted_files_by_family_and_locale(
    tmp_path: Path,
) -> None:
    """Verify catalog repository discovers sorted files by family and locale.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    first_dir = tmp_path / "plugin_b"
    second_dir = tmp_path / "plugin_a"
    first_dir.mkdir(parents=True, exist_ok=True)
    second_dir.mkdir(parents=True, exist_ok=True)
    _write_po_file(first_dir / "messages-es_AR.po", [("Hello", "")])
    _write_po_file(first_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po_file(second_dir / "checkout-es_ES.po", [("Cart", "Carrito")])
    repository = PolibPOCatalogRepository()

    discovered = repository.discover_po_files(tmp_path)

    assert [file_data.relative_path for file_data in discovered] == [
        "plugin_a/checkout-es_ES.po",
        "plugin_b/messages-es_AR.po",
        "plugin_b/messages-es_ES.po",
    ]
    assert [file_data.family_key for file_data in discovered] == [
        "plugin_a/checkout",
        "plugin_b/messages",
        "plugin_b/messages",
    ]


def test_catalog_repository_discovers_django_lc_messages_layout(
    tmp_path: Path,
) -> None:
    """Verify catalog repository reads locale from Django LC_MESSAGES layout.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    locale_root = tmp_path / "django_tables2" / "locale"
    _write_po_file(locale_root / "es" / "LC_MESSAGES" / "django.po", [("next", "")])
    _write_po_file(
        locale_root / "es_AR" / "LC_MESSAGES" / "django.po", [("next", "Siguiente")]
    )
    repository = PolibPOCatalogRepository()

    discovered = repository.discover_po_files(tmp_path)

    assert [file_data.relative_path for file_data in discovered] == [
        "django_tables2/locale/es/LC_MESSAGES/django.po",
        "django_tables2/locale/es_AR/LC_MESSAGES/django.po",
    ]
    assert [file_data.locale for file_data in discovered] == ["es", "es_AR"]
    assert [file_data.family_key for file_data in discovered] == [
        "django_tables2/locale/LC_MESSAGES/django",
        "django_tables2/locale/LC_MESSAGES/django",
    ]


def test_catalog_repository_discovers_flask_babel_lc_messages_layout(
    tmp_path: Path,
) -> None:
    """Verify Flask-Babel translation catalogs use gettext locale layout.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    translations_root = tmp_path / "flask_app" / "translations"
    _write_po_file(
        translations_root / "es" / "LC_MESSAGES" / "messages.po",
        [("Save", "")],
    )
    _write_po_file(
        translations_root / "pt_BR" / "LC_MESSAGES" / "messages.po",
        [("Save", "Salvar")],
    )
    repository = PolibPOCatalogRepository()

    discovered = repository.discover_po_files(tmp_path)

    assert [file_data.locale for file_data in discovered] == ["es", "pt_BR"]
    assert [file_data.family_key for file_data in discovered] == [
        "flask_app/translations/LC_MESSAGES/messages",
        "flask_app/translations/LC_MESSAGES/messages",
    ]


def test_catalog_repository_discovers_wordpress_language_pack_layouts(
    tmp_path: Path,
) -> None:
    """Verify WordPress text-domain and locale-only catalog layouts.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    plugin_root = tmp_path / "wp-content" / "languages" / "plugins"
    theme_root = tmp_path / "wp-content" / "languages" / "themes"
    _write_po_file(plugin_root / "shop-checkout-es_ES.po", [("Cart", "")])
    _write_po_file(plugin_root / "shop-checkout-de_DE_formal.po", [("Cart", "")])
    _write_po_file(theme_root / "es_ES.po", [("Previous", "")])
    _write_po_file(theme_root / "de_DE_formal.po", [("Previous", "")])
    repository = PolibPOCatalogRepository()

    discovered = repository.discover_po_files(tmp_path)

    assert [file_data.relative_path for file_data in discovered] == [
        "wp-content/languages/plugins/shop-checkout-de_DE_formal.po",
        "wp-content/languages/plugins/shop-checkout-es_ES.po",
        "wp-content/languages/themes/de_DE_formal.po",
        "wp-content/languages/themes/es_ES.po",
    ]
    assert [file_data.locale for file_data in discovered] == [
        "de_DE_formal",
        "es_ES",
        "de_DE_formal",
        "es_ES",
    ]
    assert [file_data.family_key for file_data in discovered] == [
        "wp-content/languages/plugins/shop-checkout",
        "wp-content/languages/plugins/shop-checkout",
        "wp-content/languages/themes/messages",
        "wp-content/languages/themes/messages",
    ]


def test_locale_from_filename_prefers_lc_messages_parent_locale() -> None:
    """Verify LC_MESSAGES paths use their parent locale directory.

    Returns:
        value:
            Structured value returned by this callable.
    """
    path = Path("django_tables2/locale/es/LC_MESSAGES/django.po")

    assert _locale_from_filename(path) == "es"


@pytest.mark.parametrize(
    ("path", "expected_locale"),
    [
        (Path("locale/es/LC_MESSAGES/django.po"), "es"),
        (Path("translations/pt_BR/LC_MESSAGES/messages.po"), "pt_BR"),
        (Path("languages/plugins/shop-checkout-es_ES.po"), "es_ES"),
        (Path("languages/plugins/shop-checkout-de_DE_formal.po"), "de_DE_formal"),
        (Path("languages/es_ES.po"), "es_ES"),
        (Path("languages/pt-BR.po"), "pt-BR"),
    ],
)
def test_locale_from_filename_supports_framework_catalog_layouts(
    path: Path,
    expected_locale: str,
) -> None:
    """Verify locale extraction for common framework catalog layouts.

    Args:
        path:
            Value supplied to this callable.
        expected_locale:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    assert _locale_from_filename(path) == expected_locale


def test_locale_from_filename_keeps_legacy_stem_fallback() -> None:
    """Verify unknown catalog stems keep the legacy stem fallback.

    Returns:
        value:
            Structured value returned by this callable.
    """
    assert _locale_from_filename(Path("locale/messages.po")) == "messages"


def test_build_family_key_groups_lc_messages_variants() -> None:
    """Verify LC_MESSAGES family keys omit the locale directory.

    Returns:
        value:
            Structured value returned by this callable.
    """
    family_key = _build_family_key(
        Path("django_tables2/locale/es/LC_MESSAGES/django.po"),
        "es",
    )

    assert family_key == "django_tables2/locale/LC_MESSAGES/django"


@pytest.mark.parametrize(
    ("relative_path", "locale", "expected_family"),
    [
        (
            Path("translations/es/LC_MESSAGES/messages.po"),
            "es",
            "translations/LC_MESSAGES/messages",
        ),
        (
            Path("languages/plugins/shop-checkout-es_ES.po"),
            "es_ES",
            "languages/plugins/shop-checkout",
        ),
        (
            Path("languages/plugins/shop-checkout-de_DE_formal.po"),
            "de_DE_formal",
            "languages/plugins/shop-checkout",
        ),
        (
            Path("languages/themes/es_ES.po"),
            "es_ES",
            "languages/themes/messages",
        ),
    ],
)
def test_build_family_key_groups_framework_catalog_variants(
    relative_path: Path,
    locale: str,
    expected_family: str,
) -> None:
    """Verify family grouping for common framework catalog layouts.

    Args:
        relative_path:
            Value supplied to this callable.
        locale:
            Value supplied to this callable.
        expected_family:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    assert _build_family_key(relative_path, locale) == expected_family


def test_build_family_key_keeps_legacy_suffix_fallback() -> None:
    """Verify non-standard stems keep legacy suffix family behavior.

    Returns:
        value:
            Structured value returned by this callable.
    """
    assert _build_family_key(Path("locale/messages-custom.po"), "custom") == (
        "locale/messages"
    )
    assert _build_family_key(Path("locale/messages.po"), "custom") == (
        "locale/messages"
    )


def test_catalog_repository_wraps_workspace_scan_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify catalog repository wraps workspace scan errors.

    Args:
        tmp_path:
            Value supplied to this callable.
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """
    repository = PolibPOCatalogRepository()

    def failing_rglob(self: Path, pattern: str) -> list[Path]:
        """Handle failing rglob.

        Args:
            self:
                Value supplied to this callable.
            pattern:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            OSError:
                Raised when this callable hits the corresponding error path.
        """
        if self == tmp_path:
            msg = "permission denied"
            raise OSError(msg)
        return []

    monkeypatch.setattr(Path, "rglob", failing_rglob)

    with pytest.raises(POProcessingInfrastructureError, match="PO discovery failed"):
        repository.discover_po_files(tmp_path)


def test_catalog_repository_wraps_po_parse_errors_during_discovery(
    tmp_path: Path,
) -> None:
    """Verify catalog repository wraps po parse errors during discovery.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    po_path = tmp_path / "locale" / "messages-es_ES.po"
    po_path.parent.mkdir(parents=True, exist_ok=True)
    po_path.write_bytes(b"\xff\xfe\x00\x00")
    repository = PolibPOCatalogRepository()

    with pytest.raises(POProcessingInfrastructureError, match="could not be parsed"):
        repository.discover_po_files(tmp_path)


def test_catalog_repository_saves_po_files_with_updated_entries(tmp_path: Path) -> None:
    """Verify catalog repository saves po files with updated entries.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    po_path = tmp_path / "locale" / "messages-es_ES.po"
    po_path.parent.mkdir(parents=True, exist_ok=True)
    _write_po_file(po_path, [("Save", "")])
    repository = PolibPOCatalogRepository()

    repository.save_po_files(
        (
            POFileData(
                source_path=str(po_path),
                relative_path="locale/messages-es_ES.po",
                locale="es_ES",
                family_key="locale/messages",
                nplurals=2,
                entries=(
                    POEntryData(
                        entry_id=POEntryId(
                            context=None,
                            msgid="Save",
                            msgid_plural=None,
                        ),
                        msgstr="Guardar",
                        msgstr_plural={},
                    ),
                ),
            ),
        )
    )

    saved = polib.pofile(str(po_path))
    saved_entry = saved.find("Save")
    assert saved_entry is not None
    assert saved_entry.msgstr == "Guardar"


def test_catalog_repository_wraps_po_load_errors_during_save(tmp_path: Path) -> None:
    """Verify catalog repository wraps po load errors during save.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    po_path = tmp_path / "locale" / "messages-es_ES.po"
    po_path.parent.mkdir(parents=True, exist_ok=True)
    po_path.write_bytes(b"\xff\xfe\x00\x00")
    repository = PolibPOCatalogRepository()

    with pytest.raises(
        POProcessingInfrastructureError, match="could not be loaded for save"
    ):
        repository.save_po_files((_build_po_file_data(po_path, tmp_path),))


def test_catalog_repository_wraps_po_write_errors_during_save(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify catalog repository wraps po write errors during save.

    Args:
        tmp_path:
            Value supplied to this callable.
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """
    po_path = tmp_path / "locale" / "messages-es_ES.po"
    po_path.parent.mkdir(parents=True, exist_ok=True)
    _write_po_file(po_path, [("Save", "")])

    def failing_save(self: polib.POFile, path: str) -> None:
        """Handle failing save.

        Args:
            self:
                Value supplied to this callable.
            path:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            OSError:
                Raised when this callable hits the corresponding error path.
        """
        msg = "read only"
        raise OSError(msg)

    monkeypatch.setattr(polib.POFile, "save", failing_save)
    repository = PolibPOCatalogRepository()

    with pytest.raises(POProcessingInfrastructureError, match="could not be saved"):
        repository.save_po_files((_build_po_file_data(po_path, tmp_path),))


def test_catalog_repository_compiles_mo_files_from_saved_po(tmp_path: Path) -> None:
    """Verify catalog repository compiles mo files from saved po.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    po_path = tmp_path / "locale" / "messages-es_ES.po"
    po_path.parent.mkdir(parents=True, exist_ok=True)
    po_file = polib.POFile()
    po_file.metadata = {"Language": "es_ES"}
    po_file.append(polib.POEntry(msgid="Save", msgstr="Guardar"))
    po_file.save(str(po_path))
    repository = PolibPOCatalogRepository()

    repository.compile_mo_file(_build_po_file_data(po_path, tmp_path))

    mo_path = po_path.with_suffix(".mo")
    compiled = polib.mofile(str(mo_path))
    compiled_entry = compiled.find("Save")
    assert mo_path.exists()
    assert compiled_entry is not None
    assert compiled_entry.msgstr == "Guardar"


def test_catalog_repository_raises_when_po_file_cannot_be_loaded_for_compile(
    tmp_path: Path,
) -> None:
    """Verify catalog repository raises when po file cannot be loaded for compile.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    po_path = tmp_path / "locale" / "messages-es_ES.po"
    po_path.parent.mkdir(parents=True, exist_ok=True)
    po_path.write_bytes(b"\xff\xfe\x00\x00")
    repository = PolibPOCatalogRepository()

    with pytest.raises(
        POProcessingCompilationError, match="could not be loaded for compile"
    ):
        repository.compile_mo_file(_build_po_file_data(po_path, tmp_path))


def test_catalog_repository_raises_when_mo_file_cannot_be_written(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify catalog repository raises when mo file cannot be written.

    Args:
        tmp_path:
            Value supplied to this callable.
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        OSError:
            Raised when this callable hits the corresponding error path.
    """
    po_path = tmp_path / "locale" / "messages-es_ES.po"
    po_path.parent.mkdir(parents=True, exist_ok=True)
    po_file = polib.POFile()
    po_file.metadata = {"Language": "es_ES"}
    po_file.append(polib.POEntry(msgid="Save", msgstr="Guardar"))
    po_file.save(str(po_path))

    def failing_save_as_mofile(self: polib.POFile, path: str) -> None:
        """Handle failing save as mofile.

        Args:
            self:
                Value supplied to this callable.
            path:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            OSError:
                Raised when this callable hits the corresponding error path.
        """
        msg = "disk full"
        raise OSError(msg)

    monkeypatch.setattr(polib.POFile, "save_as_mofile", failing_save_as_mofile)
    repository = PolibPOCatalogRepository()

    with pytest.raises(
        POProcessingCompilationError, match="could not be compiled to MO"
    ):
        repository.compile_mo_file(_build_po_file_data(po_path, tmp_path))


def test_apply_entries_to_polib_updates_only_matching_entries() -> None:
    """Verify apply entries to polib updates only matching entries.

    Returns:
        value:
            Structured value returned by this callable.
    """
    po_file = polib.POFile()
    po_file.append(polib.POEntry(msgid="Save", msgstr=""))
    po_file.append(polib.POEntry(msgid="Ignore", msgstr="Leave"))

    _apply_entries_to_polib(
        po_file,
        (
            POEntryData(
                entry_id=POEntryId(context=None, msgid="Save", msgid_plural=None),
                msgstr="Guardar",
                msgstr_plural={},
            ),
        ),
    )

    assert _entry_from_polib(po_file[0]).msgstr == "Guardar"
    assert _entry_from_polib(po_file[1]).msgstr == "Leave"


def test_apply_entries_to_polib_preserves_fuzzy_flag_when_requested() -> None:
    """Verify apply entries to polib can set the fuzzy flag.

    Returns:
        value:
            Structured value returned by this callable.
    """
    po_file = polib.POFile()
    po_file.append(polib.POEntry(msgid="Save", msgstr=""))

    _apply_entries_to_polib(
        po_file,
        (
            POEntryData(
                entry_id=POEntryId(context=None, msgid="Save", msgid_plural=None),
                msgstr="Guardar",
                msgstr_plural={},
                is_fuzzy=True,
            ),
        ),
    )

    assert po_file[0].msgstr == "Guardar"
    assert "fuzzy" in po_file[0].flags


def _build_po_file_data(path: Path, workspace_root: Path) -> POFileData:
    """Handle build po file data.

    Args:
        path:
            Value supplied to this callable.
        workspace_root:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    locale = _locale_from_filename(path)
    return POFileData(
        source_path=str(path),
        relative_path=str(path.relative_to(workspace_root)),
        locale=locale,
        family_key="messages",
        nplurals=2,
        entries=(),
    )


def _write_po_file(path: Path, entries: list[tuple[str, str]]) -> None:
    """Handle write po file.

    Args:
        path:
            Value supplied to this callable.
        entries:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    po_file = polib.POFile()
    po_file.metadata = {"Language": _locale_from_filename(path)}
    for msgid, msgstr in entries:
        po_file.append(polib.POEntry(msgid=msgid, msgstr=msgstr))
    po_file.save(str(path))
