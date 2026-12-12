"""Netcasso: draw and animate network diagrams from a YAML spec.

The public API (`load_spec`, `validate`, `render_svg`, `render_anim`, `render_drawio`,
`can_animate`, `check_text`, `import_captures`, the result types and the errors) lives in `netcasso.api` and is re-exported here.
It is loaded on first use (PEP 562), so `import netcasso` stays light and
`python -m netcasso.engine.<module>` doesn't import the engine twice.
"""

__version__ = "0.1.0.dev0"

_API = frozenset({
    "NetcassoError", "SpecError", "Issue", "Validation", "Render", "SceneSpan", "AnimRender",
    "DrawioRender", "load_spec", "validate", "render_svg", "render_anim", "render_drawio",
    "can_animate", "check_text", "CaptureImportError", "Capture", "Note", "Rejection", "ImportResult",
    "import_captures",
})
__all__ = ["__version__", *sorted(_API)]


def __getattr__(name):
    if name in _API:
        from . import api
        return getattr(api, name)
    raise AttributeError(f"module 'netcasso' has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | _API)
