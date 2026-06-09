"""Service contracts consumed by the presentation layer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from polyglot_site_translator.domain.po_processing.models import POProcessingProgress
from polyglot_site_translator.domain.sync.models import SyncProgressEvent
from polyglot_site_translator.presentation.view_models import (
    AppSettingsViewModel,
    AuditSummaryViewModel,
    POProcessingSummaryViewModel,
    ProjectDetailViewModel,
    ProjectEditorStateViewModel,
    ProjectSummaryViewModel,
    RemoteConnectionTestResultViewModel,
    SettingsStateViewModel,
    SiteEditorViewModel,
    SyncStatusViewModel,
    TranslationWorkflowRequestViewModel,
)


class ProjectCatalogService(Protocol):
    """Read-only project catalog interface for the UI.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def list_projects(self) -> list[ProjectSummaryViewModel]:
        """Return registered projects for list screens.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError

    def get_project_detail(self, project_id: str) -> ProjectDetailViewModel:
        """Return project detail data for the selected project.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError


class ProjectWorkflowService(Protocol):
    """Workflow actions exposed to the UI.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def start_sync(
        self,
        project_id: str,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
    ) -> SyncStatusViewModel:
        """Start or preview a sync workflow for a project.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError

    def start_sync_to_remote(
        self,
        project_id: str,
        progress_callback: Callable[[SyncProgressEvent], None] | None = None,
    ) -> SyncStatusViewModel:
        """Start a local-to-remote sync workflow for a project.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError

    def trust_remote_host_key(
        self, project_id: str
    ) -> RemoteConnectionTestResultViewModel:
        """Trust the configured SSH host key for a project after user confirmation.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError

    def start_audit(self, project_id: str) -> AuditSummaryViewModel:
        """Start an audit workflow for a project.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError

    def generate_source_audit_entries(
        self,
        project_id: str,
        request: TranslationWorkflowRequestViewModel | None = None,
    ) -> AuditSummaryViewModel:
        """Generate missing PO entries reported by source audit.

        Args:
            self:
                Workflow service implementation.
            project_id:
                Persisted project identifier.
            request:
                Optional per-run translation option overrides.

        Returns:
            AuditSummaryViewModel:
                Operator-facing generation summary.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError

    def start_po_processing(
        self,
        project_id: str,
        request: TranslationWorkflowRequestViewModel | None = None,
        progress_callback: Callable[[POProcessingProgress], None] | None = None,
    ) -> POProcessingSummaryViewModel:
        """Start a PO processing workflow for a project.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.
            request:
                Value supplied to this callable.
            progress_callback:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError


class SettingsService(Protocol):
    """Settings operations exposed to the UI.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def load_settings(self) -> SettingsStateViewModel:
        """Return the current settings state.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError

    def save_settings(
        self, app_settings: AppSettingsViewModel
    ) -> SettingsStateViewModel:
        """Persist frontend settings and return the saved state.

        Args:
            self:
                Value supplied to this callable.
            app_settings:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError

    def reset_settings(self) -> SettingsStateViewModel:
        """Restore frontend settings defaults.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError


class ProjectRegistryManagementService(Protocol):
    """Create and update project registry records exposed to the UI.

    Attributes:
        None: This type does not declare class-level attributes.
    """

    def build_create_project_editor(self) -> ProjectEditorStateViewModel:
        """Return the initial project editor state for create flows.

        Args:
            self:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError

    def build_edit_project_editor(self, project_id: str) -> ProjectEditorStateViewModel:
        """Return the initial project editor state for edit flows.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError

    def create_project(self, editor: SiteEditorViewModel) -> ProjectDetailViewModel:
        """Create a new project registry record and return its detail view.

        Args:
            self:
                Value supplied to this callable.
            editor:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError

    def update_project(
        self,
        project_id: str,
        editor: SiteEditorViewModel,
    ) -> ProjectDetailViewModel:
        """Update a project registry record and return its detail view.

        Args:
            self:
                Value supplied to this callable.
            project_id:
                Value supplied to this callable.
            editor:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError

    def delete_project(self, project_id: str) -> None:
        """Delete a project registry record selected from the project list.

        Args:
            self:
                Concrete management service implementation.
            project_id:
                Persisted project identifier to delete.

        Returns:
            None:
                The selected project is removed from the backing registry.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError

    def test_remote_connection(
        self,
        editor: SiteEditorViewModel,
    ) -> RemoteConnectionTestResultViewModel:
        """Test the current remote connection draft and return the result.

        Args:
            self:
                Value supplied to this callable.
            editor:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError

    def preview_project_editor(
        self,
        editor: SiteEditorViewModel,
        *,
        mode: str,
    ) -> ProjectEditorStateViewModel:
        """Rebuild the project editor state for a modified draft without persisting it.

        Args:
            self:
                Value supplied to this callable.
            editor:
                Value supplied to this callable.
            mode:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.

        Raises:
            NotImplementedError:
                Raised by the protocol declaration; concrete services implement
                this operation.
        """
        raise NotImplementedError


@dataclass(frozen=True)
class FrontendServices:
    """Injectable service bundle consumed by the presentation layer.

    Attributes:
        catalog:
            Documented attribute exposed by this type.
        workflows:
            Documented attribute exposed by this type.
        settings:
            Documented attribute exposed by this type.
        registry:
            Documented attribute exposed by this type.
    """

    catalog: ProjectCatalogService
    workflows: ProjectWorkflowService
    settings: SettingsService
    registry: ProjectRegistryManagementService
