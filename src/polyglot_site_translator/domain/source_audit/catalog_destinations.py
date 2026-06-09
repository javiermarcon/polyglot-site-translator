"""Typed configuration and results for explicit PO catalog destinations."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from polyglot_site_translator.domain.source_audit.errors import (
    POCatalogDestinationSelectionError,
)


class POCatalogDestinationSource(StrEnum):
    """Sources that may select one PO catalog destination.

    Attributes:
        None:
            Enum values are stable report and persistence identifiers.
    """

    EXISTING_CATALOG = "existing_catalog"
    PROJECT_OVERRIDE = "project_override"
    FRAMEWORK_DEFAULT = "framework_default"
    GLOBAL_DEFAULT = "global_default"


@dataclass(frozen=True)
class POCatalogDestinationPolicy:
    """Explicit policy allowed to create one missing PO catalog.

    Attributes:
        layout:
            Stable layout name describing the configured catalog family.
        relative_path_template:
            Project-relative path template rendered with framework, domain,
            and locale values.
        domain:
            Optional gettext domain or WordPress text domain.
        allow_create:
            Whether the policy authorizes missing catalog creation.
    """

    layout: str
    relative_path_template: str
    domain: str = ""
    allow_create: bool = False


@dataclass(frozen=True)
class FrameworkPOCatalogDestinationPolicy:
    """Associate one explicit PO destination default with a framework.

    Attributes:
        framework_type:
            Stable framework key such as ``wordpress`` or ``flask``.
        policy:
            Explicit catalog destination policy for that framework.
    """

    framework_type: str
    policy: POCatalogDestinationPolicy


@dataclass(frozen=True)
class POCatalogDestinationSettings:
    """Global and framework-specific PO destination defaults.

    Attributes:
        global_default:
            Lowest-precedence explicit catalog destination policy.
        framework_defaults:
            Framework defaults evaluated before the global fallback.
    """

    global_default: POCatalogDestinationPolicy | None = None
    framework_defaults: tuple[FrameworkPOCatalogDestinationPolicy, ...] = ()


@dataclass(frozen=True)
class POCatalogDestination:
    """Resolved target for one locale-specific PO catalog.

    Attributes:
        locale:
            Locale receiving generated source-audit entries.
        domain:
            Effective gettext or WordPress text domain.
        layout:
            Stable layout description selected by resolution.
        relative_path:
            Validated project-relative PO catalog path.
        source:
            Existing or configured source that selected the destination.
        create_required:
            Whether persistence must create the missing PO catalog.
    """

    locale: str
    domain: str
    layout: str
    relative_path: str
    source: POCatalogDestinationSource
    create_required: bool


@dataclass(frozen=True)
class POCatalogDestinationResolutionResult:
    """Typed destination-resolution result for source catalog generation.

    Attributes:
        destinations:
            Resolved locale-specific catalog targets.
        failures:
            Structured selection errors for unresolved locales.
    """

    destinations: tuple[POCatalogDestination, ...]
    failures: tuple[POCatalogDestinationSelectionError, ...]


def build_catalog_destination_policy(
    *,
    layout: object,
    relative_path_template: object,
    domain: object,
    allow_create: object,
) -> POCatalogDestinationPolicy:
    """Build one explicit PO destination policy from persistence values.

    Args:
        layout:
            Stable non-empty layout name candidate.
        relative_path_template:
            Non-empty project-relative template candidate.
        domain:
            Optional gettext domain candidate.
        allow_create:
            Explicit catalog-creation gate candidate.

    Returns:
        POCatalogDestinationPolicy:
            Validated typed destination policy.

    Raises:
        TypeError:
            Raised when one persistence value has an invalid type.
        ValueError:
            Raised when one persistence value is empty.
    """
    if not isinstance(layout, str) or layout.strip() == "":
        msg = "Source catalog destination policy requires a non-empty layout."
        raise ValueError(msg)
    if (
        not isinstance(relative_path_template, str)
        or relative_path_template.strip() == ""
    ):
        msg = "Source catalog destination policy requires a relative path template."
        raise ValueError(msg)
    if not isinstance(domain, str):
        msg = "Source catalog destination policy domain must be a string."
        raise TypeError(msg)
    if not isinstance(allow_create, bool):
        msg = "Source catalog destination policy allow_create must be a boolean."
        raise TypeError(msg)
    return POCatalogDestinationPolicy(
        layout=layout,
        relative_path_template=relative_path_template,
        domain=domain,
        allow_create=allow_create,
    )


def build_catalog_destination_policy_from_mapping(
    payload: Mapping[str, object],
    *,
    default_domain: object = None,
    default_allow_create: object = None,
) -> POCatalogDestinationPolicy:
    """Build one PO destination policy from a persistence mapping.

    Args:
        payload:
            Persistence mapping containing policy fields.
        default_domain:
            Domain fallback used by persistence formats that define one.
        default_allow_create:
            Creation fallback used by persistence formats that define one.

    Returns:
        POCatalogDestinationPolicy:
            Validated typed destination policy.

    Raises:
        TypeError:
            Raised when one persistence value has an invalid type.
        ValueError:
            Raised when one persistence value is empty.
    """
    return build_catalog_destination_policy(
        layout=payload.get("layout"),
        relative_path_template=payload.get("relative_path_template"),
        domain=payload.get("domain", default_domain),
        allow_create=payload.get("allow_create", default_allow_create),
    )
