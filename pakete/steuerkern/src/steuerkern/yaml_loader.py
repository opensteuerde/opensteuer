"""One YAML loader for all rule and text files.

It uses the C parser of PyYAML where it is installed (six times faster) and rejects repeated keys, of which
plain YAML loading silently keeps only the last one.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import yaml

__all__ = ["load_file", "load_text"]

_Base: type = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


class _UniqueKeyLoader(_Base):
    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        keys = Counter(self.construct_object(key, deep=True) for key, _ in node.value)
        repeated = sorted(str(key) for key, count in keys.items() if count > 1)
        if repeated:
            raise ValueError(f"Repeated keys {repeated} in the mapping at line {node.start_mark.line + 1}")
        return super().construct_mapping(node, deep)


def load_text(text: str) -> Any:
    return yaml.load(text, Loader=_UniqueKeyLoader)


def load_file(path: Path) -> Any:
    return load_text(path.read_text(encoding="utf-8"))
