"""BDD steps for PO processing workflows."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import shelve
from subprocess import CalledProcessError
import tempfile
from typing import Protocol, TypeVar, cast

import behave as behave_module  # type: ignore[import-untyped]
import polib

from polyglot_site_translator.domain.framework_detection.models import (
    FrameworkDetectionResult,
)
from polyglot_site_translator.domain.po_processing.contracts import (
    POCatalogRepository,
    POCompilationStrategy,
)
from polyglot_site_translator.domain.po_processing.errors import (
    POProcessingCompilationError,
    POProcessingTranslationError,
)
from polyglot_site_translator.domain.po_processing.models import (
    POCompilationFailure,
    POFileData,
    POProcessingProgress,
)
from polyglot_site_translator.domain.remote_connections.models import (
    RemoteConnectionTestResult,
)
from polyglot_site_translator.domain.site_registry.errors import (
    SiteRegistryNotFoundError,
)
from polyglot_site_translator.domain.site_registry.models import (
    RegisteredSite,
    SiteProject,
)
from polyglot_site_translator.domain.sync.models import (
    SyncDirection,
    SyncProgressEvent,
    SyncResult,
    SyncSummary,
)
from polyglot_site_translator.infrastructure.po_compilation import (
    DjangoCompileMessagesStrategy,
)
from polyglot_site_translator.infrastructure.po_files import PolibPOCatalogRepository
from polyglot_site_translator.presentation.site_registry_services import (
    SiteRegistryPresentationWorkflowService,
)
from polyglot_site_translator.presentation.view_models import (
    TranslationOptionsViewModel,
    TranslationWorkflowRequestViewModel,
)
from polyglot_site_translator.services.po_processing import POProcessingService

StepFunction = TypeVar("StepFunction", bound=Callable[..., object])
_TWO_FAMILIES = 2
_FOUR_FAMILIES = 4

given = cast(
    Callable[[str], Callable[[StepFunction], StepFunction]], behave_module.given
)
when = cast(Callable[[str], Callable[[StepFunction], StepFunction]], behave_module.when)
then = cast(Callable[[str], Callable[[StepFunction], StepFunction]], behave_module.then)


class _BehavePOContext(Protocol):
    """BDD helper for BehavePOContext.

    Attributes:
        workflow_service:
            Documented attribute exposed by this type.
        po_result_status:
            Documented attribute exposed by this type.
        po_result_families:
            Documented attribute exposed by this type.
        po_result_summary:
            Documented attribute exposed by this type.
        processed_po_text:
            Documented attribute exposed by this type.
        compiled_mo_paths:
            Documented attribute exposed by this type.
        po_progress_events:
            Documented attribute exposed by this type.
        temp_dir:
            Documented attribute exposed by this type.
        site_id:
            Documented attribute exposed by this type.
        site:
            Documented attribute exposed by this type.
        mo_compilation_frameworks:
            Documented attribute exposed by this type.
        compilemessages_attempts:
            Documented attribute exposed by this type.
    """

    workflow_service: SiteRegistryPresentationWorkflowService
    po_result_status: str
    po_result_families: int
    po_result_summary: str
    processed_po_text: str
    compiled_mo_paths: tuple[Path, ...]
    po_progress_events: list[POProcessingProgress]
    temp_dir: tempfile.TemporaryDirectory[str]
    site_id: str
    site: RegisteredSite
    mo_compilation_frameworks: list[str]
    compilemessages_attempts: list[tuple[str, ...]]


class _InMemorySiteWorkflowService:
    """BDD helper for InMemorySiteWorkflowService.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def __init__(self, site: RegisteredSite) -> None:
        """Initialize the test helper state.

        Args:
            self:
                Value supplied to this callable.
            site:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._site = site

    def get_site(self, site_id: str) -> RegisteredSite:
        """Handle get site.

        Args:
            self:
                Value supplied to this callable.
            site_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            SiteRegistryNotFoundError:
                Raised when this callable hits the corresponding error path.
        """
        if site_id != self._site.id:
            msg = f"Unknown site id: {site_id}"
            raise SiteRegistryNotFoundError(msg)
        return self._site

    @staticmethod
    def detect_framework(project_path: str) -> FrameworkDetectionResult:
        """Handle detect framework.

        Args:
            project_path:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return FrameworkDetectionResult.unmatched(
            project_path=project_path,
            warnings=["Framework detection not required for PO workflow BDD."],
        )

    @staticmethod
    def test_remote_connection(registration: object) -> RemoteConnectionTestResult:
        """Verify remote connection.

        Args:
            registration:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return RemoteConnectionTestResult(
            success=True,
            connection_type="none",
            host="",
            port=0,
            message="Remote connection test is not required for this BDD flow.",
            error_code=None,
        )


class _SyncStub:
    """BDD helper for SyncStub.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    @staticmethod
    def sync_remote_to_local(
        site: RegisteredSite,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
    ) -> SyncResult:
        """Handle sync remote to local.

        Args:
            site:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return SyncResult(
            direction=SyncDirection.REMOTE_TO_LOCAL,
            success=True,
            project_id=site.id,
            connection_type=None,
            local_path=site.local_path,
            summary=SyncSummary(
                files_discovered=0,
                files_downloaded=0,
                directories_created=0,
                bytes_downloaded=0,
            ),
            error=None,
        )

    @staticmethod
    def sync_local_to_remote(
        site: RegisteredSite,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
    ) -> SyncResult:
        """Handle sync local to remote.

        Args:
            site:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return SyncResult(
            direction=SyncDirection.LOCAL_TO_REMOTE,
            success=True,
            project_id=site.id,
            connection_type=None,
            local_path=site.local_path,
            summary=SyncSummary(
                files_discovered=0,
                files_downloaded=0,
                directories_created=0,
                bytes_downloaded=0,
                files_uploaded=0,
                bytes_uploaded=0,
            ),
            error=None,
        )


class _BehaveTranslationProvider:
    """BDD helper for BehaveTranslationProvider.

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
        """
        translations = {
            ("es_ES", "Save"): "Guardar",
            ("es_AR", "Save"): "Guardar",
            ("es", "Save"): "Guardar",
            ("es", "previous"): "anterior",
            ("es", "next"): "siguiente",
            ("es_ES", "Cart"): "Carrito",
            ("es_ES", "Previous"): "Anterior",
            ("es_ES", "Title"): "Titulo",
            ("es_ES", "Price"): "Precio",
        }
        return translations[(target_locale, text)]


class _BehavePartiallyFailingTranslationProvider:
    """BDD helper for BehavePartiallyFailingTranslationProvider.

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
        if text == "Broken":
            msg = f"provider exploded for {target_locale}:{text}"
            raise POProcessingTranslationError(msg)
        translations = {
            ("es_ES", "Save"): "Guardar",
        }
        return translations[(target_locale, text)]


class _CompileFailingRepository:
    """BDD helper for CompileFailingRepository.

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
        self._repository = PolibPOCatalogRepository()

    def discover_po_files(self, workspace_root: Path) -> tuple[POFileData, ...]:
        """Handle discover po files.

        Args:
            self:
                Value supplied to this callable.
            workspace_root:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return self._repository.discover_po_files(workspace_root)

    def save_po_files(self, files: tuple[POFileData, ...]) -> None:
        """Handle save po files.

        Args:
            self:
                Value supplied to this callable.
            files:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        self._repository.save_po_files(files)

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
        if file_data.locale == "es_ES":
            msg = (
                f"PO file '{file_data.source_path}' could not be compiled "
                "in the BDD stub."
            )
            raise POProcessingCompilationError(msg)
        self._repository.compile_mo_file(file_data)


class _RecordingDjangoMOCompilationStrategy:
    """BDD helper that records framework-specific MO compilation usage.

    Attributes:
        frameworks:
            Mutable test-only list that records processed framework types.
    """

    def __init__(self, frameworks: list[str]) -> None:
        """Store the shared recording list for this BDD scenario.

        Args:
            self:
                Value supplied to this callable.
            frameworks:
                List where strategy invocations are recorded.

        Returns:
            None.
        """
        self.frameworks = frameworks

    def compile_mo_files(
        self,
        *,
        site: RegisteredSite,
        files: tuple[POFileData, ...],
        fallback_repository: POCatalogRepository,
    ) -> tuple[int, list[POCompilationFailure]]:
        """Record Django strategy selection and delegate to the fallback compiler.

        Args:
            self:
                Value supplied to this callable.
            site:
                Site being processed.
            files:
                Selected PO files to compile.
            fallback_repository:
                Shared compiler used to create the actual MO files.

        Returns:
            Tuple with compiled-file count and failures.
        """
        self.frameworks.append(site.framework_type)
        compiled = 0
        failures: list[POCompilationFailure] = []
        for file_data in files:
            try:
                fallback_repository.compile_mo_file(file_data)
            except POProcessingCompilationError as error:
                failures.append(
                    POCompilationFailure(
                        relative_path=file_data.relative_path,
                        locale=file_data.locale,
                        mo_path=str(Path(file_data.relative_path).with_suffix(".mo")),
                        error_message=str(error),
                    )
                )
                continue
            compiled += 1
        return compiled, failures


class _RecordingMOCompilationStrategyResolver:
    """BDD helper that resolves a recording strategy for Django projects.

    Attributes:
        _django_strategy:
            Recording strategy returned for the Django framework.
    """

    def __init__(self, frameworks: list[str]) -> None:
        """Initialize the resolver with the scenario recording list.

        Args:
            self:
                Value supplied to this callable.
            frameworks:
                List where strategy invocations are recorded.

        Returns:
            None.
        """
        self._django_strategy = _RecordingDjangoMOCompilationStrategy(frameworks)

    def resolve(self, framework_type: str) -> POCompilationStrategy:
        """Resolve a strategy for the BDD workflow.

        Args:
            self:
                Value supplied to this callable.
            framework_type:
                Framework type requested by the service.

        Returns:
            Recording strategy for Django projects.

        Raises:
            AssertionError:
                Raised when a non-Django framework is unexpectedly requested.
        """
        if framework_type != "django":
            raise AssertionError
        return self._django_strategy


class _FailingCompileMessagesRunner:
    """BDD helper that records and fails Django compilemessages execution.

    Attributes:
        attempts:
            Mutable test-only list that records attempted commands.
    """

    def __init__(self, attempts: list[tuple[str, ...]]) -> None:
        """Store the shared attempts list for one BDD scenario.

        Args:
            self:
                Value supplied to this callable.
            attempts:
                List where attempted commands are recorded.

        Returns:
            None.
        """
        self.attempts = attempts

    def __call__(
        self,
        *,
        command: tuple[str, ...],
        cwd: Path,
        timeout_seconds: float,
    ) -> None:
        """Record the attempted command and raise a concrete process failure.

        Args:
            self:
                Value supplied to this callable.
            command:
                Command requested by the Django compilation strategy.
            cwd:
                Working directory requested for command execution.
            timeout_seconds:
                Bounded timeout requested for command execution.

        Returns:
            None.

        Raises:
            CalledProcessError:
                Always raised to force fallback behavior in the BDD scenario.
        """
        self.attempts.append(command)
        raise CalledProcessError(returncode=1, cmd=command)


class _FailingCompileMessagesResolver:
    """BDD helper that resolves the real Django strategy with a failing runner.

    Attributes:
        _django_strategy:
            Django strategy configured with a deterministic failing runner.
    """

    def __init__(self, attempts: list[tuple[str, ...]]) -> None:
        """Build the Django strategy used by fallback BDD scenarios.

        Args:
            self:
                Value supplied to this callable.
            attempts:
                List where attempted commands are recorded.

        Returns:
            None.
        """
        self._django_strategy = DjangoCompileMessagesStrategy(
            command_runner=_FailingCompileMessagesRunner(attempts)
        )

    def resolve(self, framework_type: str) -> POCompilationStrategy:
        """Resolve the Django strategy for fallback BDD scenarios.

        Args:
            self:
                Value supplied to this callable.
            framework_type:
                Framework type requested by the service.

        Returns:
            Real Django strategy configured with a failing command runner.

        Raises:
            AssertionError:
                Raised when a non-Django framework is unexpectedly requested.
        """
        if framework_type != "django":
            raise AssertionError
        return self._django_strategy


def _seed_translation_cache(
    workspace: Path, *, text: str, translated_text: str
) -> None:
    """Handle seed translation cache.

    Args:
        workspace:
            Value supplied to this callable.
        text:
            Value supplied to this callable.
        translated_text:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    cache_path = workspace / ".po_translation_cache"
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with shelve.open(str(cache_path), writeback=False) as cache:
        cache[f"es\x1f{text}"] = translated_text


def _context(context: object) -> _BehavePOContext:
    """Handle context.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return cast(_BehavePOContext, context)


@given("a site project with PO locale variants in the local workspace")
def step_given_site_with_variants(context: object) -> None:
    """Run the BDD step for given site with variants.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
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
    site = _build_site(workspace)
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(),
    )


@given("a site project with untranslated PO locale variants in the local workspace")
def step_given_site_with_untranslated_variants(context: object) -> None:
    """Run the BDD step for given site with untranslated variants.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "")])
    _write_po(locale_dir / "messages-es_AR.po", [("Save", "")])
    site = _build_site(workspace)
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(
            translation_provider=_BehaveTranslationProvider()
        ),
    )


@given(
    "a site project with untranslated PO locale variants and MO compilation disabled"
)
def step_given_site_with_untranslated_variants_and_disabled_mo(context: object) -> None:
    """Run the BDD step for given site with untranslated variants and disabled mo.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "")])
    _write_po(locale_dir / "messages-es_AR.po", [("Save", "")])
    site = _build_site(workspace, modes={"compile_mo": False})
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(
            translation_provider=_BehaveTranslationProvider()
        ),
    )


@given(
    "a site project with untranslated PO locale variants and external "
    "translator disabled"
)
def step_given_site_with_untranslated_variants_and_disabled_external_translator(
    context: object,
) -> None:
    """Run the BDD step for given site with untranslated variants and disabled.

    external….

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "")])
    _write_po(locale_dir / "messages-es_AR.po", [("Save", "")])
    site = _build_site(workspace, modes={"use_external_translator": False})
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(
            translation_provider=_BehaveTranslationProvider()
        ),
    )


@given("a site project with untranslated PO locale variants and dry-run enabled")
def step_given_site_with_untranslated_variants_and_dry_run(context: object) -> None:
    """Run the BDD step for given site with untranslated variants and dry run.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "")])
    _write_po(locale_dir / "messages-es_AR.po", [("Save", "")])
    site = _build_site(workspace, modes={"dry_run": True})
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(
            translation_provider=_BehaveTranslationProvider()
        ),
    )


@given("a site project with untranslated PO locale variants and stats-only enabled")
def step_given_site_with_untranslated_variants_and_stats_only(context: object) -> None:
    """Run the BDD step for given site with untranslated variants and stats only.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "")])
    _write_po(locale_dir / "messages-es_AR.po", [("Save", "")])
    site = _build_site(workspace, modes={"stats_only": True})
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(
            translation_provider=_BehaveTranslationProvider()
        ),
    )


@given("a site project with fuzzy and non-fuzzy untranslated PO entries")
def step_given_site_with_fuzzy_and_non_fuzzy_entries(context: object) -> None:
    """Run the BDD step for given site with fuzzy and non fuzzy entries.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    po_file = polib.POFile()
    po_file.metadata = {"Language": "es_ES"}
    po_file.append(polib.POEntry(msgid="Save", msgstr="", flags=["fuzzy"]))
    po_file.append(polib.POEntry(msgid="Title", msgstr=""))
    po_file.save(str(locale_dir / "messages-es_ES.po"))
    site = _build_site(workspace, modes={"only_fuzzy": True})
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(
            translation_provider=_BehaveTranslationProvider()
        ),
    )


@given(
    "a site project with untranslated PO locale variants and a preseeded "
    "translation cache"
)
def step_given_site_with_untranslated_variants_and_cache(context: object) -> None:
    """Run the BDD step for given site with untranslated variants and cache.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Save", "")])
    _write_po(locale_dir / "messages-es_AR.po", [("Save", "")])
    _seed_translation_cache(workspace, text="Save", translated_text="Guardar")
    site = _build_site(workspace)
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(
            translation_provider=_BehaveTranslationProvider()
        ),
    )


@given("a site project with inconsistent translated PO locale variants")
def step_given_site_with_inconsistent_translated_variants(context: object) -> None:
    """Run the BDD step for given site with inconsistent translated variants.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po(locale_dir / "messages-es_AR.po", [("Hello", "Che hola")])
    site = _build_site(workspace, modes={"report_inconsistencies": True})
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(),
    )


@given("a site project with reusable translations across locale families")
def step_given_site_with_reusable_translations_across_families(context: object) -> None:
    """Run the BDD step for given site with reusable translations across families.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
    first_dir = workspace / "plugin_a"
    second_dir = workspace / "plugin_b"
    first_dir.mkdir(parents=True, exist_ok=True)
    second_dir.mkdir(parents=True, exist_ok=True)
    _write_po(first_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po(first_dir / "messages-es_AR.po", [("Hello", "")])
    _write_po(second_dir / "checkout-es_ES.po", [("Hello", "")])
    _write_po(second_dir / "checkout-es_AR.po", [("Hello", "")])
    site = _build_site(workspace)
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(),
    )


@given("a site project with several untranslated entries in one PO file")
def step_given_site_with_multiple_untranslated_entries(context: object) -> None:
    """Run the BDD step for given site with multiple untranslated entries.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(
        locale_dir / "messages-es_ES.po",
        [("Save", ""), ("Title", ""), ("Price", "")],
    )
    site = _build_site(workspace)
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(
            translation_provider=_BehaveTranslationProvider()
        ),
    )


@given("a site project without PO locale variants in the local workspace")
def step_given_site_without_variants(context: object) -> None:
    """Run the BDD step for given site without variants.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
    site = _build_site(workspace)
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(),
    )


@given("a site project with Portuguese PO locale variants in the local workspace")
def step_given_site_with_portuguese_variants(context: object) -> None:
    """Run the BDD step for given site with portuguese variants.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(
        locale_dir / "messages-pt_BR.po",
        [
            ("Hello", "Ola"),
        ],
    )
    _write_po(
        locale_dir / "messages-pt_PT.po",
        [
            ("Hello", ""),
        ],
    )
    site = _build_site(workspace)
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(),
    )


@given("a site project with one failing PO entry and one translatable entry")
def step_given_site_with_partial_translation_failure(context: object) -> None:
    """Run the BDD step for given site with partial translation failure.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Broken", ""), ("Save", "")])
    site = _build_site(workspace)
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(
            translation_provider=_BehavePartiallyFailingTranslationProvider()
        ),
    )


@given(
    "a site project with one MO compilation failure and one compilable locale variant"
)
def step_given_site_with_partial_mo_compilation_failure(context: object) -> None:
    """Run the BDD step for given site with partial mo compilation failure.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po(locale_dir / "messages-es_AR.po", [("Hello", "Hola")])
    site = _build_site(workspace)
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(
            repository=_CompileFailingRepository()
        ),
    )


@given("a Django site project with PO locale variants in the local workspace")
def step_given_django_site_with_po_variants(context: object) -> None:
    """Run the BDD step for a Django project with PO locale variants.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        None.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    typed.mo_compilation_frameworks = []
    workspace = Path(typed.temp_dir.name)
    (workspace / "manage.py").write_text("print('manage')\n", encoding="utf-8")
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po(locale_dir / "messages-es_AR.po", [("Hello", "")])
    site = _build_site(workspace, framework_type="django")
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(
            mo_compilation_strategy_resolver=(
                _RecordingMOCompilationStrategyResolver(typed.mo_compilation_frameworks)
            )
        ),
    )


@given("a Django package with LC_MESSAGES PO entries in the local workspace")
def step_given_django_lc_messages_catalog(context: object) -> None:
    """Run the BDD step for a Django LC_MESSAGES package catalog.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        None.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
    (workspace / "manage.py").write_text("print('manage')\n", encoding="utf-8")
    locale_dir = workspace / "django_tables2" / "locale" / "es" / "LC_MESSAGES"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "django.po", [("previous", ""), ("next", "")])
    site = _build_site(workspace, framework_type="django", default_locale="es")
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(
            translation_provider=_BehaveTranslationProvider()
        ),
    )


@given("a site project with common framework PO catalog layouts")
def step_given_common_framework_po_catalog_layouts(context: object) -> None:
    """Run the BDD step for common Django, Flask, and WordPress catalogs.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        None.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    workspace = Path(typed.temp_dir.name)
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
    site = _build_site(workspace, default_locale="es,es_ES")
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(
            translation_provider=_BehaveTranslationProvider()
        ),
    )


@given("a Django site project with failing compilemessages and PO locale variants")
def step_given_django_site_with_failing_compilemessages(
    context: object,
) -> None:
    """Run the BDD step for Django compilemessages fallback.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        None.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    typed.compilemessages_attempts = []
    workspace = Path(typed.temp_dir.name)
    (workspace / "manage.py").write_text("print('manage')\n", encoding="utf-8")
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po(locale_dir / "messages-es_AR.po", [("Hello", "")])
    site = _build_site(workspace, framework_type="django")
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(
            mo_compilation_strategy_resolver=(
                _FailingCompileMessagesResolver(typed.compilemessages_attempts)
            )
        ),
    )


@given(
    "a Django site project with failing compilemessages and one fallback MO "
    "compilation failure"
)
def step_given_django_site_with_failing_compilemessages_and_fallback(
    context: object,
) -> None:
    """Run the BDD step for Django fallback failure reporting.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        None.
    """
    typed = _context(context)
    typed.temp_dir = tempfile.TemporaryDirectory()
    typed.compilemessages_attempts = []
    workspace = Path(typed.temp_dir.name)
    (workspace / "manage.py").write_text("print('manage')\n", encoding="utf-8")
    locale_dir = workspace / "locale"
    locale_dir.mkdir(parents=True, exist_ok=True)
    _write_po(locale_dir / "messages-es_ES.po", [("Hello", "Hola")])
    _write_po(locale_dir / "messages-es_AR.po", [("Hello", "Hola")])
    site = _build_site(workspace, framework_type="django")
    typed.site = site
    typed.site_id = site.id
    typed.workflow_service = SiteRegistryPresentationWorkflowService(
        service=_InMemorySiteWorkflowService(site),
        project_sync_service=_SyncStub(),
        po_processing_service=POProcessingService(
            repository=_CompileFailingRepository(),
            mo_compilation_strategy_resolver=(
                _FailingCompileMessagesResolver(typed.compilemessages_attempts)
            ),
        ),
    )


@when("the operator runs the PO processing workflow for that site")
def step_when_run_po(context: object) -> None:
    """Run the BDD step for when run po.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.po_progress_events = []
    result = typed.workflow_service.start_po_processing(
        typed.site_id,
        TranslationWorkflowRequestViewModel(
            locales=typed.site.default_locale,
            options=TranslationOptionsViewModel(
                compile_mo=typed.site.compile_mo,
                use_external_translator=typed.site.use_external_translator,
                use_translation_cache=typed.site.use_translation_cache,
                only_fuzzy=typed.site.only_fuzzy,
                dry_run=typed.site.dry_run,
                stats_only=typed.site.stats_only,
                report_inconsistencies=typed.site.report_inconsistencies,
            ),
        ),
        progress_callback=typed.po_progress_events.append,
    )
    typed.po_result_status = result.status
    typed.po_result_families = result.processed_families
    typed.po_result_summary = result.summary
    typed.compiled_mo_paths = tuple(sorted(Path(typed.temp_dir.name).rglob("*.mo")))
    translated_path = Path(typed.temp_dir.name) / "locale" / "messages-es_ES.po"
    if not translated_path.exists():
        typed.processed_po_text = ""
        return
    translated_po = polib.pofile(str(translated_path))
    typed.processed_po_text = "\n".join(
        f"{entry.msgid}={entry.msgstr}" for entry in translated_po
    )


@when(
    "the operator runs the PO processing workflow for that site with "
    'selected locale "{locale}"'
)
def step_when_run_po_with_selected_locale(context: object, locale: str) -> None:
    """Run the BDD step for when run po with selected locale.

    Args:
        context:
            Value supplied to this callable.
        locale:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.po_progress_events = []
    result = typed.workflow_service.start_po_processing(
        typed.site_id,
        TranslationWorkflowRequestViewModel(
            locales=locale,
            options=TranslationOptionsViewModel(
                compile_mo=typed.site.compile_mo,
                use_external_translator=typed.site.use_external_translator,
                use_translation_cache=typed.site.use_translation_cache,
                only_fuzzy=typed.site.only_fuzzy,
                dry_run=typed.site.dry_run,
                stats_only=typed.site.stats_only,
                report_inconsistencies=typed.site.report_inconsistencies,
            ),
        ),
        progress_callback=typed.po_progress_events.append,
    )
    typed.po_result_status = result.status
    typed.po_result_families = result.processed_families
    typed.po_result_summary = result.summary
    typed.compiled_mo_paths = tuple(sorted(Path(typed.temp_dir.name).rglob("*.mo")))


@when(
    "the operator runs the PO processing workflow with inconsistency reporting enabled"
)
def step_when_run_po_with_inconsistency_reporting_enabled(context: object) -> None:
    """Run the BDD step for when run po with inconsistency reporting enabled.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.po_progress_events = []
    result = typed.workflow_service.start_po_processing(
        typed.site_id,
        TranslationWorkflowRequestViewModel(
            locales=typed.site.default_locale,
            options=TranslationOptionsViewModel(
                compile_mo=typed.site.compile_mo,
                use_external_translator=typed.site.use_external_translator,
                use_translation_cache=typed.site.use_translation_cache,
                only_fuzzy=typed.site.only_fuzzy,
                dry_run=typed.site.dry_run,
                stats_only=typed.site.stats_only,
                report_inconsistencies=True,
            ),
        ),
        progress_callback=typed.po_progress_events.append,
    )
    typed.po_result_status = result.status
    typed.po_result_families = result.processed_families
    typed.po_result_summary = result.summary
    typed.compiled_mo_paths = tuple(sorted(Path(typed.temp_dir.name).rglob("*.mo")))


@when("the operator runs the PO processing workflow with translation cache disabled")
def step_when_run_po_with_translation_cache_disabled(context: object) -> None:
    """Run the BDD step for when run po with translation cache disabled.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    typed = _context(context)
    typed.po_progress_events = []
    result = typed.workflow_service.start_po_processing(
        typed.site_id,
        TranslationWorkflowRequestViewModel(
            locales=typed.site.default_locale,
            options=TranslationOptionsViewModel(
                compile_mo=typed.site.compile_mo,
                use_external_translator=typed.site.use_external_translator,
                use_translation_cache=False,
                only_fuzzy=typed.site.only_fuzzy,
                dry_run=typed.site.dry_run,
                stats_only=typed.site.stats_only,
                report_inconsistencies=typed.site.report_inconsistencies,
            ),
        ),
        progress_callback=typed.po_progress_events.append,
    )
    typed.po_result_status = result.status
    typed.po_result_families = result.processed_families
    typed.po_result_summary = result.summary
    typed.compiled_mo_paths = tuple(sorted(Path(typed.temp_dir.name).rglob("*.mo")))
    translated_path = Path(typed.temp_dir.name) / "locale" / "messages-es_ES.po"
    if not translated_path.exists():
        typed.processed_po_text = ""
        return
    translated_po = polib.pofile(str(translated_path))
    typed.processed_po_text = "\n".join(
        f"{entry.msgid}={entry.msgstr}" for entry in translated_po
    )


@then("the PO processing result reports completed status")
def step_then_completed(context: object) -> None:
    """Run the BDD step for then completed.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if typed.po_result_status != "completed":
        raise AssertionError


@then("the PO processing result reports completed with errors status")
def step_then_completed_with_errors(context: object) -> None:
    """Run the BDD step for then completed with errors.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if typed.po_result_status != "completed_with_errors":
        raise AssertionError


@then("the PO processing result reports one processed family")
def step_then_one_family(context: object) -> None:
    """Run the BDD step for then one family.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if typed.po_result_families != 1:
        raise AssertionError


@then("the PO processing result reports two processed families")
def step_then_two_families(context: object) -> None:
    """Run the BDD step for then two families.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if typed.po_result_families != _TWO_FAMILIES:
        raise AssertionError


@then("the PO processing result reports four processed families")
def step_then_four_families(context: object) -> None:
    """Run the BDD step for then four families.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if typed.po_result_families != _FOUR_FAMILIES:
        raise AssertionError


@then("the PO processing result reports one found family")
def step_then_one_found_family(context: object) -> None:
    """Run the BDD step for then one found family.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Families found: 1" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports two found families")
def step_then_two_found_families(context: object) -> None:
    """Run the BDD step for then two found families.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Families found: 2" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports one entry completed from initial sync")
def step_then_one_completed_from_initial_sync(context: object) -> None:
    """Run the BDD step for then one completed from initial sync.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Completed from initial sync: 1" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports synchronized entries")
def step_then_synced_entries(context: object) -> None:
    """Run the BDD step for then synced entries.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Synchronized entries: 1" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports translated entries")
def step_then_translated_entries(context: object) -> None:
    """Run the BDD step for then translated entries.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Translated entries: 1" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports two translated entries")
def step_then_two_translated_entries(context: object) -> None:
    """Run the BDD step for then two translated entries.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Translated entries: 2" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports zero translated entries")
def step_then_zero_translated_entries(context: object) -> None:
    """Run the BDD step for then zero translated entries.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Translated entries: 0" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports three translated entries")
def step_then_three_translated_entries(context: object) -> None:
    """Run the BDD step for then three translated entries.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Translated entries: 3" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports five translated entries")
def step_then_five_translated_entries(context: object) -> None:
    """Run the BDD step for then five translated entries.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Translated entries: 5" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports failed entries for the source file")
def step_then_failed_entries_for_source_file(context: object) -> None:
    """Run the BDD step for then failed entries for source file.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Failed entries: 1" not in typed.po_result_summary:
        raise AssertionError
    if "locale/messages-es_ES.po" not in typed.po_result_summary:
        raise AssertionError
    if "Broken" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports failed mo files for the source file")
def step_then_failed_mo_files_for_source_file(context: object) -> None:
    """Run the BDD step for then failed mo files for source file.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Failed MO files:" not in typed.po_result_summary:
        raise AssertionError
    if "locale/messages-es_ES.po" not in typed.po_result_summary:
        raise AssertionError
    if "messages-es_ES.mo" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports compiled mo files")
def step_then_compiled_mo_files(context: object) -> None:
    """Run the BDD step for then compiled mo files.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Compiled MO files: 2" not in typed.po_result_summary:
        raise AssertionError


@then("the processed locale variants contain compiled mo files")
def step_then_compiled_mo_files_exist(context: object) -> None:
    """Run the BDD step for then compiled mo files exist.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if typed.compiled_mo_paths != (
        Path(typed.temp_dir.name) / "locale" / "messages-es_AR.mo",
        Path(typed.temp_dir.name) / "locale" / "messages-es_ES.mo",
    ):
        raise AssertionError


@then("the processed Django PO file contains translated pagination text")
def step_then_django_po_contains_translated_pagination_text(context: object) -> None:
    """Verify the Django package PO file contains translated entries.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        None.

    Raises:
        AssertionError:
            Raised when the Django PO file was not translated.
    """
    typed = _context(context)
    po_path = (
        Path(typed.temp_dir.name)
        / "django_tables2"
        / "locale"
        / "es"
        / "LC_MESSAGES"
        / "django.po"
    )
    po_file = polib.pofile(str(po_path))
    previous_entry = po_file.find("previous")
    next_entry = po_file.find("next")
    if previous_entry is None or previous_entry.msgstr != "anterior":
        raise AssertionError
    if next_entry is None or next_entry.msgstr != "siguiente":
        raise AssertionError


@then("the processed framework PO files contain translated text")
def step_then_framework_po_files_contain_translated_text(context: object) -> None:
    """Verify common framework PO files contain translated entries.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        None.

    Raises:
        AssertionError:
            Raised when any framework catalog was not translated.
    """
    typed = _context(context)
    workspace = Path(typed.temp_dir.name)
    django_po = polib.pofile(
        str(workspace / "django_app" / "locale" / "es" / "LC_MESSAGES" / "django.po")
    )
    flask_po = polib.pofile(
        str(
            workspace
            / "flask_app"
            / "translations"
            / "es"
            / "LC_MESSAGES"
            / "messages.po"
        )
    )
    wordpress_plugin_po = polib.pofile(
        str(
            workspace
            / "wp-content"
            / "languages"
            / "plugins"
            / "shop-checkout-es_ES.po"
        )
    )
    wordpress_theme_po = polib.pofile(
        str(workspace / "wp-content" / "languages" / "themes" / "es_ES.po")
    )
    previous_entry = django_po.find("previous")
    next_entry = django_po.find("next")
    save_entry = flask_po.find("Save")
    cart_entry = wordpress_plugin_po.find("Cart")
    theme_previous_entry = wordpress_theme_po.find("Previous")
    if previous_entry is None or previous_entry.msgstr != "anterior":
        raise AssertionError
    if next_entry is None or next_entry.msgstr != "siguiente":
        raise AssertionError
    if save_entry is None or save_entry.msgstr != "Guardar":
        raise AssertionError
    if cart_entry is None or cart_entry.msgstr != "Carrito":
        raise AssertionError
    if theme_previous_entry is None or theme_previous_entry.msgstr != "Anterior":
        raise AssertionError


@then("the Django MO compilation strategy was used for that site")
def step_then_django_strategy_was_used(context: object) -> None:
    """Verify the PO workflow selected the Django MO compilation strategy.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        None.

    Raises:
        AssertionError:
            Raised when Django strategy selection was not recorded.
    """
    typed = _context(context)
    if typed.mo_compilation_frameworks != ["django"]:
        raise AssertionError


@then("the Django compilemessages command was attempted for that site")
def step_then_django_compilemessages_was_attempted(context: object) -> None:
    """Verify Django compilemessages was attempted before fallback.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        None.

    Raises:
        AssertionError:
            Raised when no compilemessages command was attempted.
    """
    typed = _context(context)
    if len(typed.compilemessages_attempts) != 1:
        raise AssertionError
    command = typed.compilemessages_attempts[0]
    if command[-1] != "compilemessages":
        raise AssertionError


@then("the PO processing result reports zero compiled mo files")
def step_then_zero_compiled_mo_files(context: object) -> None:
    """Run the BDD step for then zero compiled mo files.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Compiled MO files: 0" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports zero written PO files")
def step_then_zero_written_po_files(context: object) -> None:
    """Run the BDD step for then zero written po files.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Written PO files: 0" not in typed.po_result_summary:
        raise AssertionError


@then("the processed locale variants do not contain compiled mo files")
def step_then_no_compiled_mo_files_exist(context: object) -> None:
    """Run the BDD step for then no compiled mo files exist.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if typed.compiled_mo_paths != ():
        raise AssertionError


@then("the processed PO file contains the translated text")
def step_then_processed_po_contains_translation(context: object) -> None:
    """Run the BDD step for then processed po contains translation.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Save=Guardar" not in typed.processed_po_text:
        raise AssertionError


@then("the processed PO file keeps the untranslated text")
def step_then_processed_po_keeps_untranslated_text(context: object) -> None:
    """Run the BDD step for then processed po keeps untranslated text.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Save=" not in typed.processed_po_text:
        raise AssertionError
    if "Save=Guardar" in typed.processed_po_text:
        raise AssertionError


@then("the processed PO file translates only fuzzy entries")
def step_then_processed_po_translates_only_fuzzy_entries(context: object) -> None:
    """Run the BDD step for then processed po translates only fuzzy entries.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Save=Guardar" not in typed.processed_po_text:
        raise AssertionError
    if "Title=" not in typed.processed_po_text:
        raise AssertionError
    if "Title=Titulo" in typed.processed_po_text:
        raise AssertionError


@then("the processed PO file contains all translated texts")
def step_then_processed_po_contains_all_translations(context: object) -> None:
    """Run the BDD step for then processed po contains all translations.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Save=Guardar" not in typed.processed_po_text:
        raise AssertionError
    if "Title=Titulo" not in typed.processed_po_text:
        raise AssertionError
    if "Price=Precio" not in typed.processed_po_text:
        raise AssertionError


@then("the PO processing progress reports the current file and entry")
def step_then_progress_reports_current_file_and_entry(context: object) -> None:
    """Run the BDD step for then progress reports current file and entry.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if not any(
        event.current_file == "locale/messages-es_ES.po"
        and event.current_entry == "Save"
        for event in typed.po_progress_events
    ):
        raise AssertionError
    if not any(
        event.current_file == "locale/messages-es_ES.po"
        and event.current_entry == "Title"
        for event in typed.po_progress_events
    ):
        raise AssertionError


@then("the PO processing result reports zero processed families")
def step_then_zero_family(context: object) -> None:
    """Run the BDD step for then zero family.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if typed.po_result_families != 0:
        raise AssertionError


@then("the PO processing result reports one translation inconsistency")
def step_then_one_translation_inconsistency(context: object) -> None:
    """Run the BDD step for then one translation inconsistency.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Translation inconsistencies: 1" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports one variant difference")
def step_then_one_variant_difference(context: object) -> None:
    """Run the BDD step for then one variant difference.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Variant differences found: 1" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports zero translation inconsistencies")
def step_then_zero_translation_inconsistencies(context: object) -> None:
    """Run the BDD step for then zero translation inconsistencies.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Translation inconsistencies: 0" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports one cached translation")
def step_then_one_cached_translation(context: object) -> None:
    """Run the BDD step for then one cached translation.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Translated from cache: 1" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports zero cached translations")
def step_then_zero_cached_translations(context: object) -> None:
    """Run the BDD step for then zero cached translations.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Translated from cache: 0" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports one provider translation")
def step_then_one_provider_translation(context: object) -> None:
    """Run the BDD step for then one provider translation.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Translated via provider: 1" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports zero provider translations")
def step_then_zero_provider_translations(context: object) -> None:
    """Run the BDD step for then zero provider translations.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Translated via provider: 0" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports only-fuzzy mode enabled")
def step_then_only_fuzzy_mode_enabled(context: object) -> None:
    """Run the BDD step for then only fuzzy mode enabled.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Only fuzzy: enabled" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports one fuzzy entry")
def step_then_one_fuzzy_entry(context: object) -> None:
    """Run the BDD step for then one fuzzy entry.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Fuzzy entries: 1" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports two skipped sync-only entries")
def step_then_skipped_sync_only_entries(context: object) -> None:
    """Run the BDD step for then skipped sync only entries.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Skipped by sync-only: 2" not in typed.po_result_summary:
        raise AssertionError


@then("the PO processing result reports one reused translation from another variant")
def step_then_one_reused_translation_from_another_variant(context: object) -> None:
    """Run the BDD step for then one reused translation from another variant.

    Args:
        context:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Reused from other variant: 1" not in typed.po_result_summary:
        raise AssertionError


@then('the PO processing result reports the inconsistency detail for "{msgid}"')
def step_then_inconsistency_detail(context: object, msgid: str) -> None:
    """Run the BDD step for then inconsistency detail.

    Args:
        context:
            Value supplied to this callable.
        msgid:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        AssertionError:
            Raised when this callable hits the corresponding error path.
    """
    typed = _context(context)
    if "Variant difference details:" not in typed.po_result_summary:
        raise AssertionError
    if f"msgid='{msgid}'" not in typed.po_result_summary:
        raise AssertionError


def _build_site(
    workspace: Path,
    *,
    modes: dict[str, bool] | None = None,
    framework_type: str = "wordpress",
    default_locale: str = "es_ES",
) -> RegisteredSite:
    """Handle build site.

    Args:
        workspace:
            Value supplied to this callable.
        modes:
            Value supplied to this callable.
        framework_type:
            Value supplied to this callable.
        default_locale:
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
    options = TranslationOptionsViewModel(**resolved_modes)
    return RegisteredSite(
        project=SiteProject(
            id="site-po",
            name="PO Site",
            framework_type=framework_type,
            local_path=str(workspace),
            default_locale=default_locale,
            is_active=True,
            compile_mo=options.compile_mo,
            use_external_translator=options.use_external_translator,
            use_translation_cache=options.use_translation_cache,
            only_fuzzy=options.only_fuzzy,
            dry_run=options.dry_run,
            stats_only=options.stats_only,
            report_inconsistencies=options.report_inconsistencies,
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
