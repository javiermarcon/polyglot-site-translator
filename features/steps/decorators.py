"""Typed Behave decorators shared by feature step implementations."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar, cast

import behave as behave_module  # type: ignore[import-untyped]

StepFunction = TypeVar("StepFunction", bound=Callable[..., object])


def given(pattern: str) -> Callable[[StepFunction], StepFunction]:
    """Build a typed Behave Given decorator.

    Args:
        pattern:
            Natural-language pattern registered as a Given step.

    Returns:
        Callable[[StepFunction], StepFunction]:
            Behave decorator that preserves the registered function type.
    """
    decorator_factory = cast(Callable[[str], object], vars(behave_module)["given"])
    return cast(Callable[[StepFunction], StepFunction], decorator_factory(pattern))


def when(pattern: str) -> Callable[[StepFunction], StepFunction]:
    """Build a typed Behave When decorator.

    Args:
        pattern:
            Natural-language pattern registered as a When step.

    Returns:
        Callable[[StepFunction], StepFunction]:
            Behave decorator that preserves the registered function type.
    """
    decorator_factory = cast(Callable[[str], object], vars(behave_module)["when"])
    return cast(Callable[[StepFunction], StepFunction], decorator_factory(pattern))


def then(pattern: str) -> Callable[[StepFunction], StepFunction]:
    """Build a typed Behave Then decorator.

    Args:
        pattern:
            Natural-language pattern registered as a Then step.

    Returns:
        Callable[[StepFunction], StepFunction]:
            Behave decorator that preserves the registered function type.
    """
    decorator_factory = cast(Callable[[str], object], vars(behave_module)["then"])
    return cast(Callable[[StepFunction], StepFunction], decorator_factory(pattern))
