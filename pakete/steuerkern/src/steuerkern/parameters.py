"""Statutory parameters of one assessment year (`regeln/<year>/<topic>.yaml`).

Every value is read from a rule file with its citation and review state; code never holds a tax figure.
A year without a folder is not computed (`RegelJahrFehlt`), and a missing key is an error, never 0.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from steuerkern.regeln import (
    FileState,
    RegelFehler,
    RegelJahrFehlt,
    file_state,
    regelverzeichnis,
    schema_pruefen,
)
from steuerkern.yaml_loader import load_file

__all__ = ["Parameter", "ParameterMissing", "Parameters", "load_parameters"]

ParameterValue = Decimal | tuple[Decimal, ...] | dict[str, "ParameterValue"]


class ParameterMissing(RegelFehler):
    """A rule file or key that a calculation needs does not exist for the year."""


@dataclass(frozen=True, slots=True)
class Parameter:
    key: str
    value: ParameterValue
    unit: str
    citation: str
    source: str
    checked: bool


def _convert(raw: object, where: str) -> ParameterValue:
    if isinstance(raw, str):
        return Decimal(raw)
    if isinstance(raw, list):
        converted = tuple(_convert(item, where) for item in raw)
        if not all(isinstance(item, Decimal) for item in converted):
            raise ParameterMissing(f"{where}: lists may hold numbers only")
        return converted  # type: ignore[return-value]
    if isinstance(raw, dict):
        return {str(k): _convert(v, where) for k, v in raw.items()}
    raise ParameterMissing(f"{where}: values must be strings, lists or maps, got {type(raw).__name__}")


@dataclass(frozen=True, slots=True)
class Parameters:
    year: int
    items: dict[str, Parameter]

    def get(self, key: str) -> Parameter:
        """Parameter by `<topic>.<name>`; raises `ParameterMissing` if the year does not define it."""
        try:
            return self.items[key]
        except KeyError:
            raise ParameterMissing(f"Parameter {key} is not defined for {self.year}") from None


def load_parameters(year: int, directory: Path | None = None) -> Parameters:
    """Loads all parameter files of a year (every `*.yaml` except files with their own schema)."""
    root = directory if directory is not None else regelverzeichnis()
    folder = root.joinpath(str(year))
    if not folder.is_dir():
        raise RegelJahrFehlt(year, root)
    files = (root.joinpath("schema", "parameters.schema.json"), *sorted(folder.glob("*.yaml")))
    return Parameters(year=year, items=dict(_read(year, root, file_state(*files))))


@lru_cache(maxsize=32)
def _read(year: int, root: Path, state: FileState) -> dict[str, Parameter]:
    schema, *paths = (path for path, _, _ in state)
    items: dict[str, Parameter] = {}
    for path in paths:
        if root.joinpath("schema", f"{path.stem}.schema.json").is_file():
            continue
        data = load_file(path)
        schema_pruefen(data, schema, str(path))
        if data["year"] != year or data["topic"] != path.stem:
            raise ParameterMissing(f"{path}: year/topic do not match the file path")
        for name, entry in data["parameters"].items():
            key = f"{data['topic']}.{name}"
            items[key] = Parameter(
                key=key,
                value=_convert(entry["value"], f"{path}:{name}"),
                unit=entry["unit"],
                citation=entry["citation"],
                source=entry["source"],
                checked=entry["checked"],
            )
    return items
