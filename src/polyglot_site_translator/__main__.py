"""Executable module for the Kivy frontend shell."""

from __future__ import annotations

from typing import Any, cast

from polyglot_site_translator.app import create_kivy_app


def main() -> None:
    """Construct and start the Kivy application through the public factory.

    Returns:
        None:
            The call returns after the Kivy runtime exits.
    """
    cast(Any, create_kivy_app()).run()


if __name__ == "__main__":
    main()
