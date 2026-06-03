"""Explicit source-audit domain errors."""

from __future__ import annotations


class SourceAuditError(ValueError):
    """Base error raised by source-audit workflows.

    Attributes:
        None:
            This error exposes only the inherited exception message.
    """


class SourceAuditScanError(SourceAuditError):
    """Error raised when a scanner cannot parse or read a source file.

    Attributes:
        None:
            This error exposes only the inherited exception message.
    """


class POCatalogDestinationSelectionError(SourceAuditError):
    """Report why source generation could not select one PO destination.

    Attributes:
        framework_type:
            Framework key evaluated by destination resolution.
        locale:
            Locale that requires a catalog destination.
        entry_msgid:
            Optional source entry associated with the selection request.
        evaluated_sources:
            Ordered configuration sources evaluated by the resolver.
        reason:
            Concrete explanation suitable for operator-facing reporting.
    """

    def __init__(
        self,
        *,
        framework_type: str,
        locale: str,
        entry_msgid: str | None,
        evaluated_sources: tuple[str, ...],
        reason: str,
    ) -> None:
        """Store structured destination-selection failure details.

        Args:
            framework_type:
                Framework key evaluated by destination resolution.
            locale:
                Locale that requires a catalog destination.
            entry_msgid:
                Optional source entry associated with the request.
            evaluated_sources:
                Ordered configuration sources evaluated by the resolver.
            reason:
                Concrete failure explanation.

        Returns:
            None:
                Structured error state is initialized.
        """
        self.framework_type = framework_type
        self.locale = locale
        self.entry_msgid = entry_msgid
        self.evaluated_sources = evaluated_sources
        self.reason = reason
        msgid_detail = "" if entry_msgid is None else f", msgid={entry_msgid!r}"
        sources = ", ".join(evaluated_sources)
        super().__init__(
            f"PO catalog destination selection failed for framework="
            f"{framework_type!r}, locale={locale!r}{msgid_detail}: {reason} "
            f"Evaluated sources: {sources}."
        )


class MissingDestinationCatalogError(POCatalogDestinationSelectionError):
    """Report absence of an existing or explicitly configured PO destination.

    Attributes:
        None:
            Structured attributes are inherited from the parent error.
    """
