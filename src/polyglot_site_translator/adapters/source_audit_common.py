"""Shared helpers for source-audit scanners."""

from __future__ import annotations

import ast
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
import re
import time
from typing import Protocol

from polyglot_site_translator.domain.source_audit.errors import SourceAuditScanError
from polyglot_site_translator.domain.source_audit.models import (
    SourceAuditProgress,
    SourceLocation,
    SourceStringCandidate,
)

SOURCE_SCAN_COOPERATIVE_CHUNK_CHARS = 8_192

_IGNORED_DIR_NAMES = frozenset(
    {
        ".git",
        ".hg",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".tox",
        ".venv",
        "__pycache__",
        "node_modules",
        "venv",
    }
)
_URL_PATTERN = re.compile(r"^[a-z][a-z0-9+.-]*://", re.IGNORECASE)
_NUMBER_PATTERN = re.compile(r"^[\d\s.,:_+-]+$")
_ENV_NAME_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]+$")
_SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:[-_][a-z0-9]+)+$")
_IMPORT_PATH_PATTERN = re.compile(r"^[a-zA-Z_][\w]*(?:\.[a-zA-Z_][\w]*)+$")
_PLACEHOLDER_PATTERN = re.compile(r"^\{[A-Za-z0-9_.:-]+\}$")
_SOURCE_ARGUMENT_STRING_PATTERN = re.compile(
    r"(?P<quote>['\"])(?P<value>(?:\\.|(?!\1).)*)(?P=quote)"
)
_SOURCE_LITERAL_ESCAPE_PATTERN = re.compile(r"""\\(?P<escaped>['"\\])""")
_TAG_TEXT_PATTERN = re.compile(r">(?P<value>[^<>{}%]+)<")
_TEMPLATE_TRANS_PATTERN = re.compile(
    r"{%\s*trans\s+(?P<quote>['\"])(?P<value>.*?)(?P=quote)\s*%}"
)
_TEMPLATE_BLOCKTRANS_PATTERN = re.compile(
    r"{%\s*blocktrans\s*%}(?P<value>.*?){%\s*endblocktrans\s*%}"
)
_TEMPLATE_GETTEXT_CALL_PATTERN = re.compile(
    r"(?P<function>_|gettext|lazy_gettext|ngettext)\s*\((?P<args>[^)]*)\)"
)


@dataclass(frozen=True)
class SourceScannerContext:
    """Shared immutable context for one source file scan.

    Attributes:
        project_path:
            Workspace root used for relative path calculation.
        path:
            Source file being scanned.
        framework:
            Framework or language key emitted by the scanner.
        scanner:
            Concrete scanner identifier.
    """

    project_path: Path
    path: Path
    framework: str
    scanner: str


@dataclass(frozen=True)
class SourceScannerIdentity:
    """Group stable framework and scanner identifiers.

    Attributes:
        framework:
            Framework or language key emitted by the scanner.
        scanner:
            Concrete scanner identifier.
    """

    framework: str
    scanner: str


@dataclass(frozen=True)
class SourcePoint:
    """Source position for a detected string.

    Attributes:
        line:
            One-based source line.
        column:
            Zero-based source column when available.
    """

    line: int
    column: int | None


@dataclass(frozen=True)
class SourceGettextExtraction:
    """Input data required to build gettext-wrapped candidates.

    Attributes:
        context:
            Shared scanner context.
        point:
            Source point where the gettext call was found.
        values:
            Literal gettext msgid values.
        function_name:
            Gettext function name used as extraction context.
    """

    context: SourceScannerContext
    point: SourcePoint
    values: tuple[str, ...]
    function_name: str


@dataclass(frozen=True)
class SourceFileProgressSnapshot:
    """Internal source-file progress data before domain adaptation.

    Attributes:
        project_path:
            Workspace root used to render a relative path.
        path:
            Source file completed by the scanner.
        scanned_files:
            Number of files completed in the scanner phase.
        total_files:
            Number of files scheduled in the scanner phase.
        message:
            Optional operator-facing custom progress message.
    """

    project_path: Path
    path: Path
    scanned_files: int
    total_files: int
    message: str | None = None


@dataclass(frozen=True)
class PythonSourceScanRules:
    """Group Python gettext and visible-keyword extraction rules.

    Attributes:
        gettext_function_names:
            Function names treated as gettext wrappers.
        keyword_names:
            Keyword or assignment names treated as visible metadata.
    """

    gettext_function_names: frozenset[str]
    keyword_names: frozenset[str]


class SourceScannerMetadata(Protocol):
    """Declare stable metadata exposed by every framework scanner.

    Attributes:
        framework_type:
            Framework or language key emitted by candidates.
        scanner_name:
            Concrete scanner identifier.
    """

    @property
    def framework_type(self) -> str:
        """Return framework or language key emitted by the scanner.

        Returns:
            str:
                Stable framework or language key.
        """

    @property
    def scanner_name(self) -> str:
        """Return concrete scanner identifier.

        Returns:
            str:
                Stable scanner identifier.
        """


class PythonAndTemplateScannerMetadata(SourceScannerMetadata, Protocol):
    """Declare configuration shared by Python-and-template scanners.

    Attributes:
        python_rules:
            Python gettext and visible-keyword extraction rules.
        template_suffixes:
            Framework template suffixes accepted by the scanner.
    """

    @property
    def python_rules(self) -> PythonSourceScanRules:
        """Return adapter-owned Python extraction rules.

        Returns:
            PythonSourceScanRules:
                Framework gettext and visible-keyword rules.
        """

    @property
    def template_suffixes(self) -> tuple[str, ...]:
        """Return framework template suffixes accepted by source audit.

        Returns:
            tuple[str, ...]:
                Accepted template suffixes.
        """


class SourceTextCandidateExtractor(Protocol):
    """Declare a parser for one already-read source file.

    Attributes:
        None:
            The protocol declares callable behavior only.
    """

    def __call__(
        self,
        *,
        context: SourceScannerContext,
        source_text: str | None = None,
    ) -> tuple[SourceStringCandidate, ...]:
        """Extract candidates from one source text.

        Args:
            context:
                Shared scanner context for the source file.
            source_text:
                Optional source text already read by the caller.

        Returns:
            tuple[SourceStringCandidate, ...]:
                Candidates extracted from the source text.
        """


class SourceStringFalsePositivePolicy:
    """Classify source strings that are likely technical rather than visible text.

    Attributes:
        None:
            The policy is stateless and deterministic.
    """

    @staticmethod
    def is_visible_text(value: str) -> bool:
        """Return whether a literal should be treated as visible text.

        Args:
            value:
                Raw source literal extracted by a scanner.

        Returns:
            bool:
                True when the value appears operator-visible; false for URLs,
                selectors, tokens, import paths, numeric values, and empty
                placeholders.
        """
        text = value.strip()
        technical_match = (
            not text
            or _URL_PATTERN.match(text) is not None
            or _NUMBER_PATTERN.fullmatch(text) is not None
            or _PLACEHOLDER_PATTERN.fullmatch(text) is not None
            or _ENV_NAME_PATTERN.fullmatch(text) is not None
            or text.startswith(("#", "."))
            or "/" in text
            or "\\" in text
            or _SLUG_PATTERN.fullmatch(text) is not None
            or _IMPORT_PATH_PATTERN.fullmatch(text) is not None
            or text in {"true", "false", "null", "undefined", "none"}
        )
        if technical_match:
            return False
        return any(character.isalpha() for character in text)


def iter_source_files(
    project_path: Path, suffixes: tuple[str, ...]
) -> tuple[Path, ...]:
    """Return source files under ``project_path`` while skipping technical dirs.

    Args:
        project_path:
            Workspace root to scan.
        suffixes:
            File suffixes accepted by the scanner.

    Returns:
        tuple[Path, ...]:
            Deterministically sorted matching source files.

    Raises:
        SourceAuditScanError:
            Raised when the workspace cannot be traversed.
    """
    try:
        paths = [
            path
            for path in project_path.rglob("*")
            if path.is_file()
            and path.suffix in suffixes
            and not _is_under_ignored_dir(path, project_path)
        ]
    except OSError as error:
        msg = f"Source audit could not scan workspace '{project_path}'."
        raise SourceAuditScanError(msg) from error
    return tuple(sorted(paths))


def read_source_text(path: Path) -> str:
    """Read a UTF-8 source file for scanner parsing.

    Args:
        path:
            Source file to read.

    Returns:
        str:
            Decoded source contents.

    Raises:
        SourceAuditScanError:
            Raised when the file cannot be read as UTF-8 text.
    """
    try:
        return path.read_text(encoding="utf-8")
    except OSError as error:
        msg = f"Source file '{path}' could not be read."
        raise SourceAuditScanError(msg) from error
    except UnicodeDecodeError as error:
        msg = f"Source file '{path}' could not be decoded as UTF-8."
        raise SourceAuditScanError(msg) from error


def parse_python_source(path: Path) -> ast.Module:
    """Parse a Python file and wrap syntax failures for source audit.

    Args:
        path:
            Python file to parse.

    Returns:
        ast.Module:
            Parsed Python module.

    Raises:
        SourceAuditScanError:
            Raised when Python source cannot be parsed.
    """
    text = read_source_text(path)
    try:
        return ast.parse(text, filename=str(path))
    except SyntaxError as error:
        msg = f"Python source file '{path}' could not be parsed."
        raise SourceAuditScanError(msg) from error


def python_string_candidates(
    *,
    context: SourceScannerContext,
    gettext_function_names: frozenset[str],
    keyword_names: frozenset[str],
) -> tuple[SourceStringCandidate, ...]:
    """Extract gettext calls and configured keyword literals from Python AST.

    Args:
        context:
            Shared scanner context for this Python file.
        gettext_function_names:
            Function names treated as gettext/i18n wrappers.
        keyword_names:
            Keyword arguments whose string literals are visible metadata.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Candidates accepted by the shared false-positive policy.
    """
    tree = parse_python_source(context.path)
    policy = SourceStringFalsePositivePolicy()
    candidates: list[SourceStringCandidate] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            candidates.extend(
                _gettext_call_candidates(
                    context=context,
                    node=node,
                    gettext_function_names=gettext_function_names,
                    policy=policy,
                )
            )
            candidates.extend(
                _keyword_candidates(
                    context=context,
                    node=node,
                    keyword_names=keyword_names,
                    policy=policy,
                )
            )
        if isinstance(node, ast.Assign):
            candidates.extend(
                _assignment_candidates(
                    context=context,
                    node=node,
                    keyword_names=keyword_names,
                    policy=policy,
                )
            )
    return tuple(candidates)


def scan_python_files(
    *,
    project_path: Path,
    identity: SourceScannerIdentity,
    rules: PythonSourceScanRules,
    progress_callback: Callable[[SourceAuditProgress], None] | None = None,
) -> tuple[SourceStringCandidate, ...]:
    """Scan Python files for gettext and hardcoded metadata candidates.

    Args:
        project_path:
            Workspace root.
        identity:
            Stable framework and scanner identifiers.
        rules:
            Python-specific gettext and visible-keyword extraction rules.
        progress_callback:
            Optional observer receiving bounded source-file snapshots.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Candidates from every Python source file.
    """
    candidates: list[SourceStringCandidate] = []
    paths = iter_source_files(project_path, (".py",))
    for scanned_files, path in enumerate(paths, start=1):
        candidates.extend(
            python_string_candidates(
                context=build_scanner_context(
                    project_path=project_path,
                    path=path,
                    framework=identity.framework,
                    scanner=identity.scanner,
                ),
                gettext_function_names=rules.gettext_function_names,
                keyword_names=rules.keyword_names,
            )
        )
        emit_source_scan_progress(
            progress_callback,
            SourceFileProgressSnapshot(
                project_path=project_path,
                path=path,
                scanned_files=scanned_files,
                total_files=len(paths),
            ),
        )
    return tuple(candidates)


def scan_template_files(
    *,
    project_path: Path,
    identity: SourceScannerIdentity,
    suffixes: tuple[str, ...],
    progress_callback: Callable[[SourceAuditProgress], None] | None = None,
) -> tuple[SourceStringCandidate, ...]:
    """Scan template files for hardcoded visible text candidates.

    Args:
        project_path:
            Workspace root.
        identity:
            Stable framework and scanner identifiers.
        suffixes:
            Template file suffixes accepted by the caller.
        progress_callback:
            Optional observer receiving bounded source-file snapshots.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Candidates from every template source file.
    """

    def candidate_builder(
        workspace_root: Path,
        path: Path,
        source_text: str,
    ) -> tuple[SourceStringCandidate, ...]:
        """Extract template candidates from one source file.

        Args:
            workspace_root:
                Workspace root used for relative path calculation.
            path:
                Template source path.
            source_text:
                Text read once by the shared scanner loop.

        Returns:
            tuple[SourceStringCandidate, ...]:
                Visible template candidates.
        """
        return template_text_candidates(
            context=build_scanner_context(
                project_path=workspace_root,
                path=path,
                framework=identity.framework,
                scanner=identity.scanner,
            ),
            source_text=source_text,
        )

    return scan_source_files(
        project_path=project_path,
        suffixes=suffixes,
        candidate_builder=candidate_builder,
        progress_callback=progress_callback,
    )


def scan_python_and_template_files(
    *,
    project_path: Path,
    identity: SourceScannerIdentity,
    rules: PythonSourceScanRules,
    template_suffixes: tuple[str, ...],
    progress_callback: Callable[[SourceAuditProgress], None] | None = None,
) -> tuple[SourceStringCandidate, ...]:
    """Scan Python files and framework templates with shared configuration.

    Args:
        project_path:
            Workspace root.
        identity:
            Stable framework and scanner identifiers.
        rules:
            Python-specific gettext and visible-keyword extraction rules.
        template_suffixes:
            Framework template suffixes accepted by the scanner.
        progress_callback:
            Optional observer receiving bounded source-file snapshots.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Combined Python and template candidates.
    """
    python_candidates = scan_python_files(
        project_path=project_path,
        identity=identity,
        rules=rules,
        progress_callback=progress_callback,
    )
    template_candidates = scan_template_files(
        project_path=project_path,
        identity=identity,
        suffixes=template_suffixes,
        progress_callback=progress_callback,
    )
    return python_candidates + template_candidates


def scan_configured_python_and_template_files(
    *,
    scanner: PythonAndTemplateScannerMetadata,
    project_path: Path,
    progress_callback: Callable[[SourceAuditProgress], None] | None = None,
) -> tuple[SourceStringCandidate, ...]:
    """Scan Python and template sources using adapter-owned configuration.

    Args:
        scanner:
            Framework scanner exposing stable metadata and extraction rules.
        project_path:
            Workspace root.
        progress_callback:
            Optional observer receiving bounded source-file snapshots.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Combined Python and template candidates.
    """
    return scan_python_and_template_files(
        project_path=project_path,
        identity=scanner_identity(scanner),
        rules=scanner.python_rules,
        template_suffixes=scanner.template_suffixes,
        progress_callback=progress_callback,
    )


def scan_source_files(
    *,
    project_path: Path,
    suffixes: tuple[str, ...],
    candidate_builder: Callable[[Path, Path, str], tuple[SourceStringCandidate, ...]],
    progress_callback: Callable[[SourceAuditProgress], None] | None = None,
) -> tuple[SourceStringCandidate, ...]:
    """Read accepted source files once and publish progress after each file.

    Args:
        project_path:
            Workspace root.
        suffixes:
            Source suffixes accepted by the scanner.
        candidate_builder:
            Parser receiving each path and its already-read source text.
        progress_callback:
            Optional observer receiving source-file snapshots.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Combined candidates from every accepted source file.
    """
    candidates: list[SourceStringCandidate] = []
    paths = iter_source_files(project_path, suffixes)
    for scanned_files, path in enumerate(paths, start=1):
        candidates.extend(candidate_builder(project_path, path, read_source_text(path)))
        emit_source_scan_progress(
            progress_callback,
            SourceFileProgressSnapshot(
                project_path=project_path,
                path=path,
                scanned_files=scanned_files,
                total_files=len(paths),
            ),
        )
    return tuple(candidates)


def template_text_candidates(
    *,
    context: SourceScannerContext,
    source_text: str | None = None,
) -> tuple[SourceStringCandidate, ...]:
    """Extract gettext-wrapped and hardcoded visible template text.

    Args:
        context:
            Shared scanner context for this template file.
        source_text:
            Optional text already read by a caller scanning the same file.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Template candidates accepted by the policy.
    """
    policy = SourceStringFalsePositivePolicy()
    candidates: list[SourceStringCandidate] = []
    for line_number, line in enumerate(
        (
            read_source_text(context.path) if source_text is None else source_text
        ).splitlines(),
        start=1,
    ):
        candidates.extend(
            _template_gettext_candidates(
                context=context,
                line=line,
                line_number=line_number,
            )
        )
        for match in _TAG_TEXT_PATTERN.finditer(line):
            value = _normalize_visible_text(match.group("value"))
            if not policy.is_visible_text(value):
                continue
            candidates.append(
                build_candidate(
                    context=context,
                    point=SourcePoint(line=line_number, column=match.start("value")),
                    value=value,
                    is_gettext_wrapped=False,
                    candidate_context="template-text",
                )
            )
    return tuple(candidates)


def _template_gettext_candidates(
    *,
    context: SourceScannerContext,
    line: str,
    line_number: int,
) -> tuple[SourceStringCandidate, ...]:
    """Extract gettext-wrapped candidates from one template line.

    Args:
        context:
            Shared scanner context for the template file.
        line:
            Template source line.
        line_number:
            One-based source line number.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Gettext-wrapped template candidates found on the line.
    """
    candidates: list[SourceStringCandidate] = []
    for pattern, context_name in (
        (_TEMPLATE_TRANS_PATTERN, "template-trans"),
        (_TEMPLATE_BLOCKTRANS_PATTERN, "template-blocktrans"),
    ):
        for match in pattern.finditer(line):
            candidates.extend(
                _template_gettext_candidates_from_match(
                    context=context,
                    match=match,
                    line_number=line_number,
                    values=(_normalize_visible_text(match.group("value")),),
                    function_name=context_name,
                )
            )
    for match in _TEMPLATE_GETTEXT_CALL_PATTERN.finditer(line):
        values = _template_gettext_argument_values(match)
        candidates.extend(
            _template_gettext_candidates_from_match(
                context=context,
                match=match,
                line_number=line_number,
                values=values,
                function_name=match.group("function"),
            )
        )
    return tuple(candidates)


def _template_gettext_candidates_from_match(
    *,
    context: SourceScannerContext,
    match: re.Match[str],
    line_number: int,
    values: tuple[str, ...],
    function_name: str,
) -> tuple[SourceStringCandidate, ...]:
    """Build gettext candidates from one template regex match.

    Args:
        context:
            Shared scanner context for the template file.
        match:
            Regex match that identified a gettext template form.
        line_number:
            One-based source line number.
        values:
            Literal gettext msgid values.
        function_name:
            Template gettext context name.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Gettext-wrapped candidates found in the match.
    """
    if "value" in match.groupdict():
        column = match.start("value")
    else:
        column = match.start("args")
    extraction = SourceGettextExtraction(
        context=context,
        point=SourcePoint(line=line_number, column=column),
        values=values,
        function_name=function_name,
    )
    return gettext_candidates_from_extraction(
        extraction=extraction,
        policy=SourceStringFalsePositivePolicy(),
    )


def javascript_string_candidates(
    *,
    context: SourceScannerContext,
    source_text: str | None = None,
) -> tuple[SourceStringCandidate, ...]:
    """Extract visible JavaScript string literals cooperatively.

    Args:
        context:
            Shared scanner context for this JavaScript or TypeScript file.
        source_text:
            Optional text already read by a caller scanning the same file.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Accepted hardcoded string candidates. The parser walks source text
            incrementally instead of using a whole-line regex so large bundled
            assets keep the translation worker observable and do not starve the
            Kivy event loop.
    """
    policy = SourceStringFalsePositivePolicy()
    candidates: list[SourceStringCandidate] = []
    for line_number, line in enumerate(
        (
            read_source_text(context.path) if source_text is None else source_text
        ).splitlines(),
        start=1,
    ):
        candidates.extend(
            _javascript_line_string_candidates(
                context=context,
                line=line,
                line_number=line_number,
                policy=policy,
            )
        )
    return tuple(candidates)


def normalize_source_literal_escapes(value: str) -> str:
    """Unescape syntax-level source delimiters without applying Python rules.

    Args:
        value:
            Literal contents extracted from a non-Python source file.

    Returns:
        str:
            Literal text with escaped quotes and backslashes normalized while
            language-specific escape sequences remain intact.
    """
    return _SOURCE_LITERAL_ESCAPE_PATTERN.sub(r"\g<escaped>", value)


def emit_source_scan_progress(
    progress_callback: Callable[[SourceAuditProgress], None] | None,
    progress: SourceFileProgressSnapshot,
) -> None:
    """Emit one source-file scanning snapshot when requested.

    Args:
        progress_callback:
            Optional observer receiving the immutable progress snapshot.
        progress:
            Source-file progress data to adapt into the domain model.

    Returns:
        None:
            The callback is invoked only when an observer was provided.
    """
    if progress_callback is None:
        return
    relative_path = str(progress.path.relative_to(progress.project_path))
    progress_callback(
        SourceAuditProgress(
            scanned_files=progress.scanned_files,
            total_files=progress.total_files,
            current_file=relative_path,
            message=(
                progress.message
                if progress.message is not None
                else (
                    "Scanning source file "
                    f"{progress.scanned_files} of {progress.total_files}."
                )
            ),
        )
    )


def _javascript_line_string_candidates(
    *,
    context: SourceScannerContext,
    line: str,
    line_number: int,
    policy: SourceStringFalsePositivePolicy,
) -> tuple[SourceStringCandidate, ...]:
    """Extract visible JavaScript literals from one source line.

    Args:
        context:
            Shared scanner context for this JavaScript or TypeScript file.
        line:
            Source line to parse.
        line_number:
            One-based source line number.
        policy:
            Shared false-positive policy for technical strings.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Visible string candidates found in the line.
    """
    candidates: list[SourceStringCandidate] = []
    index = 0
    while index < len(line):
        if index % SOURCE_SCAN_COOPERATIVE_CHUNK_CHARS == 0:
            _yield_source_scan_control()
        char = line[index]
        if char not in {"'", '"'}:
            index += 1
            continue
        literal = _read_javascript_literal_from_line(
            line=line,
            start_index=index,
            quote=char,
        )
        if literal is None:
            index += 1
            continue
        raw_value, end_index = literal
        value = normalize_source_literal_escapes(raw_value)
        if policy.is_visible_text(value):
            candidates.append(
                build_candidate(
                    context=context,
                    point=SourcePoint(line=line_number, column=index + 1),
                    value=value,
                    is_gettext_wrapped=False,
                    candidate_context="javascript-string",
                )
            )
        index = end_index
    return tuple(candidates)


def _read_javascript_literal_from_line(
    *,
    line: str,
    start_index: int,
    quote: str,
) -> tuple[str, int] | None:
    """Read one JavaScript quoted literal from a single source line.

    Args:
        line:
            Source line containing a quoted literal.
        start_index:
            Zero-based index of the opening quote.
        quote:
            Quote character that opened the literal.

    Returns:
        tuple[str, int] | None:
            Raw literal contents and index immediately after the closing quote,
            or ``None`` when the line contains an unterminated literal.
    """
    index = start_index + 1
    value_parts: list[str] = []
    while index < len(line):
        if index % SOURCE_SCAN_COOPERATIVE_CHUNK_CHARS == 0:
            _yield_source_scan_control()
        char = line[index]
        if char == "\\":
            if index + 1 >= len(line):
                return None
            value_parts.append(line[index : index + 2])
            index += 2
            continue
        if char == quote:
            return "".join(value_parts), index + 1
        value_parts.append(char)
        index += 1
    return None


def _yield_source_scan_control() -> None:
    """Yield the GIL during CPU-heavy source scanning.

    Returns:
        None:
            The current worker thread yields briefly so Kivy can continue
            processing UI events while translation/source audit continues in
            the existing background workflow.
    """
    time.sleep(0)


def build_scanner_context(
    *,
    project_path: Path,
    path: Path,
    framework: str,
    scanner: str,
) -> SourceScannerContext:
    """Build shared scanner context for one source file.

    Args:
        project_path:
            Workspace root.
        path:
            Source file being scanned.
        framework:
            Framework or language key.
        scanner:
            Concrete scanner identifier.

    Returns:
        SourceScannerContext:
            Immutable scanner context reused by candidate helpers.
    """
    return SourceScannerContext(
        project_path=project_path,
        path=path,
        framework=framework,
        scanner=scanner,
    )


def scanner_identity(scanner: SourceScannerMetadata) -> SourceScannerIdentity:
    """Return stable source-scanner identity from adapter metadata.

    Args:
        scanner:
            Framework scanner exposing stable metadata.

    Returns:
        SourceScannerIdentity:
            Immutable framework and scanner identifiers.
    """
    return SourceScannerIdentity(
        framework=scanner.framework_type,
        scanner=scanner.scanner_name,
    )


def build_scanner_context_for(
    *,
    scanner: SourceScannerMetadata,
    project_path: Path,
    path: Path,
) -> SourceScannerContext:
    """Build source context from adapter metadata and one source path.

    Args:
        scanner:
            Framework scanner exposing stable metadata.
        project_path:
            Workspace root.
        path:
            Source path being scanned.

    Returns:
        SourceScannerContext:
            Immutable context reused by candidate helpers.
    """
    identity = scanner_identity(scanner)
    return build_scanner_context(
        project_path=project_path,
        path=path,
        framework=identity.framework,
        scanner=identity.scanner,
    )


def source_text_candidates_for(
    *,
    scanner: SourceScannerMetadata,
    project_path: Path,
    path: Path,
    source_text: str,
    extractor: SourceTextCandidateExtractor,
) -> tuple[SourceStringCandidate, ...]:
    """Extract candidates with context derived from scanner metadata.

    Args:
        scanner:
            Framework scanner exposing stable metadata.
        project_path:
            Workspace root.
        path:
            Source path being scanned.
        source_text:
            Text read once by the shared scanner loop.
        extractor:
            Parser receiving normalized context and source text.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Candidates extracted by the supplied parser.
    """
    return extractor(
        context=build_scanner_context_for(
            scanner=scanner,
            project_path=project_path,
            path=path,
        ),
        source_text=source_text,
    )


def build_candidate(
    *,
    context: SourceScannerContext,
    point: SourcePoint,
    value: str,
    is_gettext_wrapped: bool,
    candidate_context: str,
) -> SourceStringCandidate:
    """Build a source-string candidate with normalized location data.

    Args:
        context:
            Shared scanner context.
        point:
            Source point where the string was found.
        value:
            Source string value.
        is_gettext_wrapped:
            Whether the source string used an i18n wrapper.
        candidate_context:
            Scanner-specific extraction context.

    Returns:
        SourceStringCandidate:
            Normalized candidate.
    """
    return SourceStringCandidate(
        value=value.strip(),
        location=SourceLocation(
            relative_path=str(context.path.relative_to(context.project_path)),
            line=point.line,
            column=point.column,
        ),
        framework=context.framework,
        scanner=context.scanner,
        is_gettext_wrapped=is_gettext_wrapped,
        context=candidate_context,
    )


def _gettext_call_candidates(
    *,
    context: SourceScannerContext,
    node: ast.Call,
    gettext_function_names: frozenset[str],
    policy: SourceStringFalsePositivePolicy,
) -> tuple[SourceStringCandidate, ...]:
    """Extract gettext-wrapped string candidates from one call node.

    Args:
        context:
            Shared scanner context.
        node:
            Python call expression.
        gettext_function_names:
            Names treated as gettext wrappers.
        policy:
            Shared false-positive policy.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Gettext-wrapped candidates found in the call.
    """
    function_name = _call_name(node.func)
    if function_name not in gettext_function_names or not node.args:
        return ()
    values = _gettext_argument_values(node, function_name)
    return gettext_wrapped_candidates(
        context=context,
        point=SourcePoint(line=node.lineno, column=node.col_offset),
        values=values,
        function_name=function_name,
        policy=policy,
    )


def gettext_wrapped_candidates(
    *,
    context: SourceScannerContext,
    point: SourcePoint,
    values: tuple[str, ...],
    function_name: str,
    policy: SourceStringFalsePositivePolicy,
) -> tuple[SourceStringCandidate, ...]:
    """Build gettext-wrapped candidates accepted by the policy.

    Args:
        context:
            Shared scanner context.
        point:
            Source point for the gettext call.
        values:
            Literal gettext msgid values.
        function_name:
            Gettext function name used as extraction context.
        policy:
            Shared false-positive policy.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Accepted gettext-wrapped candidates.
    """
    return tuple(
        build_candidate(
            context=context,
            point=point,
            value=value,
            is_gettext_wrapped=True,
            candidate_context=function_name,
        )
        for value in values
        if policy.is_visible_text(value)
    )


def gettext_candidates_from_extraction(
    *,
    extraction: SourceGettextExtraction,
    policy: SourceStringFalsePositivePolicy,
) -> tuple[SourceStringCandidate, ...]:
    """Build gettext-wrapped candidates from one extraction object.

    Args:
        extraction:
            Typed extraction data produced by a source scanner.
        policy:
            Shared false-positive policy.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Accepted gettext-wrapped candidates.
    """
    return gettext_wrapped_candidates(
        context=extraction.context,
        point=extraction.point,
        values=extraction.values,
        function_name=extraction.function_name,
        policy=policy,
    )


def _keyword_candidates(
    *,
    context: SourceScannerContext,
    node: ast.Call,
    keyword_names: frozenset[str],
    policy: SourceStringFalsePositivePolicy,
) -> tuple[SourceStringCandidate, ...]:
    """Extract hardcoded keyword string candidates from one call node.

    Args:
        context:
            Shared scanner context.
        node:
            Python call expression.
        keyword_names:
            Keyword names treated as visible metadata.
        policy:
            Shared false-positive policy.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Hardcoded keyword candidates found in the call.
    """
    candidates: list[SourceStringCandidate] = []
    for keyword in node.keywords:
        if keyword.arg not in keyword_names:
            continue
        if not isinstance(keyword.value, ast.Constant):
            continue
        if not isinstance(keyword.value.value, str):
            continue
        value = keyword.value.value
        if not policy.is_visible_text(value):
            continue
        candidates.append(
            build_candidate(
                context=context,
                point=SourcePoint(
                    line=keyword.value.lineno,
                    column=keyword.value.col_offset,
                ),
                value=value,
                is_gettext_wrapped=False,
                candidate_context=keyword.arg,
            )
        )
    return tuple(candidates)


def _assignment_candidates(
    *,
    context: SourceScannerContext,
    node: ast.Assign,
    keyword_names: frozenset[str],
    policy: SourceStringFalsePositivePolicy,
) -> tuple[SourceStringCandidate, ...]:
    """Extract hardcoded visible string assignments for configured names.

    Args:
        context:
            Shared scanner context.
        node:
            Python assignment expression.
        keyword_names:
            Assignment target names treated as visible metadata.
        policy:
            Shared false-positive policy.

    Returns:
        tuple[SourceStringCandidate, ...]:
            Hardcoded assignment candidates.
    """
    if not isinstance(node.value, ast.Constant):
        return ()
    if not isinstance(node.value.value, str):
        return ()
    value = node.value.value
    if not policy.is_visible_text(value):
        return ()
    candidates: list[SourceStringCandidate] = []
    for target in node.targets:
        target_name = _assignment_target_name(target)
        if target_name not in keyword_names:
            continue
        candidates.append(
            build_candidate(
                context=context,
                point=SourcePoint(
                    line=node.value.lineno,
                    column=node.value.col_offset,
                ),
                value=value,
                is_gettext_wrapped=False,
                candidate_context=target_name,
            )
        )
    return tuple(candidates)


def _assignment_target_name(node: ast.expr) -> str:
    """Return a simple assignment target name.

    Args:
        node:
            Assignment target expression.

    Returns:
        str:
            Target name or attribute name, otherwise an empty string.
    """
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _call_name(node: ast.expr) -> str:
    """Return a simple call name from an AST expression.

    Args:
        node:
            Function expression from ``ast.Call``.

    Returns:
        str:
            Direct name or attribute name, otherwise an empty string.
    """
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _gettext_argument_values(node: ast.Call, function_name: str) -> tuple[str, ...]:
    """Return gettext msgid argument values from one call.

    Args:
        node:
            Python gettext call.
        function_name:
            Function name used to determine plural argument handling.

    Returns:
        tuple[str, ...]:
            Literal msgid values found in supported argument positions.
    """
    max_arguments = 2 if function_name in {"ngettext"} else 1
    values: list[str] = []
    for argument in node.args[:max_arguments]:
        if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
            values.append(argument.value)
    return tuple(values)


def _template_gettext_argument_values(match: re.Match[str]) -> tuple[str, ...]:
    """Return gettext msgid values from a template call regex match.

    Args:
        match:
            Regex match containing gettext function name and argument text.

    Returns:
        tuple[str, ...]:
            Literal gettext msgids found in supported template call positions.
    """
    function_name = match.group("function")
    max_arguments = 2 if function_name == "ngettext" else 1
    values = [
        string_match.group("value")
        for string_match in _SOURCE_ARGUMENT_STRING_PATTERN.finditer(
            match.group("args")
        )
    ]
    return tuple(values[:max_arguments])


def _is_under_ignored_dir(path: Path, project_path: Path) -> bool:
    """Return whether ``path`` is nested below an ignored technical directory.

    Args:
        path:
            Candidate source path.
        project_path:
            Workspace root.

    Returns:
        bool:
            True when any relative path component is an ignored directory.
    """
    relative_parts = path.relative_to(project_path).parts
    return any(part in _IGNORED_DIR_NAMES for part in relative_parts)


def _normalize_visible_text(value: str) -> str:
    """Collapse visible template text whitespace.

    Args:
        value:
            Raw template text.

    Returns:
        str:
            Whitespace-normalized text.
    """
    return " ".join(value.split())
