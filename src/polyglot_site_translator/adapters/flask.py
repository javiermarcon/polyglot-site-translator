"""Flask framework adapter."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import override

from polyglot_site_translator.adapters.base import BaseFrameworkAdapter
from polyglot_site_translator.adapters.common import (
    new_detection_evidence,
    python_project_sync_excludes,
    read_text_if_present,
)
from polyglot_site_translator.domain.framework_detection.models import (
    FrameworkDetectionResult,
)
from polyglot_site_translator.domain.sync.scope import (
    AdapterSyncScope,
    SyncFilterSpec,
    SyncFilterType,
)

FLASK_MATCH_THRESHOLD = 55


def _contains_flask_markers(content: str) -> bool:
    """Handle contains flask markers.

    Args:
        content:
            Value supplied to this callable.

    Returns:
        value:
            Structured value returned by this callable.
    """
    return (
        "Flask(" in content
        or "from flask import Flask" in content
        or "create_app(" in content
    )


@dataclass(frozen=True)
class FlaskFrameworkAdapter(BaseFrameworkAdapter):
    """Detect Flask project layouts.

    Attributes:
        framework_type:
            Documented attribute exposed by this type.
        adapter_name:
            Documented attribute exposed by this type.
        display_name:
            Documented attribute exposed by this type.
    """

    framework_type: str = "flask"
    adapter_name: str = "flask_adapter"
    display_name: str = "Flask"

    @override
    def get_sync_scope(self, project_path: Path) -> AdapterSyncScope:
        """Return the default Flask sync scope.

        Args:
            self:
                Flask adapter implementing the framework scope contract.
            project_path:
                Registered project root. Flask-Babel default rules are stable
                and do not require reading this path.

        Returns:
            AdapterSyncScope:
                Translation and extraction-config inclusion rules plus
                Python-environment exclusion rules.
        """
        return AdapterSyncScope(
            filters=(
                SyncFilterSpec(
                    relative_path="translations",
                    filter_type=SyncFilterType.DIRECTORY,
                    description="Flask-Babel translation catalogs.",
                ),
                SyncFilterSpec(
                    relative_path="babel.cfg",
                    filter_type=SyncFilterType.FILE,
                    description="Flask-Babel extraction configuration.",
                ),
            ),
            excludes=python_project_sync_excludes(),
        )

    def detect(self, project_path: Path) -> FrameworkDetectionResult:
        """Inspect a local path for Flask markers.

        Args:
            self:
                Value supplied to this callable.
            project_path:
                Value supplied to this callable.

        Returns:
            value:
                Structured value returned by this callable.
        """
        app_py = project_path / "app.py"
        wsgi_py = project_path / "wsgi.py"
        babel_cfg = project_path / "babel.cfg"
        translations_dir = project_path / "translations"
        app_package_init = project_path / "app" / "__init__.py"

        evidence, relevant_paths, config_files, warnings, confidence = (
            new_detection_evidence(project_path)
        )

        app_py_content = read_text_if_present(app_py)
        if _contains_flask_markers(app_py_content):
            evidence.append("app.py contains Flask application markers.")
            relevant_paths.append(str(app_py))
            confidence += 45

        wsgi_content = read_text_if_present(wsgi_py)
        if _contains_flask_markers(wsgi_content) or "create_app()" in wsgi_content:
            evidence.append("wsgi.py contains Flask application markers.")
            relevant_paths.append(str(wsgi_py))
            confidence += 20

        package_init_content = read_text_if_present(app_package_init)
        if _contains_flask_markers(package_init_content):
            evidence.append("app/__init__.py contains Flask factory markers.")
            relevant_paths.append(str(app_package_init))
            confidence += 35

        if babel_cfg.is_file():
            evidence.append("babel.cfg is present.")
            relevant_paths.append(str(babel_cfg))
            config_files.append(str(babel_cfg))
            confidence += 10
        if translations_dir.is_dir():
            evidence.append("translations/ directory is present.")
            relevant_paths.append(str(translations_dir))
            confidence += 10

        if confidence >= FLASK_MATCH_THRESHOLD:
            return self.matched_detection(
                confidence, evidence, relevant_paths, config_files
            )

        if evidence or app_py.is_file() or wsgi_py.is_file():
            warnings.append(
                "Partial Flask evidence was found, but the project layout "
                "is insufficient to confirm the framework."
            )
        return FrameworkDetectionResult.unmatched(
            project_path=str(project_path),
            warnings=warnings,
        )
