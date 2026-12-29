"""Which rules, questions and texts count right now.

A data set is one folder pair: `regeln/` (values of the law by year) and the question catalogue (questions,
texts, tips, form lines by year). One comes with the program, newer ones are loaded as signed packages
(updates.py). A request sees one data set from start to end, also when another one is switched on meanwhile
(docs/app/e5b-rule-updates.md).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import cache, wraps
from pathlib import Path

from steuerkern.regeln import regelverzeichnis, use_rules

__all__ = [
    "BUNDLED_VERSION",
    "LEVEL",
    "DataSet",
    "activate",
    "active",
    "bundled",
    "current",
    "per_data_set",
    "using",
]

# Raised with every change of the code that needs other rule or catalogue files than before, or the other way
# round. A package counts only for a program of the same level.
LEVEL = 2
# Date of the rule and catalogue files in this source tree; packages with a later one are newer.
BUNDLED_VERSION = "2026.12.23"


@dataclass(frozen=True, slots=True)
class DataSet:
    version: str
    rules: Path
    catalogue: Path


def bundled() -> DataSet:
    # `regelverzeichnis` outside of any data set: the environment variable or the files of the program.
    with use_rules(None):
        rules = regelverzeichnis()
    return DataSet(BUNDLED_VERSION, rules, Path(__file__).resolve().parent.joinpath("catalogue"))


_active: DataSet | None = None
_pinned: ContextVar[DataSet | None] = ContextVar("opensteuer_data_set", default=None)


def active() -> DataSet:
    """What the program uses for new requests."""
    return _active or bundled()


def current() -> DataSet:
    """What counts here: the data set of this request or calculation, else the active one."""
    return _pinned.get() or active()


def activate(data: DataSet | None) -> None:
    """Switches the program to another data set; None is the one of the program."""
    global _active
    _active = data


@contextmanager
def using(data: DataSet) -> Iterator[DataSet]:
    """Everything inside sees this data set, the engine included."""
    token = _pinned.set(data)
    try:
        with use_rules(data.rules):
            yield data
    finally:
        _pinned.reset(token)


def per_data_set[**P, R](function: Callable[P, R]) -> Callable[P, R]:
    """Keeps the results of a function by its arguments and by the data set it read."""

    @cache
    def kept(data: DataSet, *args: P.args, **kwargs: P.kwargs) -> R:
        with using(data):
            return function(*args, **kwargs)

    @wraps(function)
    def call(*args: P.args, **kwargs: P.kwargs) -> R:
        return kept(current(), *args, **kwargs)

    return call
