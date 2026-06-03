"""Infrastructure repository for reading/writing PO files with polib."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import re
from typing import Any, cast, override

import polib

from polyglot_site_translator.domain.po_processing.contracts import POCatalogRepository
from polyglot_site_translator.domain.po_processing.errors import (
    POProcessingCompilationError,
    POProcessingInfrastructureError,
)
from polyglot_site_translator.domain.po_processing.models import (
    POEntryData,
    POEntryId,
    POFileData,
)
from polyglot_site_translator.domain.source_audit.catalog_destinations import (
    POCatalogDestination,
)
from polyglot_site_translator.domain.source_audit.models import (
    SourceCatalogEntryDraft,
    SourceCatalogWriteResult,
)

_LOCALE_PATTERN = re.compile(
    r"^[a-z]{2,3}(?:[_-][A-Za-z0-9]{2,8}){0,4}(?:@[A-Za-z0-9_]+)?$"
)
_DOMAIN_LOCALE_STEM_PATTERN = re.compile(
    r"^(?P<domain>.+)-"
    r"(?P<locale>[a-z]{2,3}(?:[_-][A-Za-z0-9]{2,8}){0,4}"
    r"(?:@[A-Za-z0-9_]+)?)$"
)
_LOCALE_ONLY_FAMILY_STEM = "messages"


class PolibPOCatalogRepository(POCatalogRepository):
    """Load and persist PO files using `polib`.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    @override
    def discover_po_files(self, workspace_root: Path) -> tuple[POFileData, ...]:
        """Discover PO files under a workspace and normalize them into domain models.

        Args:
            self:
                Repository implementing the PO catalog persistence contract.
            workspace_root:
                Project workspace to scan recursively for gettext catalogs.

        Returns:
            tuple[POFileData, ...]:
                Parsed catalogs grouped deterministically by translation
                family and locale.

        Raises:
            POProcessingInfrastructureError:
                Raised when scanning or parsing a catalog fails.
        """
        files: list[POFileData] = []
        by_family: dict[str, list[POFileData]] = defaultdict(list)
        try:
            discovered_paths = sorted(workspace_root.rglob("*.po"))
        except OSError as error:
            msg = f"PO discovery failed for workspace '{workspace_root}'."
            raise POProcessingInfrastructureError(msg) from error
        for path in discovered_paths:
            locale = _locale_from_filename(path)
            relative_path = path.relative_to(workspace_root)
            family_key = _build_family_key(relative_path, locale)
            try:
                po_file = polib.pofile(str(path))
            except (OSError, UnicodeDecodeError) as error:
                msg = f"PO file '{path}' could not be parsed."
                raise POProcessingInfrastructureError(msg) from error
            file_data = POFileData(
                source_path=str(path),
                relative_path=str(relative_path),
                locale=locale,
                family_key=family_key,
                nplurals=_nplurals_from_po(po_file),
                entries=tuple(_entry_from_polib(item) for item in po_file),
            )
            by_family[family_key].append(file_data)
        for family in sorted(by_family):
            files.extend(sorted(by_family[family], key=lambda item: item.locale))
        return tuple(files)

    @override
    def save_po_files(self, files: tuple[POFileData, ...]) -> None:
        """Write updated domain entries back into their source PO files.

        Args:
            self:
                Repository implementing the PO catalog persistence contract.
            files:
                Updated domain catalogs whose source files must be persisted.

        Returns:
            None:
                Source PO files are updated in place on disk.

        Raises:
            POProcessingInfrastructureError:
                Raised when a source catalog cannot be loaded or saved.
        """
        for file_data in files:
            path = Path(file_data.source_path)
            try:
                po_file = polib.pofile(str(path))
            except (OSError, UnicodeDecodeError) as error:
                msg = f"PO file '{path}' could not be loaded for save."
                raise POProcessingInfrastructureError(msg) from error
            _apply_entries_to_polib(po_file, file_data.entries)
            try:
                po_file.save(str(path))
            except OSError as error:
                msg = f"PO file '{path}' could not be saved."
                raise POProcessingInfrastructureError(msg) from error

    @override
    def compile_mo_file(self, file_data: POFileData) -> None:
        """Compile one persisted PO file into its sibling MO artifact.

        Args:
            self:
                Repository implementing the PO catalog persistence contract.
            file_data:
                Persisted PO catalog whose sibling MO file is required.

        Returns:
            None:
                A sibling MO artifact is written when compilation succeeds.

        Raises:
            POProcessingCompilationError:
                Raised when loading or compiling the source catalog fails.
        """
        path = Path(file_data.source_path)
        mo_path = path.with_suffix(".mo")
        try:
            po_file = polib.pofile(str(path))
        except (OSError, UnicodeDecodeError) as error:
            msg = f"PO file '{path}' could not be loaded for compile."
            raise POProcessingCompilationError(msg) from error
        try:
            po_file.save_as_mofile(str(mo_path))
        except OSError as error:
            msg = f"PO file '{path}' could not be compiled to MO '{mo_path}'."
            raise POProcessingCompilationError(msg) from error

    @staticmethod
    def add_entries(
        *,
        files: tuple[POFileData, ...],
        entries: tuple[SourceCatalogEntryDraft, ...],
    ) -> SourceCatalogWriteResult:
        """Append missing source-audit entries without changing existing entries.

        Args:
            files:
                Target PO catalogs selected by the generation service.
            entries:
                Normalized gettext entries requested for insertion.

        Returns:
            SourceCatalogWriteResult:
                Generated, skipped, and written catalog counts.

        Raises:
            POProcessingInfrastructureError:
                Raised when one target catalog cannot be loaded or saved.
        """
        generated_entries = skipped_entries = 0
        written_paths: list[str] = []
        for file_data in files:
            path = Path(file_data.source_path)
            try:
                po_file = polib.pofile(str(path))
            except (OSError, UnicodeDecodeError) as error:
                msg = f"PO file '{path}' could not be loaded for entry generation."
                raise POProcessingInfrastructureError(msg) from error
            file_changed = False
            for entry in entries:
                if _find_polib_entry(po_file, entry) is not None:
                    skipped_entries += 1
                    continue
                po_file.append(
                    _polib_entry_from_draft(entry, nplurals=file_data.nplurals)
                )
                generated_entries += 1
                file_changed = True
            if not file_changed:
                continue
            try:
                po_file.save(str(path))
            except OSError as error:
                msg = f"PO file '{path}' could not be saved after entry generation."
                raise POProcessingInfrastructureError(msg) from error
            written_paths.append(file_data.relative_path)
        return SourceCatalogWriteResult(
            generated_entries=generated_entries,
            skipped_entries=skipped_entries,
            files_written=len(written_paths),
            written_relative_paths=tuple(written_paths),
        )

    def create_catalog(
        self,
        *,
        workspace_root: Path,
        destination: POCatalogDestination,
    ) -> POFileData:
        """Create one explicitly authorized empty PO catalog.

        Args:
            self:
                Repository implementing catalog persistence.
            workspace_root:
                Project workspace receiving the new file.
            destination:
                Validated destination authorizing catalog creation.

        Returns:
            POFileData:
                Parsed domain model for the created catalog.

        Raises:
            POProcessingInfrastructureError:
                Raised when the destination is unsafe or cannot be persisted.
        """
        workspace = workspace_root.resolve()
        path = (workspace / destination.relative_path).resolve()
        if (
            not path.is_relative_to(workspace)
            or path.suffix != ".po"
            or not destination.create_required
        ):
            msg = (
                f"PO catalog destination '{destination.relative_path}' is not "
                "an authorized project-relative creation target."
            )
            raise POProcessingInfrastructureError(msg)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                po_file = polib.POFile()
                po_file.metadata = {
                    "Content-Type": "text/plain; charset=UTF-8",
                    "Language": destination.locale,
                    "Plural-Forms": "nplurals=2; plural=(n != 1);",
                }
                po_file.save(str(path))
        except OSError as error:
            msg = f"PO catalog '{path}' could not be created."
            raise POProcessingInfrastructureError(msg) from error
        for file_data in self.discover_po_files(workspace):
            if file_data.relative_path == destination.relative_path:
                return file_data
        msg = f"Created PO catalog '{path}' could not be rediscovered."
        raise POProcessingInfrastructureError(msg)


def _domain_msgstr_plural_from_polib(entry: polib.POEntry) -> dict[str, str]:
    """Map polib plural translations to domain ``dict[str, str]``.

    Args:
        entry:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        TypeError:
            Raised when this callable hits the corresponding error path.
    """
    raw = cast(object, entry.msgstr_plural)
    if isinstance(raw, dict):
        return {str(key): str(value) for key, value in raw.items()}
    if isinstance(raw, list):
        return {str(index): str(text) for index, text in enumerate(raw)}
    if not raw:
        return {}
    msg = f"Unexpected msgstr_plural type (msgid={entry.msgid!r}): {type(raw).__name__}"
    raise TypeError(msg)


def _find_polib_entry(
    po_file: polib.POFile,
    entry: SourceCatalogEntryDraft,
) -> polib.POEntry | None:
    """Return existing polib entry matching one source-audit draft.

    Args:
        po_file:
            Parsed PO catalog.
        entry:
            Source-audit entry requested for insertion.

    Returns:
        polib.POEntry | None:
            Existing matching entry or ``None``.
    """
    existing = po_file.find(entry.msgid, msgctxt=entry.context or False)
    if existing is None:
        return None
    if (existing.msgid_plural or None) != entry.msgid_plural:
        return None
    return existing


def _polib_entry_from_draft(
    entry: SourceCatalogEntryDraft,
    *,
    nplurals: int,
) -> polib.POEntry:
    """Build untranslated polib entry while preserving gettext identity.

    Args:
        entry:
            Source-audit entry requested for insertion.
        nplurals:
            Number of empty plural forms required by target catalog metadata.

    Returns:
        polib.POEntry:
            New untranslated PO entry.
    """
    if entry.msgid_plural is None:
        return polib.POEntry(
            msgctxt=entry.context,
            msgid=entry.msgid,
            msgstr="",
        )
    return polib.POEntry(
        msgctxt=entry.context,
        msgid=entry.msgid,
        msgid_plural=entry.msgid_plural,
        msgstr_plural=dict.fromkeys(range(nplurals), ""),
    )


def _entry_from_polib(entry: polib.POEntry) -> POEntryData:
    """Handle entry from polib.

    Args:
        entry:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    msgid_plural = entry.msgid_plural or None
    return POEntryData(
        entry_id=POEntryId(
            context=entry.msgctxt,
            msgid=entry.msgid,
            msgid_plural=msgid_plural,
        ),
        msgstr=entry.msgstr,
        msgstr_plural=_domain_msgstr_plural_from_polib(entry),
        is_fuzzy=entry.fuzzy,
    )


def _apply_entries_to_polib(
    po_file: polib.POFile, entries: tuple[POEntryData, ...]
) -> None:
    """Apply entries to polib.

    Args:
        po_file:
            Value supplied to this callable.
        entries:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    updated_entries: dict[POEntryId, POEntryData] = {
        entry.entry_id: entry for entry in entries
    }
    for item in po_file:
        entry_id = POEntryId(
            context=item.msgctxt,
            msgid=item.msgid,
            msgid_plural=item.msgid_plural or None,
        )
        updated_entry = updated_entries.get(entry_id)
        if updated_entry is None:
            continue
        item.msgstr = updated_entry.msgstr
        plural_for_polib = {
            int(key): value for key, value in updated_entry.msgstr_plural.items()
        }
        # Third-party stubs sometimes type ``msgstr_plural`` as ``list[str]``; polib
        # persists plural forms as ``dict[int, str]`` at runtime.
        cast(Any, item).msgstr_plural = plural_for_polib
        item.flags = [flag for flag in item.flags if flag != "fuzzy"]
        if updated_entry.is_fuzzy:
            item.flags.append("fuzzy")


def _locale_from_filename(path: Path) -> str:
    """Return the locale encoded by a PO path.

    Args:
        path:
            PO path using either a suffix layout such as
            ``messages-es_ES.po`` or a gettext layout such as
            ``locale/es/LC_MESSAGES/django.po``.

    Returns:
        Locale code resolved from the LC_MESSAGES parent directory when
        present, otherwise from the filename suffix.
    """
    if path.parent.name == "LC_MESSAGES" and path.parent.parent.name:
        return path.parent.parent.name
    parsed_stem = _parse_catalog_stem(path.stem)
    if parsed_stem is not None:
        return parsed_stem[1]
    return path.stem.split("-")[-1]


def _build_family_key(relative_path: Path, locale: str) -> str:
    """Build a stable family key that groups locale variants together.

    Args:
        relative_path:
            Workspace-relative PO path.
        locale:
            Locale resolved for the PO path.

    Returns:
        Family key with locale-specific filename suffixes or LC_MESSAGES locale
        directories removed.
    """
    if (
        relative_path.parent.name == "LC_MESSAGES"
        and relative_path.parent.parent.name == locale
    ):
        locale_parent = relative_path.parent.parent
        gettext_root = locale_parent.parent
        return str(gettext_root / relative_path.parent.name / relative_path.stem)
    parsed_stem = _parse_catalog_stem(relative_path.stem)
    if parsed_stem is not None and parsed_stem[1] == locale:
        family_stem = parsed_stem[0] or _LOCALE_ONLY_FAMILY_STEM
        return str(relative_path.with_name(family_stem))
    suffix = f"-{locale}"
    family_stem = (
        relative_path.stem[: -len(suffix)]
        if relative_path.stem.endswith(suffix)
        else relative_path.stem
    )
    return str(relative_path.with_name(family_stem))


def _parse_catalog_stem(stem: str) -> tuple[str | None, str] | None:
    """Parse common gettext and WordPress catalog stems.

    Args:
        stem:
            Filename stem without the ``.po`` suffix.

    Returns:
        Parsed ``(domain, locale)`` when the stem is either a bare locale such
        as ``es_ES`` or a text-domain locale suffix such as
        ``shop-checkout-de_DE_formal``. Bare-locale files return ``None`` for
        the domain so callers can assign a stable synthetic family.
    """
    if _LOCALE_PATTERN.fullmatch(stem):
        return (None, stem)
    match = _DOMAIN_LOCALE_STEM_PATTERN.fullmatch(stem)
    if match is None:
        return None
    return (match.group("domain"), match.group("locale"))


def _nplurals_from_po(po_file: polib.POFile) -> int:
    """Handle nplurals from po.

    Args:
        po_file:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    plural_forms = po_file.metadata.get("Plural-Forms", "")
    match = re.search(r"nplurals\s*=\s*(\d+)", plural_forms)
    if match is None:
        return 2
    return int(match.group(1))
