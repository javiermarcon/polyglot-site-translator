"""Unit tests for source-audit PO catalog generation infrastructure."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys

import polib
import pytest

from polyglot_site_translator.domain.po_processing.errors import (
    POProcessingInfrastructureError,
)
from polyglot_site_translator.domain.po_processing.models import POFileData
from polyglot_site_translator.domain.site_registry.models import (
    RegisteredSite,
    SiteProject,
)
from polyglot_site_translator.domain.source_audit.catalog_destinations import (
    POCatalogDestination,
    POCatalogDestinationSource,
)
from polyglot_site_translator.domain.source_audit.models import (
    SourceCatalogEntryDraft,
)
from polyglot_site_translator.infrastructure.po_files import PolibPOCatalogRepository
from polyglot_site_translator.infrastructure.po_generation import (
    DjangoMakeMessagesStrategy,
    FrameworkSourceCatalogGenerationStrategyResolver,
    NoOpSourceCatalogGenerationStrategy,
    _command_output_detail,
    _run_makemessages_command,
)


class RecordingMakeMessagesRunner:
    """Record makemessages commands and optionally raise one subprocess failure.

    Attributes:
        calls:
            Captured command requests.
        failure:
            Optional subprocess error raised for each invocation.
    """

    def __init__(
        self,
        failure: (
            OSError | subprocess.CalledProcessError | subprocess.TimeoutExpired | None
        ) = None,
    ) -> None:
        """Store optional subprocess failure and initialize captured calls.

        Args:
            failure:
                Optional controlled command failure.

        Returns:
            None:
                Mutable test-only call state is initialized.
        """
        self.calls: list[tuple[tuple[str, ...], Path, float]] = []
        self.failure = failure

    def __call__(
        self,
        *,
        command: tuple[str, ...],
        cwd: Path,
        timeout_seconds: float,
    ) -> tuple[str, str]:
        """Record one command and return deterministic captured output.

        Args:
            command:
                Argument-vector command.
            cwd:
                Working directory.
            timeout_seconds:
                Explicit command timeout.

        Returns:
            tuple[str, str]:
                Captured stdout and stderr.

        Raises:
            OSError:
                Raised when configured by the test.
            subprocess.CalledProcessError:
                Raised when configured by the test.
            subprocess.TimeoutExpired:
                Raised when configured by the test.
        """
        self.calls.append((command, cwd, timeout_seconds))
        if self.failure is not None:
            raise self.failure
        return "processing locale\n", ""


class MissingCreatedCatalogRepository(PolibPOCatalogRepository):
    """Hide created catalogs to exercise explicit rediscovery failure.

    Attributes:
        None:
            This repository changes only post-creation discovery behavior.
    """

    @staticmethod
    def discover_po_files(workspace_root: Path) -> tuple[POFileData, ...]:
        """Return no catalogs after explicit creation.

        Args:
            workspace_root:
                Workspace accepted by the persistence contract.

        Returns:
            tuple[POFileData, ...]:
                Empty deterministic catalog tuple.
        """
        return ()


class PrefixedCreatedCatalogRepository(PolibPOCatalogRepository):
    """Expose an unrelated catalog before delegating normal discovery.

    Attributes:
        None:
            This repository changes only post-creation discovery ordering.
    """

    @staticmethod
    def discover_po_files(workspace_root: Path) -> tuple[POFileData, ...]:
        """Return one unrelated catalog before the created destination.

        Args:
            workspace_root:
                Workspace accepted by the persistence contract.

        Returns:
            tuple[POFileData, ...]:
                Unrelated catalog followed by normal filesystem discovery.
        """
        unrelated = POFileData(
            source_path=str(workspace_root / "existing.po"),
            relative_path="existing.po",
            family_key="existing",
            locale="es",
            nplurals=2,
            entries=(),
        )
        discovered = PolibPOCatalogRepository().discover_po_files(workspace_root)
        return (unrelated, *discovered)


def test_repository_adds_missing_entries_without_overwriting_existing_translation(
    tmp_path: Path,
) -> None:
    """Verify shared PO generation appends entries and preserves metadata.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate persisted catalog contents.
    """
    po_path = _write_po(tmp_path / "locale" / "es" / "LC_MESSAGES" / "messages.po")
    repository = PolibPOCatalogRepository()
    files = repository.discover_po_files(tmp_path)

    result = repository.add_entries(
        files=files,
        entries=(
            SourceCatalogEntryDraft(msgid="Existing"),
            SourceCatalogEntryDraft(msgid="New title"),
            SourceCatalogEntryDraft(
                msgid="One item",
                msgid_plural="Many items",
                context="cart",
            ),
        ),
    )

    catalog = polib.pofile(str(po_path))
    assert result.generated_entries == 2
    assert result.skipped_entries == 1
    assert result.files_written == 1
    existing = catalog.find("Existing")
    generated = catalog.find("New title")
    plural = catalog.find("One item", msgctxt="cart")
    assert existing is not None
    assert generated is not None
    assert plural is not None
    assert existing.msgstr == "Existente"
    assert generated.msgstr == ""
    assert plural.msgid_plural == "Many items"
    assert plural.msgstr_plural == {0: "", 1: ""}
    assert catalog.metadata["Language"] == "es"


def test_repository_skips_catalog_save_when_all_entries_exist(tmp_path: Path) -> None:
    """Verify duplicate-only generation leaves the PO file unchanged.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate duplicate reporting and no persistence.
    """
    po_path = _write_po(tmp_path / "locale" / "es" / "LC_MESSAGES" / "messages.po")
    repository = PolibPOCatalogRepository()
    before = po_path.read_text(encoding="utf-8")

    result = repository.add_entries(
        files=repository.discover_po_files(tmp_path),
        entries=(SourceCatalogEntryDraft(msgid="Existing"),),
    )

    assert result.generated_entries == 0
    assert result.skipped_entries == 1
    assert result.files_written == 0
    assert po_path.read_text(encoding="utf-8") == before


def test_repository_adds_plural_when_existing_singular_has_same_identity(
    tmp_path: Path,
) -> None:
    """Verify singular and plural catalog entries are treated as distinct drafts.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate plural-aware duplicate detection.
    """
    po_path = _write_po(tmp_path / "locale" / "es" / "LC_MESSAGES" / "messages.po")
    repository = PolibPOCatalogRepository()

    result = repository.add_entries(
        files=repository.discover_po_files(tmp_path),
        entries=(
            SourceCatalogEntryDraft(
                msgid="Existing",
                msgid_plural="Existing plural",
            ),
        ),
    )

    matching_entries = [
        entry for entry in polib.pofile(str(po_path)) if entry.msgid == "Existing"
    ]
    assert result.generated_entries == 1
    assert result.skipped_entries == 0
    assert len(matching_entries) == 2
    assert matching_entries[1].msgid_plural == "Existing plural"


def test_repository_reports_entry_generation_load_failure(tmp_path: Path) -> None:
    """Verify malformed target catalogs surface controlled load errors.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate infrastructure error wrapping.

    """
    po_path = tmp_path / "broken.po"
    po_path.write_bytes(b"\xff")
    file_data = _po_file_data(po_path)

    with pytest.raises(
        POProcessingInfrastructureError,
        match=r"could not be loaded for entry generation",
    ):
        PolibPOCatalogRepository.add_entries(
            files=(file_data,),
            entries=(SourceCatalogEntryDraft(msgid="New title"),),
        )


def test_repository_reports_entry_generation_save_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify PO save failures surface controlled generation errors.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.
        monkeypatch:
            Pytest fixture replacing the final polib save call.

    Returns:
        None:
            Assertions validate infrastructure error wrapping.

    Raises:
        OSError:
            Raised by the nested save replacement before repository wrapping.
    """
    _write_po(tmp_path / "locale" / "es" / "LC_MESSAGES" / "messages.po")
    repository = PolibPOCatalogRepository()

    def failing_save(self: polib.POFile, fpath: str | None = None) -> None:
        """Raise deterministic save failure.

        Args:
            self:
                Parsed catalog receiving the save request.
            fpath:
                Optional destination path accepted by polib.

        Returns:
            None:
                This helper never returns.

        Raises:
            OSError:
                Always raised to exercise repository wrapping.
        """
        msg = f"save failed for {fpath or self.fpath}"
        raise OSError(msg)

    monkeypatch.setattr(polib.POFile, "save", failing_save)

    with pytest.raises(
        POProcessingInfrastructureError,
        match=r"could not be saved after entry generation",
    ):
        repository.add_entries(
            files=repository.discover_po_files(tmp_path),
            entries=(SourceCatalogEntryDraft(msgid="New title"),),
        )


def test_repository_creates_explicit_catalog_and_reuses_existing_file(
    tmp_path: Path,
) -> None:
    """Create one authorized catalog and reuse it on repeat materialization.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate metadata persistence and idempotent reuse.
    """
    repository = PolibPOCatalogRepository()
    destination = _catalog_destination("locale/es/LC_MESSAGES/messages.po")

    created = repository.create_catalog(
        workspace_root=tmp_path,
        destination=destination,
    )
    reused = repository.create_catalog(
        workspace_root=tmp_path,
        destination=destination,
    )

    assert created.relative_path == destination.relative_path
    assert reused == created
    assert polib.pofile(created.source_path).metadata["Language"] == "es"


def test_repository_rejects_unauthorized_catalog_creation(tmp_path: Path) -> None:
    """Reject a catalog destination that does not authorize creation.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate the repository-side safety gate.
    """
    destination = _catalog_destination("locale/es/messages.po", create=False)

    with pytest.raises(POProcessingInfrastructureError, match="not an authorized"):
        PolibPOCatalogRepository().create_catalog(
            workspace_root=tmp_path,
            destination=destination,
        )


def test_repository_reports_catalog_creation_os_error(tmp_path: Path) -> None:
    """Report filesystem failures while creating an authorized catalog.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate controlled infrastructure failure mapping.
    """
    (tmp_path / "blocked").write_text("file", encoding="utf-8")

    with pytest.raises(POProcessingInfrastructureError, match="could not be created"):
        PolibPOCatalogRepository().create_catalog(
            workspace_root=tmp_path,
            destination=_catalog_destination("blocked/messages.po"),
        )


def test_repository_reports_missing_created_catalog(tmp_path: Path) -> None:
    """Report a created catalog that cannot be rediscovered.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate explicit post-write verification.
    """
    with pytest.raises(POProcessingInfrastructureError, match="rediscovered"):
        MissingCreatedCatalogRepository().create_catalog(
            workspace_root=tmp_path,
            destination=_catalog_destination("locale/es/messages.po"),
        )


def test_repository_skips_unrelated_catalog_during_created_catalog_rediscovery(
    tmp_path: Path,
) -> None:
    """Skip unrelated discovery results before returning the created catalog.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate bounded iteration across discovery results.
    """
    destination = _catalog_destination("locale/es/messages.po")

    created = PrefixedCreatedCatalogRepository().create_catalog(
        workspace_root=tmp_path,
        destination=destination,
    )

    assert created.relative_path == destination.relative_path


def test_django_makemessages_runs_once_per_locale_with_domain(tmp_path: Path) -> None:
    """Verify Django strategy builds bounded locale and domain commands.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate subprocess requests and results.
    """
    manage_py = tmp_path / "manage.py"
    manage_py.write_text("print('manage')\n", encoding="utf-8")
    runner = RecordingMakeMessagesRunner()
    strategy = DjangoMakeMessagesStrategy(command_runner=runner)

    results = strategy.prepare_catalogs(
        site=_build_site(tmp_path, framework_type="django"),
        locales=("es", "pt_BR"),
        dry_run=False,
    )

    assert len(results) == 2
    assert all(result.succeeded for result in results)
    assert runner.calls[0][0][-5:] == (
        "makemessages",
        "-l",
        "es",
        "--domain",
        "django",
    )
    assert runner.calls[1][1] == tmp_path
    assert runner.calls[1][2] > 0


def test_django_makemessages_dry_run_does_not_execute_command(tmp_path: Path) -> None:
    """Verify Django strategy skips subprocess execution during dry-run.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate dry-run isolation.
    """
    (tmp_path / "manage.py").write_text("print('manage')\n", encoding="utf-8")
    runner = RecordingMakeMessagesRunner()
    strategy = DjangoMakeMessagesStrategy(command_runner=runner)

    results = strategy.prepare_catalogs(
        site=_build_site(tmp_path, framework_type="django"),
        locales=("es",),
        dry_run=True,
    )

    assert results == ()
    assert runner.calls == []


@pytest.mark.parametrize(
    "failure",
    [
        subprocess.CalledProcessError(
            1,
            ("python", "manage.py"),
            stderr="django unavailable\n",
        ),
        subprocess.TimeoutExpired(("python", "manage.py"), timeout=1.0),
        OSError("cannot execute manage.py"),
    ],
)
def test_django_makemessages_reports_controlled_failures(
    tmp_path: Path,
    failure: OSError | subprocess.CalledProcessError | subprocess.TimeoutExpired,
) -> None:
    """Verify Django makemessages failures are returned instead of raised.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.
        failure:
            Concrete subprocess failure raised by the runner.

    Returns:
        None:
            Assertions validate structured failure results.
    """
    (tmp_path / "manage.py").write_text("print('manage')\n", encoding="utf-8")
    strategy = DjangoMakeMessagesStrategy(
        command_runner=RecordingMakeMessagesRunner(failure=failure)
    )

    results = strategy.prepare_catalogs(
        site=_build_site(tmp_path, framework_type="django"),
        locales=("es",),
        dry_run=False,
    )

    assert len(results) == 1
    assert results[0].succeeded is False
    assert results[0].detail


def test_generation_resolver_uses_noop_for_non_django_frameworks() -> None:
    """Verify WordPress and Flask do not execute Django makemessages.

    Returns:
        None:
            Assertions validate framework isolation.
    """
    resolver = FrameworkSourceCatalogGenerationStrategyResolver()

    assert isinstance(
        resolver.resolve("wordpress"),
        NoOpSourceCatalogGenerationStrategy,
    )
    assert isinstance(resolver.resolve("flask"), NoOpSourceCatalogGenerationStrategy)


def test_noop_generation_strategy_returns_no_commands(tmp_path: Path) -> None:
    """Verify shared PO insertion strategy executes no framework command.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate the empty observable result.
    """
    result = NoOpSourceCatalogGenerationStrategy.prepare_catalogs(
        site=_build_site(tmp_path, framework_type="wordpress"),
        locales=("es",),
        dry_run=False,
    )

    assert result == ()


def test_django_makemessages_reports_missing_manage_py(tmp_path: Path) -> None:
    """Verify Django strategy reports a missing management script.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate the controlled missing-script result.
    """
    result = DjangoMakeMessagesStrategy().prepare_catalogs(
        site=_build_site(tmp_path, framework_type="django"),
        locales=("es",),
        dry_run=False,
    )

    assert len(result) == 1
    assert result[0].succeeded is False
    assert "manage.py not found" in result[0].detail


def test_django_generation_resolver_selects_makemessages_strategy() -> None:
    """Verify Django framework resolution selects its dedicated strategy.

    Returns:
        None:
            Assertions validate framework-specific strategy selection.
    """
    resolver = FrameworkSourceCatalogGenerationStrategyResolver()

    assert isinstance(resolver.resolve(" Django "), DjangoMakeMessagesStrategy)


def test_makemessages_runner_executes_argument_vector_in_project_directory(
    tmp_path: Path,
) -> None:
    """Verify the default runner executes a bounded argument-list subprocess.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions validate captured subprocess output.
    """
    stdout, stderr = _run_makemessages_command(
        command=(sys.executable, "-c", "print('runner output')"),
        cwd=tmp_path,
        timeout_seconds=1.0,
    )

    assert stdout.strip() == "runner output"
    assert stderr == ""


@pytest.mark.parametrize(
    ("stdout", "stderr", "expected"),
    [
        ("ignored\n", "warning line\n", "stderr=warning line"),
        ("", "", "makemessages completed successfully."),
    ],
)
def test_command_output_detail_prefers_stderr_and_handles_empty_output(
    stdout: str,
    stderr: str,
    expected: str,
) -> None:
    """Verify controlled command summaries cover stderr and empty output.

    Args:
        stdout:
            Captured standard output fixture.
        stderr:
            Captured standard error fixture.
        expected:
            Expected controlled summary.

    Returns:
        None:
            Assertions validate summary precedence.
    """
    assert _command_output_detail(stdout=stdout, stderr=stderr) == expected


def _write_po(path: Path) -> Path:
    """Write one catalog fixture containing an existing translation.

    Args:
        path:
            Catalog path to create.

    Returns:
        Path:
            Written catalog path.
    """
    path.parent.mkdir(parents=True)
    catalog = polib.POFile()
    catalog.metadata = {"Language": "es", "Plural-Forms": "nplurals=2; plural=n != 1;"}
    catalog.append(polib.POEntry(msgid="Existing", msgstr="Existente"))
    catalog.save(str(path))
    return path


def _po_file_data(path: Path) -> POFileData:
    """Build minimal target catalog domain data for repository error tests.

    Args:
        path:
            Target catalog path.

    Returns:
        POFileData:
            Minimal domain fixture accepted by shared insertion.
    """
    return POFileData(
        source_path=str(path),
        relative_path=path.name,
        locale="es",
        family_key="messages",
        nplurals=2,
        entries=(),
    )


def _catalog_destination(
    relative_path: str,
    *,
    create: bool = True,
) -> POCatalogDestination:
    """Build one explicit catalog destination fixture.

    Args:
        relative_path:
            Project-relative PO destination.
        create:
            Whether creation is authorized.

    Returns:
        POCatalogDestination:
            Typed destination accepted by repository tests.
    """
    return POCatalogDestination(
        locale="es",
        domain="messages",
        layout="test",
        relative_path=relative_path,
        source=POCatalogDestinationSource.PROJECT_OVERRIDE,
        create_required=create,
    )


def _build_site(tmp_path: Path, *, framework_type: str) -> RegisteredSite:
    """Build one registered-site fixture for generation strategy tests.

    Args:
        tmp_path:
            Temporary workspace path.
        framework_type:
            Persisted framework type.

    Returns:
        RegisteredSite:
            Site fixture pointing at ``tmp_path``.
    """
    return RegisteredSite(
        project=SiteProject(
            id="site-1",
            name="Site",
            framework_type=framework_type,
            local_path=str(tmp_path),
            default_locale="es",
            is_active=True,
        ),
        remote_connection=None,
    )
