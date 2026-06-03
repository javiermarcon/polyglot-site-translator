"""Resolve explicit PO catalog destinations for source-audit generation."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from polyglot_site_translator.domain.po_processing.models import POFileData
from polyglot_site_translator.domain.site_registry.models import RegisteredSite
from polyglot_site_translator.domain.source_audit.catalog_destinations import (
    POCatalogDestination,
    POCatalogDestinationPolicy,
    POCatalogDestinationResolutionResult,
    POCatalogDestinationSettings,
    POCatalogDestinationSource,
)
from polyglot_site_translator.domain.source_audit.errors import (
    MissingDestinationCatalogError,
)

_EVALUATED_SOURCES = (
    "existing_catalogs",
    "project_override",
    "framework_default",
    "global_default",
)


class POCatalogDestinationResolver:
    """Resolve existing or explicitly configured PO catalog destinations.

    Attributes:
        None:
            Resolution is deterministic and stateless.
    """

    @staticmethod
    def resolve(
        *,
        site: RegisteredSite,
        files: tuple[POFileData, ...],
        locales: tuple[str, ...],
        settings: POCatalogDestinationSettings,
    ) -> POCatalogDestinationResolutionResult:
        """Resolve one destination per locale without mutating the filesystem.

        Args:
            site:
                Registered project providing framework and project override.
            files:
                Existing discovered PO catalogs.
            locales:
                Locales requiring catalog entry generation.
            settings:
                Global and framework-specific creation defaults.

        Returns:
            POCatalogDestinationResolutionResult:
                Selected catalogs and structured per-locale failures.
        """
        destinations: list[POCatalogDestination] = []
        failures: list[MissingDestinationCatalogError] = []
        for locale in locales:
            existing = _existing_destination(
                files=files,
                locale=locale,
                framework_type=site.framework_type,
            )
            if existing is not None:
                destinations.append(existing)
                continue
            policy, source = _configured_policy(site=site, settings=settings)
            if policy is None or source is None:
                failures.append(
                    _selection_error(
                        site=site,
                        locale=locale,
                        reason=(
                            "No compatible PO catalog exists and no explicit "
                            "catalog destination default is configured."
                        ),
                    )
                )
                continue
            if not policy.allow_create:
                failures.append(
                    _selection_error(
                        site=site,
                        locale=locale,
                        reason=(
                            f"Configured {source.value} policy does not allow "
                            "creation of a missing catalog."
                        ),
                    )
                )
                continue
            try:
                relative_path = _render_relative_path(
                    policy=policy,
                    framework_type=site.framework_type,
                    locale=locale,
                )
            except ValueError as error:
                failures.append(
                    _selection_error(site=site, locale=locale, reason=str(error))
                )
                continue
            destinations.append(
                POCatalogDestination(
                    locale=locale,
                    domain=policy.domain,
                    layout=policy.layout,
                    relative_path=relative_path,
                    source=source,
                    create_required=True,
                )
            )
        return POCatalogDestinationResolutionResult(
            destinations=tuple(destinations),
            failures=tuple(failures),
        )


def framework_catalog_domain(framework_type: str) -> str | None:
    """Return the conventional existing-catalog domain for one framework.

    Args:
        framework_type:
            Persisted framework key.

    Returns:
        str | None:
            Conventional gettext domain or ``None`` for WordPress layouts.
    """
    normalized = framework_type.strip().lower()
    if normalized == "django":
        return "django"
    if normalized == "flask":
        return "messages"
    return None


def _existing_destination(
    *,
    files: tuple[POFileData, ...],
    locale: str,
    framework_type: str,
) -> POCatalogDestination | None:
    """Return the first deterministic compatible existing catalog.

    Args:
        files:
            Existing discovered PO catalogs.
        locale:
            Locale requiring generation.
        framework_type:
            Persisted framework key.

    Returns:
        POCatalogDestination | None:
            Existing compatible target or ``None``.
    """
    domain = framework_catalog_domain(framework_type)
    compatible = tuple(
        file_data
        for file_data in files
        if file_data.locale == locale
        and (domain is None or Path(file_data.relative_path).stem == domain)
    )
    if not compatible:
        return None
    selected = sorted(compatible, key=lambda item: item.relative_path)[0]
    return POCatalogDestination(
        locale=locale,
        domain="" if domain is None else domain,
        layout="existing",
        relative_path=selected.relative_path,
        source=POCatalogDestinationSource.EXISTING_CATALOG,
        create_required=False,
    )


def _configured_policy(
    *,
    site: RegisteredSite,
    settings: POCatalogDestinationSettings,
) -> tuple[POCatalogDestinationPolicy | None, POCatalogDestinationSource | None]:
    """Resolve explicit policy precedence for one registered site.

    Args:
        site:
            Registered site providing the project override.
        settings:
            Global and framework-specific defaults.

    Returns:
        tuple[POCatalogDestinationPolicy | None, POCatalogDestinationSource | None]:
            Selected policy and its source, or two ``None`` values.
    """
    if site.catalog_destination_override is not None:
        return (
            site.catalog_destination_override,
            POCatalogDestinationSource.PROJECT_OVERRIDE,
        )
    normalized = site.framework_type.strip().lower()
    for item in settings.framework_defaults:
        if item.framework_type.strip().lower() == normalized:
            return item.policy, POCatalogDestinationSource.FRAMEWORK_DEFAULT
    if settings.global_default is not None:
        return settings.global_default, POCatalogDestinationSource.GLOBAL_DEFAULT
    return None, None


def _render_relative_path(
    *,
    policy: POCatalogDestinationPolicy,
    framework_type: str,
    locale: str,
) -> str:
    """Render and validate one project-relative PO catalog path.

    Args:
        policy:
            Explicit destination policy authorizing creation.
        framework_type:
            Framework key available to path rendering.
        locale:
            Locale available to path rendering.

    Returns:
        str:
            Safe normalized project-relative PO path.

    Raises:
        ValueError:
            Raised when template rendering fails or yields an unsafe path.
    """
    try:
        rendered = policy.relative_path_template.format(
            framework=framework_type,
            domain=policy.domain,
            locale=locale,
        )
    except (KeyError, ValueError) as error:
        msg = "Configured catalog path template could not be rendered."
        raise ValueError(msg) from error
    path = PurePosixPath(rendered)
    if (
        path.is_absolute()
        or ".." in path.parts
        or path.suffix != ".po"
        or not path.parts
    ):
        msg = "Configured catalog destination must render a safe relative PO path."
        raise ValueError(msg)
    return str(path)


def _selection_error(
    *,
    site: RegisteredSite,
    locale: str,
    reason: str,
) -> MissingDestinationCatalogError:
    """Build one structured unresolved-destination error.

    Args:
        site:
            Registered project whose target could not be selected.
        locale:
            Unresolved locale.
        reason:
            Concrete failure explanation.

    Returns:
        MissingDestinationCatalogError:
            Structured operator-facing destination failure.
    """
    return MissingDestinationCatalogError(
        framework_type=site.framework_type,
        locale=locale,
        entry_msgid=None,
        evaluated_sources=_EVALUATED_SOURCES,
        reason=reason,
    )
