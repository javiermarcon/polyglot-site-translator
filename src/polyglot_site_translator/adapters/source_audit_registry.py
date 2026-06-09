"""Registry for framework-specific source-audit scanners."""

from __future__ import annotations

from dataclasses import dataclass

from polyglot_site_translator.adapters.django_source_audit import (
    DjangoSourceAuditScanner,
)
from polyglot_site_translator.adapters.flask_source_audit import FlaskSourceAuditScanner
from polyglot_site_translator.adapters.javascript_source_audit import (
    JavaScriptSourceAuditScanner,
)
from polyglot_site_translator.adapters.wordpress_source_audit import (
    WordPressSourceAuditScanner,
)
from polyglot_site_translator.domain.source_audit.contracts import (
    SourceAuditScanner,
)


@dataclass(frozen=True)
class SourceAuditScannerRegistry:
    """Resolve framework-specific and shared source-audit scanners.

    Attributes:
        framework_scanners:
            Scanners keyed by their ``framework_type``.
        shared_scanners:
            Language scanners that should run for every project type.
    """

    framework_scanners: tuple[SourceAuditScanner, ...]
    shared_scanners: tuple[SourceAuditScanner, ...]

    @classmethod
    def default(cls) -> SourceAuditScannerRegistry:
        """Build the default source-audit scanner registry.

        Args:
            cls:
                Registry class receiving the constructed instance.

        Returns:
            SourceAuditScannerRegistry:
                Registry with Django, Flask, WordPress, and shared JavaScript
                scanners.
        """
        return cls(
            framework_scanners=(
                DjangoSourceAuditScanner(),
                FlaskSourceAuditScanner(),
                WordPressSourceAuditScanner(),
            ),
            shared_scanners=(JavaScriptSourceAuditScanner(),),
        )

    def resolve(self, framework_type: str) -> tuple[SourceAuditScanner, ...]:
        """Return scanners for ``framework_type`` plus shared language scanners.

        Args:
            self:
                Registry instance.
            framework_type:
                Framework type resolved for the project.

        Returns:
            tuple[SourceAuditScanner, ...]:
                Matching framework scanner followed by shared scanners.
        """
        matching = tuple(
            scanner
            for scanner in self.framework_scanners
            if scanner.framework_type == framework_type
        )
        return matching + self.shared_scanners
