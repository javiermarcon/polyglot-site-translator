"""JavaScript source-audit scanner shared across frameworks."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from polyglot_site_translator.adapters.source_audit_common import (
    javascript_string_candidates,
    scan_source_files,
    source_text_candidates_for,
)
from polyglot_site_translator.domain.source_audit.models import (
    SourceAuditProgress,
    SourceStringCandidate,
)


@dataclass(frozen=True)
class JavaScriptSourceAuditScanner:
    """Scan JavaScript and TypeScript files for visible hardcoded strings.

    Attributes:
        framework_type:
            Stable language key for JavaScript findings.
        scanner_name:
            Stable scanner identifier for JavaScript source audit.
    """

    framework_type: str = "javascript"
    scanner_name: str = "javascript-source-audit"

    def scan(
        self,
        project_path: Path,
        progress_callback: Callable[[SourceAuditProgress], None] | None = None,
    ) -> tuple[SourceStringCandidate, ...]:
        """Scan JavaScript and TypeScript source files.

        Args:
            self:
                Scanner instance.
            project_path:
                Local project workspace.
            progress_callback:
                Optional observer receiving bounded source-file snapshots.

        Returns:
            tuple[SourceStringCandidate, ...]:
                Visible JavaScript string candidates accepted by policy.
        """
        return scan_source_files(
            project_path=project_path,
            suffixes=(".js", ".jsx", ".ts", ".tsx"),
            candidate_builder=self._source_candidates,
            progress_callback=progress_callback,
        )

    def _source_candidates(
        self,
        project_path: Path,
        path: Path,
        source_text: str,
    ) -> tuple[SourceStringCandidate, ...]:
        """Extract JavaScript candidates from one already-read source.

        Args:
            self:
                Scanner instance.
            project_path:
                Workspace root used for relative path calculation.
            path:
                JavaScript source path.
            source_text:
                Text read once by the shared scanner loop.

        Returns:
            tuple[SourceStringCandidate, ...]:
                Visible JavaScript candidates.
        """
        return source_text_candidates_for(
            scanner=self,
            project_path=project_path,
            path=path,
            source_text=source_text,
            extractor=javascript_string_candidates,
        )
