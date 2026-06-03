"""Unit tests for explicit PO catalog destination resolution."""

from pathlib import Path

import pytest

from polyglot_site_translator.domain.po_processing.models import POFileData
from polyglot_site_translator.domain.site_registry.models import (
    RegisteredSite,
    SiteProject,
)
from polyglot_site_translator.domain.source_audit.catalog_destinations import (
    FrameworkPOCatalogDestinationPolicy,
    POCatalogDestinationPolicy,
    POCatalogDestinationSettings,
    build_catalog_destination_policy,
)
from polyglot_site_translator.services.po_catalog_destination import (
    POCatalogDestinationResolver,
)


def test_existing_compatible_catalog_has_priority_over_configured_defaults() -> None:
    """Resolve an existing catalog before configured creation defaults.

    Returns:
        None:
            Assertions validate existing-catalog priority.
    """
    resolver = POCatalogDestinationResolver()
    existing = _po_file("wp-content/languages/plugins/shop-es.po", locale="es")

    result = resolver.resolve(
        site=_site("wordpress"),
        files=(existing,),
        locales=("es",),
        settings=POCatalogDestinationSettings(
            global_default=_policy("global/{locale}.po"),
        ),
    )

    assert result.failures == ()
    assert result.destinations[0].relative_path == existing.relative_path
    assert result.destinations[0].create_required is False


def test_project_override_has_priority_over_framework_and_global_defaults() -> None:
    """Render the project override before lower-precedence defaults.

    Returns:
        None:
            Assertions validate explicit project precedence.
    """
    resolver = POCatalogDestinationResolver()

    result = resolver.resolve(
        site=_site(
            "wordpress",
            override=_policy("project/{domain}-{locale}.po", domain="shop"),
        ),
        files=(),
        locales=("es",),
        settings=POCatalogDestinationSettings(
            global_default=_policy("global/{locale}.po"),
            framework_defaults=(
                FrameworkPOCatalogDestinationPolicy(
                    framework_type="wordpress",
                    policy=_policy("framework/{locale}.po"),
                ),
            ),
        ),
    )

    assert result.failures == ()
    assert result.destinations[0].relative_path == "project/shop-es.po"
    assert result.destinations[0].create_required is True
    assert result.destinations[0].source == "project_override"


def test_framework_default_has_priority_over_global_default() -> None:
    """Render a framework default before the configured global fallback.

    Returns:
        None:
            Assertions validate framework-level precedence.
    """
    resolver = POCatalogDestinationResolver()

    result = resolver.resolve(
        site=_site("flask"),
        files=(),
        locales=("es",),
        settings=POCatalogDestinationSettings(
            global_default=_policy("global/{locale}.po"),
            framework_defaults=(
                FrameworkPOCatalogDestinationPolicy(
                    framework_type="flask",
                    policy=_policy(
                        "translations/{locale}/LC_MESSAGES/{domain}.po",
                        domain="messages",
                    ),
                ),
            ),
        ),
    )

    assert result.failures == ()
    assert (
        result.destinations[0].relative_path
        == "translations/es/LC_MESSAGES/messages.po"
    )
    assert result.destinations[0].source == "framework_default"


def test_global_default_follows_nonmatching_framework_default() -> None:
    """Render a global fallback after skipping another framework default.

    Returns:
        None:
            Assertions validate the lowest-precedence configured fallback.
    """
    resolver = POCatalogDestinationResolver()

    result = resolver.resolve(
        site=_site("wordpress"),
        files=(),
        locales=("es",),
        settings=POCatalogDestinationSettings(
            global_default=_policy("global/{locale}.po"),
            framework_defaults=(
                FrameworkPOCatalogDestinationPolicy(
                    framework_type="flask",
                    policy=_policy("framework/{locale}.po"),
                ),
            ),
        ),
    )

    assert result.failures == ()
    assert result.destinations[0].relative_path == "global/es.po"
    assert result.destinations[0].source == "global_default"


def test_missing_catalog_without_default_returns_structured_failure() -> None:
    """Report evaluated sources when no configured target exists.

    Returns:
        None:
            Assertions validate structured missing-destination errors.
    """
    resolver = POCatalogDestinationResolver()

    result = resolver.resolve(
        site=_site("wordpress"),
        files=(),
        locales=("es",),
        settings=POCatalogDestinationSettings(),
    )

    assert result.destinations == ()
    assert len(result.failures) == 1
    failure = result.failures[0]
    assert failure.framework_type == "wordpress"
    assert failure.locale == "es"
    assert failure.evaluated_sources == (
        "existing_catalogs",
        "project_override",
        "framework_default",
        "global_default",
    )


def test_default_that_disallows_creation_returns_structured_failure() -> None:
    """Reject a target when its policy forbids catalog creation.

    Returns:
        None:
            Assertions validate the explicit creation gate.
    """
    resolver = POCatalogDestinationResolver()

    result = resolver.resolve(
        site=_site("flask"),
        files=(),
        locales=("es",),
        settings=POCatalogDestinationSettings(
            global_default=_policy("translations/{locale}.po", allow_create=False),
        ),
    )

    assert result.destinations == ()
    assert "does not allow creation" in str(result.failures[0])


def test_unsafe_default_path_returns_structured_failure() -> None:
    """Reject default paths that escape the configured project workspace.

    Returns:
        None:
            Assertions validate relative-path safety enforcement.
    """
    resolver = POCatalogDestinationResolver()

    result = resolver.resolve(
        site=_site("flask"),
        files=(),
        locales=("es",),
        settings=POCatalogDestinationSettings(
            global_default=_policy("../outside/{locale}.po"),
        ),
    )

    assert result.destinations == ()
    assert "safe relative PO path" in str(result.failures[0])


@pytest.mark.parametrize(
    "template",
    (
        "/absolute/{locale}.po",
        "catalog/{locale}.txt",
        "catalog/{unknown}.po",
    ),
)
def test_invalid_default_paths_return_structured_failure(template: str) -> None:
    """Reject absolute, non-PO, and unrenderable configured paths.

    Args:
        template:
            Invalid project-relative path template candidate.

    Returns:
        None:
            Assertions validate controlled template rejection.
    """
    result = POCatalogDestinationResolver.resolve(
        site=_site("flask"),
        files=(),
        locales=("es",),
        settings=POCatalogDestinationSettings(global_default=_policy(template)),
    )

    assert result.destinations == ()
    assert len(result.failures) == 1


@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("layout", ""),
        ("relative_path_template", ""),
        ("domain", 3),
        ("allow_create", "yes"),
    ),
)
def test_policy_builder_rejects_invalid_persistence_values(
    field: str,
    value: object,
) -> None:
    """Reject malformed PO destination values loaded from persistence.

    Args:
        field:
            Policy field replaced with one invalid value.
        value:
            Invalid persistence value.

    Returns:
        None:
            Assertions validate centralized domain policy validation.
    """
    values: dict[str, object] = {
        "layout": "custom",
        "relative_path_template": "languages/{locale}.po",
        "domain": "",
        "allow_create": True,
    }
    values[field] = value

    with pytest.raises((TypeError, ValueError)):
        build_catalog_destination_policy(
            layout=values["layout"],
            relative_path_template=values["relative_path_template"],
            domain=values["domain"],
            allow_create=values["allow_create"],
        )


def test_policy_builder_returns_typed_policy() -> None:
    """Build a valid typed policy from persistence values.

    Returns:
        None:
            Assertions validate centralized policy construction.
    """
    policy = build_catalog_destination_policy(
        layout="custom",
        relative_path_template="languages/{locale}.po",
        domain="shop",
        allow_create=True,
    )

    assert policy == _policy("languages/{locale}.po", domain="shop")


def _policy(
    relative_path_template: str,
    *,
    domain: str = "",
    allow_create: bool = True,
) -> POCatalogDestinationPolicy:
    """Build a compact destination policy fixture.

    Args:
        relative_path_template:
            Relative path template rendered by the resolver.
        domain:
            Optional gettext domain available to template rendering.
        allow_create:
            Whether the policy authorizes missing catalog creation.

    Returns:
        POCatalogDestinationPolicy:
            Typed policy used by one resolver test.
    """
    return POCatalogDestinationPolicy(
        layout="custom",
        relative_path_template=relative_path_template,
        domain=domain,
        allow_create=allow_create,
    )


def _site(
    framework_type: str,
    *,
    override: POCatalogDestinationPolicy | None = None,
) -> RegisteredSite:
    """Build one local-only registered site fixture.

    Args:
        framework_type:
            Framework key used by destination resolution.
        override:
            Optional project-level destination policy.

    Returns:
        RegisteredSite:
            Typed site used by one resolver test.
    """
    return RegisteredSite(
        project=SiteProject(
            id="site-1",
            name="Catalog site",
            framework_type=framework_type,
            local_path="/workspace",
            default_locale="es",
            is_active=True,
            catalog_destination_override=override,
        ),
        remote_connection=None,
    )


def _po_file(relative_path: str, *, locale: str) -> POFileData:
    """Build one discovered PO file fixture.

    Args:
        relative_path:
            Project-relative PO path.
        locale:
            Catalog locale.

    Returns:
        POFileData:
            Typed discovered catalog fixture.
    """
    return POFileData(
        source_path=str(Path("/workspace") / relative_path),
        relative_path=relative_path,
        locale=locale,
        family_key=relative_path,
        nplurals=2,
        entries=(),
    )
