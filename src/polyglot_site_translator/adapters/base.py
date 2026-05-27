"""Base class for discoverable framework adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from polyglot_site_translator.domain.framework_detection.models import (
    FrameworkDetectionResult,
)
from polyglot_site_translator.domain.sync.scope import AdapterSyncScope, SyncFilterSpec


class BaseFrameworkAdapter(ABC):
    """Abstract discoverable framework adapter.

    Attributes:
        framework_type:
            Documented attribute exposed by this type.
        adapter_name:
            Documented attribute exposed by this type.
        display_name:
            Documented attribute exposed by this type.
    """

    framework_type: str
    adapter_name: str
    display_name: str

    @abstractmethod
    def detect(self, project_path: Path) -> FrameworkDetectionResult:
        """Inspect a path and return a structured detection result.

        Args:
            self:
                Value supplied to this callable.
            project_path:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """

    def get_sync_scope(self, project_path: Path) -> AdapterSyncScope:
        """Return adapter-defined include/exclude sync rules for the given project path.

        Args:
            self:
                Value supplied to this callable.
            project_path:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return AdapterSyncScope(filters=self.get_sync_filters(project_path))

    @staticmethod
    def get_sync_filters(_project_path: Path) -> tuple[SyncFilterSpec, ...]:
        """Return adapter-defined sync filters for the given project path.

        Args:
            _project_path:
                Accepted for the adapter interface; the default adapter has
                no framework paths to filter.

        Returns:
            value:
                Structured value returned by this callable.
        """
        return ()

    def matched_detection(
        self,
        confidence: int,
        evidence: list[str],
        relevant_paths: list[str],
        config_files: list[str],
    ) -> FrameworkDetectionResult:
        """Build a confirmed detection result owned by this adapter.

        Args:
            self:
                Adapter supplying stable framework and adapter identifiers.
            confidence:
                Accumulated detection confidence.
            evidence:
                Human-readable framework evidence.
            relevant_paths:
                Paths supporting the match.
            config_files:
                Detected framework configuration files.

        Returns:
            FrameworkDetectionResult:
                Confirmed match with bounded confidence and no warnings.
        """
        return FrameworkDetectionResult(
            framework_type=self.framework_type,
            adapter_name=self.adapter_name,
            matched=True,
            confidence=min(confidence, 100),
            evidence=evidence,
            relevant_paths=relevant_paths,
            config_files=config_files,
            warnings=[],
        )
