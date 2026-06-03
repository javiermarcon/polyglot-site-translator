"""Flask-specific source-audit scanner."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from polyglot_site_translator.adapters.source_audit_common import (
    PythonSourceScanRules,
    scan_configured_python_and_template_files,
)
from polyglot_site_translator.domain.source_audit.models import (
    SourceAuditProgress,
    SourceStringCandidate,
)

_FLASK_GETTEXT_NAMES = frozenset({"_", "gettext", "lazy_gettext", "ngettext"})
_FLASK_PYTHON_RULES = PythonSourceScanRules(
    gettext_function_names=_FLASK_GETTEXT_NAMES,
    keyword_names=frozenset(),
)


@dataclass(frozen=True)
class FlaskSourceAuditScanner:
    """Scan Flask Python and Jinja templates for localizable strings.

    Attributes:
        framework_type:
            Stable framework key for Flask findings.
        scanner_name:
            Stable scanner identifier for Flask source audit.
        python_rules:
            Flask-owned Python gettext extraction rules.
        template_suffixes:
            Flask template suffixes accepted by source audit.
    """

    framework_type: str = "flask"
    scanner_name: str = "flask-source-audit"
    python_rules: PythonSourceScanRules = field(
        default_factory=lambda: _FLASK_PYTHON_RULES
    )
    template_suffixes: tuple[str, ...] = (
        ".html",
        ".jinja",
        ".jinja2",
    )

    def scan(
        self,
        project_path: Path,
        progress_callback: Callable[[SourceAuditProgress], None] | None = None,
    ) -> tuple[SourceStringCandidate, ...]:
        """Scan Flask source and template files.

        Args:
            self:
                Scanner instance.
            project_path:
                Local Flask project workspace.
            progress_callback:
                Optional observer receiving bounded source-file snapshots.

        Returns:
            tuple[SourceStringCandidate, ...]:
                Gettext-wrapped and hardcoded visible candidates.
        """
        return scan_configured_python_and_template_files(
            scanner=self,
            project_path=project_path,
            progress_callback=progress_callback,
        )
