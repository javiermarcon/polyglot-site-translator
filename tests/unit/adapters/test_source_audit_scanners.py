"""Unit tests for framework-specific source-audit scanners."""

from __future__ import annotations

from pathlib import Path

import pytest

from polyglot_site_translator.adapters.django_source_audit import (
    DjangoSourceAuditScanner,
)
from polyglot_site_translator.adapters.flask_source_audit import FlaskSourceAuditScanner
from polyglot_site_translator.adapters.javascript_source_audit import (
    JavaScriptSourceAuditScanner,
)
from polyglot_site_translator.adapters.source_audit_common import (
    SourceStringFalsePositivePolicy,
    iter_source_files,
    normalize_source_literal_escapes,
    read_source_text,
)
from polyglot_site_translator.adapters.wordpress_source_audit import (
    WordPressSourceAuditScanner,
    _php_gettext_values,
)
from polyglot_site_translator.domain.source_audit.errors import SourceAuditScanError
from polyglot_site_translator.domain.source_audit.models import SourceAuditProgress


def test_false_positive_policy_rejects_technical_strings() -> None:
    """Verify the shared source-string policy rejects technical tokens.

    Returns:
        value:
            Structured value returned by this callable.

    """
    policy = SourceStringFalsePositivePolicy()

    rejected = (
        "",
        "12345",
        "https://example.com/api",
        "#app",
        ".button",
        "button-primary",
        "APP_ENV",
        "pkg.module.path",
        "{count}",
    )

    assert all(not policy.is_visible_text(value) for value in rejected)
    assert policy.is_visible_text("Confirm order")


def test_source_literal_normalizer_preserves_language_specific_escapes() -> None:
    """Normalize delimiters without interpreting external language escapes.

    Returns:
        None:
            Assertions define the shared non-Python literal contract.
    """
    assert normalize_source_literal_escapes(r"Don\'t use \\ paths") == (
        r"Don't use \ paths"
    )
    assert normalize_source_literal_escapes(r"\Useful") == r"\Useful"


def test_django_scanner_finds_gettext_and_hardcoded_model_metadata(
    tmp_path: Path,
) -> None:
    """Verify Django scanner extracts gettext and model metadata candidates.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    """
    models_path = tmp_path / "shop" / "models.py"
    models_path.parent.mkdir()
    models_path.write_text(
        "\n".join(
            [
                "from django.db import models",
                "from django.utils.translation import gettext, gettext_lazy",
                "class Product(models.Model):",
                "    title = models.CharField(",
                "        max_length=100,",
                "        verbose_name=gettext('translation test'),",
                "        help_text='Shown to operators',",
                "    )",
                "    subtitle = models.CharField(",
                "        max_length=100,",
                "        verbose_name=gettext_lazy('translation test lazy'),",
                "    )",
            ]
        ),
        encoding="utf-8",
    )

    candidates = DjangoSourceAuditScanner().scan(tmp_path)

    values = {candidate.value for candidate in candidates}
    assert "translation test" in values
    assert "translation test lazy" in values
    assert "Shown to operators" in values
    assert any(candidate.is_gettext_wrapped for candidate in candidates)


def test_django_scanner_exercises_python_edge_branches(tmp_path: Path) -> None:
    """Verify Django scanner handles plural calls and ignores technical metadata.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    """
    models_path = tmp_path / "shop" / "models.py"
    models_path.parent.mkdir()
    models_path.write_text(
        "\n".join(
            [
                "from django.utils import translation",
                "title = translation.gettext('Attribute title')",
                "items = ngettext('One item', 'Many items', count)",
                "field = Field(verbose_name=123, help_text=dynamic_help)",
                "slug = Field(help_text='https://example.com')",
                "help_text = 123",
                "help_text = 'button-primary'",
                "self.help_text = 'Attribute hardcoded'",
                "ignored_target = 'Should not be reported'",
                "factory(lambda value: value)",
            ]
        ),
        encoding="utf-8",
    )

    values = {
        candidate.value for candidate in DjangoSourceAuditScanner().scan(tmp_path)
    }

    assert "Attribute title" in values
    assert "One item" in values
    assert "Many items" in values
    assert "Attribute hardcoded" in values
    assert "Should not be reported" not in values
    assert "https://example.com" not in values
    assert "button-primary" not in values


def test_template_scanner_skips_non_visible_text(tmp_path: Path) -> None:
    """Verify template scanning ignores selectors and keeps visible copy.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    """
    template_path = tmp_path / "templates" / "panel.html"
    template_path.parent.mkdir()
    template_path.write_text(
        "<span>#app</span><strong>Visible template text</strong>",
        encoding="utf-8",
    )

    values = {
        candidate.value for candidate in DjangoSourceAuditScanner().scan(tmp_path)
    }

    assert values == {"Visible template text"}


def test_wordpress_scanner_preserves_php_specific_backslash_escapes(
    tmp_path: Path,
) -> None:
    """Keep PHP namespace escapes from being interpreted as Python escapes.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions protect WordPress scanning from unrelated domain text.
    """
    source_path = tmp_path / "widget.php"
    source_path.write_text(
        "<?php echo esc_html__('Checkout label', '\\Useful'); ?>",
        encoding="utf-8",
    )
    progress_events: list[SourceAuditProgress] = []

    candidates = WordPressSourceAuditScanner().scan(
        tmp_path,
        progress_callback=progress_events.append,
    )

    assert {candidate.value for candidate in candidates} == {"Checkout label"}
    assert len(progress_events) == 1
    event = progress_events[0]
    assert event.scanned_files == 1
    assert event.total_files == 1
    assert event.current_file == "widget.php"


def test_javascript_scanner_preserves_javascript_specific_backslash_escapes(
    tmp_path: Path,
) -> None:
    """Keep JavaScript escapes from being interpreted as Python escapes.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions protect shared scanning while retaining visible text.
    """
    source_path = tmp_path / "panel.js"
    source_path.write_text(
        "const namespace = '\\Useful'; const label = 'Confirm order';",
        encoding="utf-8",
    )

    candidates = JavaScriptSourceAuditScanner().scan(tmp_path)

    assert {candidate.value for candidate in candidates} == {"Confirm order"}


def test_javascript_scanner_processes_long_source_lines_cooperatively(
    tmp_path: Path,
) -> None:
    """Scan long JavaScript lines without skipping visible literals.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions protect long-line source assets from regex hangs while
            keeping all source files eligible for translation audit.
    """
    source_path = tmp_path / "assets" / "admin.js"
    source_path.parent.mkdir()
    source_path.write_text(
        "const label = 'Long asset label';"
        f"const payload = '{'1' * 30_000}';"
        "const action = 'Save visible changes';",
        encoding="utf-8",
    )
    progress_events: list[SourceAuditProgress] = []

    candidates = JavaScriptSourceAuditScanner().scan(
        tmp_path,
        progress_callback=progress_events.append,
    )

    values = {candidate.value for candidate in candidates}
    assert values == {"Long asset label", "Save visible changes"}
    assert len(progress_events) == 1
    assert progress_events[0].current_file == "assets/admin.js"


def test_javascript_scanner_ignores_unterminated_literals(
    tmp_path: Path,
) -> None:
    """Ignore malformed JavaScript literals and keep scanning later lines.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions cover unterminated quote and dangling escape branches
            in the incremental JavaScript parser.
    """
    source_path = tmp_path / "assets" / "broken.js"
    source_path.parent.mkdir()
    source_path.write_text(
        "const broken = 'missing close\n"
        "const dangling = 'dangling" + "\\\n"
        "const label = 'Visible after malformed literals';",
        encoding="utf-8",
    )

    candidates = JavaScriptSourceAuditScanner().scan(tmp_path)

    assert {candidate.value for candidate in candidates} == {
        "Visible after malformed literals"
    }


def test_javascript_scanner_processes_large_source_files(
    tmp_path: Path,
) -> None:
    """Scan large JavaScript files without inventing a skip path.

    Args:
        tmp_path:
            Temporary workspace supplied by pytest.

    Returns:
        None:
            Assertions cover large source-file processing and progress.
    """
    source_path = tmp_path / "assets" / "vendor.js"
    source_path.parent.mkdir()
    repeated_line = "const technicalToken = '1234567890';\n"
    source_path.write_text(
        f"const title = 'Visible vendor text';\n{repeated_line * 20_000}",
        encoding="utf-8",
    )
    progress_events: list[SourceAuditProgress] = []

    candidates = JavaScriptSourceAuditScanner().scan(
        tmp_path,
        progress_callback=progress_events.append,
    )

    assert {candidate.value for candidate in candidates} == {"Visible vendor text"}
    assert len(progress_events) == 1
    assert progress_events[0].current_file == "assets/vendor.js"


def test_template_scanner_finds_gettext_tags_and_jinja_calls(
    tmp_path: Path,
) -> None:
    """Verify template scanner extracts Django and Jinja gettext forms.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    template_path = tmp_path / "templates" / "panel.html"
    template_path.parent.mkdir()
    template_path.write_text(
        "\n".join(
            [
                "{% trans 'Template title' %}",
                "{% blocktrans %}Block title{% endblocktrans %}",
                "{{ _('Jinja title') }}",
                "{{ ngettext('One result', 'Many results', count) }}",
            ]
        ),
        encoding="utf-8",
    )

    candidates = DjangoSourceAuditScanner().scan(tmp_path)
    values = {candidate.value for candidate in candidates}
    contexts = {candidate.context for candidate in candidates}

    assert {
        "Template title",
        "Block title",
        "Jinja title",
        "One result",
        "Many results",
    }.issubset(values)
    assert all(candidate.is_gettext_wrapped for candidate in candidates)
    assert "template-trans" in contexts
    assert "template-blocktrans" in contexts


def test_django_scanner_wraps_syntax_errors(tmp_path: Path) -> None:
    """Verify Django scanner surfaces invalid Python source clearly.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    source_path = tmp_path / "broken.py"
    source_path.write_text("def broken(:\n", encoding="utf-8")

    with pytest.raises(SourceAuditScanError, match=r"could not be parsed"):
        DjangoSourceAuditScanner().scan(tmp_path)


def test_source_file_helpers_wrap_traversal_and_read_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify source helper IO failures become source-audit scan errors.

    Args:
        tmp_path:
            Value supplied to this callable.
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        SourceAuditScanError:
            Raised by the helper path exercised inside pytest.raises.
    """

    def _broken_rglob(self: Path, pattern: str) -> tuple[Path, ...]:
        """Raise a traversal failure for the helper under test.

        Args:
            self:
                Path instance accepted by the monkeypatched method.
            pattern:
                Glob pattern accepted by the monkeypatched method.

        Returns:
            tuple[Path, ...]:
                This helper never returns.

        Raises:
            OSError:
                Always raised to exercise wrapping.
        """
        message = f"cannot scan {self}:{pattern}"
        raise OSError(message)

    monkeypatch.setattr(Path, "rglob", _broken_rglob)
    with pytest.raises(SourceAuditScanError, match=r"could not scan workspace"):
        iter_source_files(tmp_path, (".py",))


def test_source_text_helper_wraps_decode_errors(
    tmp_path: Path,
) -> None:
    """Verify source helper wraps Unicode decoding failures.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    source_path = tmp_path / "broken.py"
    source_path.write_bytes(b"\xff")

    with pytest.raises(SourceAuditScanError, match=r"could not be decoded"):
        read_source_text(source_path)


def test_source_text_helper_wraps_read_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify source helper wraps filesystem read failures.

    Args:
        tmp_path:
            Value supplied to this callable.
        monkeypatch:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.

    Raises:
        SourceAuditScanError:
            Raised by the helper path exercised inside pytest.raises.
    """
    source_path = tmp_path / "unreadable.py"
    source_path.write_text("print('x')\n", encoding="utf-8")

    def _broken_read_text(
        self: Path,
        encoding: str | None = None,
        errors: str | None = None,
    ) -> str:
        """Raise a read failure for the helper under test.

        Args:
            self:
                Path instance accepted by the monkeypatched method.
            encoding:
                Encoding argument accepted by Path.read_text.
            errors:
                Error handling argument accepted by Path.read_text.

        Returns:
            str:
                This helper never returns.

        Raises:
            OSError:
                Always raised to exercise wrapping.
        """
        message = f"cannot read {self}:{encoding}:{errors}"
        raise OSError(message)

    monkeypatch.setattr(Path, "read_text", _broken_read_text)
    with pytest.raises(SourceAuditScanError, match=r"could not be read"):
        read_source_text(source_path)


def test_django_scanner_ignores_dynamic_gettext_and_non_name_targets(
    tmp_path: Path,
) -> None:
    """Verify Python scanner ignores dynamic gettext args and subscript targets.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    source_path = tmp_path / "shop" / "forms.py"
    source_path.parent.mkdir()
    source_path.write_text(
        "\n".join(
            [
                "message = 'Dynamic message'",
                "title = gettext(message)",
                "settings['help_text'] = 'Ignored array target'",
                "factory()(gettext('Nested ignored'))",
            ]
        ),
        encoding="utf-8",
    )

    values = {
        candidate.value for candidate in DjangoSourceAuditScanner().scan(tmp_path)
    }

    assert "Dynamic message" not in values
    assert "Ignored array target" not in values
    assert "Nested ignored" in values


def test_wordpress_scanner_finds_gettext_and_hardcoded_php_text(
    tmp_path: Path,
) -> None:
    """Verify WordPress scanner extracts gettext calls and template text.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    php_path = tmp_path / "wp-content" / "plugins" / "shop" / "widget.php"
    php_path.parent.mkdir(parents=True)
    php_path.write_text(
        "<?php echo esc_html__('Checkout label', 'shop'); ?><button>Buy now</button>",
        encoding="utf-8",
    )

    candidates = WordPressSourceAuditScanner().scan(tmp_path)

    values = {candidate.value for candidate in candidates}
    assert "Checkout label" in values
    assert "Buy now" in values


def test_wordpress_scanner_finds_plural_gettext_values(tmp_path: Path) -> None:
    """Verify WordPress scanner extracts singular and plural gettext strings.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    php_path = tmp_path / "wp-content" / "plugins" / "shop" / "counter.php"
    php_path.parent.mkdir(parents=True)
    php_path.write_text(
        "<?php echo _n('One apple', 'Many apples', $count, 'shop'); ?>",
        encoding="utf-8",
    )

    values = {
        candidate.value for candidate in WordPressSourceAuditScanner().scan(tmp_path)
    }

    assert "One apple" in values
    assert "Many apples" in values
    assert _php_gettext_values("'Ignored'", "not_gettext") == ()


def test_flask_scanner_finds_gettext_and_jinja_text(tmp_path: Path) -> None:
    """Verify Flask scanner extracts Python gettext and Jinja visible text.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    app_path = tmp_path / "app.py"
    app_path.write_text(
        "from flask_babel import gettext\nlabel = gettext('Welcome message')\n",
        encoding="utf-8",
    )
    template_path = tmp_path / "templates" / "dashboard.html"
    template_path.parent.mkdir()
    template_path.write_text("<h1>Account overview</h1>", encoding="utf-8")

    candidates = FlaskSourceAuditScanner().scan(tmp_path)

    values = {candidate.value for candidate in candidates}
    assert "Welcome message" in values
    assert "Account overview" in values


def test_javascript_scanner_skips_technical_tokens(tmp_path: Path) -> None:
    """Verify JavaScript scanner keeps visible text and rejects technical strings.

    Args:
        tmp_path:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    source_path = tmp_path / "assets" / "checkout.js"
    source_path.parent.mkdir()
    source_path.write_text(
        "\n".join(
            [
                "const url = 'https://example.com/api';",
                "const klass = 'button-primary';",
                "const label = 'Confirm order';",
            ]
        ),
        encoding="utf-8",
    )

    candidates = JavaScriptSourceAuditScanner().scan(tmp_path)

    assert [candidate.value for candidate in candidates] == ["Confirm order"]
