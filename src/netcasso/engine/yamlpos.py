"""Line numbers for spec paths (R-20, Phase 3 5.2).

`load(text)` parses YAML once, the way `yaml.safe_load` does (compose, then construct), and also
returns a map from a path such as ("links", 3, "a", "node") to the 1-based line where that item
starts. A mapping entry maps to its key's line; a sequence item to the item's first line. The map
is built after construction, so `<<` merge keys already point at the entries they copied, with
their own lines. `line_of(lines, path)` falls back to the nearest parent that has a line, which is
where a missing key belongs.

Nothing here keeps or returns any text from the document, only positions.
"""
from __future__ import annotations

import yaml


def load(text: str):
    """(data, lines): `data` equals `yaml.safe_load(text)`; `lines` maps path tuples to lines.

    Raises the same yaml errors as safe_load.
    """
    loader = yaml.SafeLoader(text)
    try:
        node = loader.get_single_node()
        data = loader.construct_document(node) if node is not None else None
    finally:
        loader.dispose()
    lines: dict[tuple, int] = {}
    if node is not None:
        lines[()] = node.start_mark.line + 1
        _walk(node, (), lines, set())
    return data, lines


def _walk(node, path, lines, seen):
    # An alias is the anchor's node again, so its items get the anchor's lines. `seen` holds
    # the nodes on the current branch only: it stops a recursive alias, not a repeated one.
    if id(node) in seen:
        return
    seen.add(id(node))
    if isinstance(node, yaml.MappingNode):
        for key, value in node.value:
            if not isinstance(key, yaml.ScalarNode):
                continue
            here = path + (key.value,)
            lines.setdefault(here, key.start_mark.line + 1)
            _walk(value, here, lines, seen)
    elif isinstance(node, yaml.SequenceNode):
        for i, item in enumerate(node.value):
            here = path + (i,)
            lines.setdefault(here, item.start_mark.line + 1)
            _walk(item, here, lines, seen)
    seen.discard(id(node))


def line_of(lines: dict, path) -> int | None:
    """The line of `path`, else of its nearest parent with one, else None."""
    path = tuple(path)
    while True:
        if path in lines:
            return lines[path]
        if not path:
            return None
        path = path[:-1]
