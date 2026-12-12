"""Where the package's data lives: the only module that knows (Phase 3, 3.3).

DATA is a Traversable from importlib.resources, so lookups also work if the package is ever
loaded from a zip; for a normal pip install it is a real directory. The schema and the icon
manifest are parsed once, at first import, and shared read-only by every engine module.
"""
import json
from importlib.resources import files

DATA = files("netcasso") / "data"
ICON_DIR = DATA / "icons"
SCHEMA = json.loads((DATA / "schema" / "topology.schema.json").read_text(encoding="utf-8"))
MANIFEST = json.loads((ICON_DIR / "manifest.json").read_text(encoding="utf-8"))
EXAMPLES_DIR = DATA / "examples"


def examples() -> dict:
    """{id: spec text} for the gallery examples (R-08): the top-level `examples/*.yaml`, keyed by
    file stem and sorted. The import captures under `examples/import/` are not gallery entries."""
    found = {f.name[:-5]: f.read_text(encoding="utf-8")
             for f in EXAMPLES_DIR.iterdir() if f.is_file() and f.name.endswith(".yaml")}
    return dict(sorted(found.items()))
