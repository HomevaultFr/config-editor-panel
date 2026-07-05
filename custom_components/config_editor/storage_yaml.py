"""YAML validation helpers for Config Editor Panel."""

from __future__ import annotations

from typing import Any

import yaml
from yaml.nodes import MappingNode, ScalarNode, SequenceNode


class HomeAssistantTagSafeLoader(yaml.SafeLoader):
    """YAML loader that accepts Home Assistant custom tags during validation."""


def _construct_unknown_tag(
    loader: HomeAssistantTagSafeLoader,
    _tag_suffix: str,
    node: yaml.Node,
) -> Any:
    if isinstance(node, ScalarNode):
        return loader.construct_scalar(node)
    if isinstance(node, SequenceNode):
        return loader.construct_sequence(node)
    if isinstance(node, MappingNode):
        return loader.construct_mapping(node)
    return None


HomeAssistantTagSafeLoader.add_multi_constructor("!", _construct_unknown_tag)


def validate_yaml(content: str) -> dict[str, Any]:
    """Validate YAML syntax."""
    try:
        yaml.load(content, Loader=HomeAssistantTagSafeLoader)
    except yaml.YAMLError as err:
        mark = getattr(err, "problem_mark", None)
        if mark is not None:
            line = mark.line + 1
            column = mark.column + 1
            problem = getattr(err, "problem", None) or str(err)
            return {
                "valid": False,
                "error": f"Line {line}, column {column}: {problem}",
                "line": line,
                "column": column,
                "kind": "syntax",
            }
        return {"valid": False, "error": str(err), "line": None, "column": None, "kind": "syntax"}
    return {"valid": True, "error": None}
