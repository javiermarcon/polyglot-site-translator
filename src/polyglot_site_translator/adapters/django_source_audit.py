"""Django-specific source-audit scanner."""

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

_DJANGO_GETTEXT_NAMES = frozenset({"_", "gettext", "gettext_lazy", "ngettext"})
_DJANGO_VISIBLE_KEYWORDS = frozenset({"verbose_name", "help_text"})
_DJANGO_PYTHON_RULES = PythonSourceScanRules(
    gettext_function_names=_DJANGO_GETTEXT_NAMES,
    keyword_names=_DJANGO_VISIBLE_KEYWORDS,
)


@dataclass(frozen=True)
class DjangoSourceAuditScanner:
    """Scan Django Python and template files for localizable strings.

    Attributes:
        framework_type:
            Stable framework key for Django findings.
        scanner_name:
            Stable scanner identifier for Django source audit.
        python_rules:
            Django-owned Python gettext and model-metadata extraction rules.
        template_suffixes:
            Django template suffixes accepted by source audit.
    """

    framework_type: str = "django"
    scanner_name: str = "django-source-audit"
    python_rules: PythonSourceScanRules = field(
        default_factory=lambda: _DJANGO_PYTHON_RULES
    )
    template_suffixes: tuple[str, ...] = (".html", ".txt")

    def scan(
        self,
        project_path: Path,
        progress_callback: Callable[[SourceAuditProgress], None] | None = None,
    ) -> tuple[SourceStringCandidate, ...]:
        """Scan Django Python and template files.

        Args:
            self:
                Scanner instance.
            project_path:
                Local Django project workspace.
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
