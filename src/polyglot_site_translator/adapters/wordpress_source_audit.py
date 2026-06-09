"""WordPress-specific source-audit scanner."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
import re

from polyglot_site_translator.adapters.source_audit_common import (
    SourceGettextExtraction,
    SourcePoint,
    SourceStringFalsePositivePolicy,
    build_scanner_context_for,
    gettext_candidates_from_extraction,
    normalize_source_literal_escapes,
    scan_source_files,
    source_text_candidates_for,
    template_text_candidates,
)
from polyglot_site_translator.domain.source_audit.models import (
    SourceAuditProgress,
    SourceStringCandidate,
)

_WORDPRESS_GETTEXT_FUNCTIONS = frozenset(
    {"__", "_e", "esc_html__", "esc_html_e", "esc_attr__", "esc_attr_e", "_x"}
)
_WORDPRESS_PLURAL_FUNCTIONS = frozenset({"_n", "_nx"})
_PHP_CALL_PATTERN = re.compile(
    r"(?P<name>__|_e|esc_html__|esc_html_e|esc_attr__|esc_attr_e|_x|_n|_nx)"
    r"\s*\((?P<args>[^;]*)\)"
)
_PHP_STRING_PATTERN = re.compile(
    r"(?P<quote>['\"])(?P<value>(?:\\.|(?!\1).)*)(?P=quote)"
)


@dataclass(frozen=True)
class WordPressSourceAuditScanner:
    """Scan WordPress PHP/templates for gettext and hardcoded visible text.

    Attributes:
        framework_type:
            Stable framework key for WordPress findings.
        scanner_name:
            Stable scanner identifier for WordPress source audit.
    """

    framework_type: str = "wordpress"
    scanner_name: str = "wordpress-source-audit"

    def scan(
        self,
        project_path: Path,
        progress_callback: Callable[[SourceAuditProgress], None] | None = None,
    ) -> tuple[SourceStringCandidate, ...]:
        """Scan PHP and template-like files in a WordPress workspace.

        Args:
            self:
                Scanner instance.
            project_path:
                Local WordPress project workspace.
            progress_callback:
                Optional observer receiving bounded source-file snapshots.

        Returns:
            tuple[SourceStringCandidate, ...]:
                Gettext-wrapped and hardcoded visible candidates.
        """
        return scan_source_files(
            project_path=project_path,
            suffixes=(".php", ".html"),
            candidate_builder=self._source_candidates,
            progress_callback=progress_callback,
        )

    def _source_candidates(
        self,
        project_path: Path,
        path: Path,
        source_text: str,
    ) -> tuple[SourceStringCandidate, ...]:
        """Extract WordPress candidates from one already-read source file.

        Args:
            self:
                Scanner instance.
            project_path:
                Workspace root.
            path:
                PHP file being scanned.
            source_text:
                PHP text already read by the outer single-pass scanner.

        Returns:
            tuple[SourceStringCandidate, ...]:
                Gettext-wrapped and hardcoded visible candidates.
        """
        return self._php_gettext_candidates(
            project_path,
            path,
            source_text,
        ) + source_text_candidates_for(
            scanner=self,
            project_path=project_path,
            path=path,
            source_text=source_text,
            extractor=template_text_candidates,
        )

    def _php_gettext_candidates(
        self,
        project_path: Path,
        path: Path,
        source_text: str,
    ) -> tuple[SourceStringCandidate, ...]:
        """Extract WordPress gettext candidates from one already-read PHP file.

        Args:
            self:
                Scanner instance.
            project_path:
                Workspace root.
            path:
                PHP file being scanned.
            source_text:
                PHP text already read by the outer single-pass scanner.

        Returns:
            tuple[SourceStringCandidate, ...]:
                Gettext-wrapped PHP candidates.
        """
        policy = SourceStringFalsePositivePolicy()
        candidates: list[SourceStringCandidate] = []
        context = build_scanner_context_for(
            scanner=self,
            project_path=project_path,
            path=path,
        )
        for line_number, line in enumerate(source_text.splitlines(), start=1):
            for match in _PHP_CALL_PATTERN.finditer(line):
                function_name = match.group("name")
                values = _php_gettext_values(match.group("args"), function_name)
                point = SourcePoint(line=line_number, column=match.start("name"))
                extraction = SourceGettextExtraction(
                    context=context,
                    point=point,
                    values=values,
                    function_name=function_name,
                )
                extracted_candidates = gettext_candidates_from_extraction(
                    extraction=extraction,
                    policy=policy,
                )
                candidates.extend(extracted_candidates)
        return tuple(candidates)


def _php_gettext_values(arguments: str, function_name: str) -> tuple[str, ...]:
    """Return WordPress gettext msgid strings from raw call arguments.

    Args:
        arguments:
            Raw argument text inside the PHP function call.
        function_name:
            WordPress gettext function name.

    Returns:
        tuple[str, ...]:
            One or two msgid values depending on plural function support.
    """
    literal_values = [
        normalize_source_literal_escapes(match.group("value"))
        for match in _PHP_STRING_PATTERN.finditer(arguments)
    ]
    if function_name in _WORDPRESS_PLURAL_FUNCTIONS:
        return tuple(literal_values[:2])
    if function_name in _WORDPRESS_GETTEXT_FUNCTIONS and literal_values:
        return (literal_values[0],)
    return ()
