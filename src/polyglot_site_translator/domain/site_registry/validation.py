"""Shared value validation for site registry application boundaries."""

from polyglot_site_translator.domain.site_registry.errors import (
    SiteRegistryValidationError,
)


def require_text(value: str, label: str) -> str:
    """Validate and normalize a mandatory site registry text field.

    Args:
        value:
            User-supplied field value.
        label:
            Human-readable field name for a failure message.

    Returns:
        str:
            Trimmed non-empty field value.

    Raises:
        SiteRegistryValidationError:
            Raised when the normalized value is empty.
    """
    normalized_value = value.strip()
    if normalized_value:
        return normalized_value
    msg = f"{label} must not be empty."
    raise SiteRegistryValidationError(msg)
