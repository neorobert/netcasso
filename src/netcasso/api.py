"""The public API: functions that take data and return data (Phase 3, 3.2; ADR 0002).

None of these functions prints, exits, opens a path or writes a file. Each one deep-copies the
spec it is given, because the renderers modify their input (E2). Errors are `SpecError`, whose
message never quotes the input beyond a line and column (N-03).

The byline date is resolved here, never in the engine (ADR 0006): the `date=` argument, then
`meta.date`, then `SOURCE_DATE_EPOCH` (as a UTC date), then today.

The importer takes captures as text (`Capture(name, text)`) and never opens a path. Their order
doesn't matter (ADR 0008).

Not here yet, added with the migration step that builds them: `raster_ready=` (step 10), and the
size and alias limits of `load_spec` (N-13).
"""
from __future__ import annotations

import copy
import datetime
import os
from dataclasses import dataclass

import yaml

from .engine import import_neighbors as _import, render_anim_svg, render_drawio as _drawio
from .engine import render_svg as _svg, validate as _validate

__all__ = [
    "NetcassoError", "SpecError", "Issue", "Validation", "Render", "SceneSpan", "AnimRender",
    "DrawioRender", "load_spec", "validate", "render_svg", "render_anim", "render_drawio",
    "can_animate", "CaptureImportError", "Capture", "Note", "Rejection", "ImportResult",
    "import_captures",
]


class NetcassoError(Exception):
    """Base class of the errors this package raises."""


class SpecError(NetcassoError):
    """The spec can't be read, isn't valid, or can't be rendered as asked.

    `issues` holds the validation errors when there are any; it is empty for a YAML error.
    """

    def __init__(self, message: str, issues: tuple[Issue, ...] = ()):
        super().__init__(message)
        self.issues = tuple(issues)


class CaptureImportError(NetcassoError):
    """import_captures was given nothing to import (no capture and no CSV text)."""


@dataclass(frozen=True)
class Issue:
    """One validation error or warning. `path` and `line` are filled in later (m5)."""
    message: str
    path: str | None = None
    line: int | None = None

    def __str__(self) -> str:
        return self.message


@dataclass(frozen=True)
class Validation:
    errors: tuple[Issue, ...]
    warnings: tuple[Issue, ...]

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass(frozen=True)
class Render:
    svg: str
    warnings: tuple[str, ...]
    background: str                      # the theme's background colour, for the PNG path


@dataclass(frozen=True)
class SceneSpan:
    id: str
    caption: str
    t0: float
    t1: float


@dataclass(frozen=True)
class AnimRender:
    svg: str
    scenes: tuple[SceneSpan, ...]
    loop_s: float
    notes: tuple[str, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class DrawioRender:
    xml: str
    pages: int
    warnings: tuple[str, ...]


def load_spec(text: str) -> dict:
    """Parse YAML text into a spec dict. An empty document gives {}."""
    try:
        spec = yaml.safe_load(text)
    except yaml.MarkedYAMLError as e:     # its str() quotes the source line: keep only the position
        mark = e.problem_mark or e.context_mark
        where = f"line {mark.line + 1}, column {mark.column + 1}: " if mark else ""
        raise SpecError(f"YAML error at {where}{e.problem or e.context or 'cannot parse'}") from None
    except yaml.YAMLError:
        raise SpecError("YAML error: cannot parse") from None
    if spec is None:
        return {}
    if not isinstance(spec, dict):
        raise SpecError(f"the top level is a {type(spec).__name__}, not a mapping")
    return spec


def validate(spec: dict) -> Validation:
    errors, warnings = _validate.check(copy.deepcopy(spec))
    return Validation(tuple(Issue(e) for e in errors), tuple(Issue(w) for w in warnings))


def _checked(spec: dict) -> dict:
    """A deep copy of a valid spec, or SpecError with the issues."""
    spec = copy.deepcopy(spec)
    errors, _ = _validate.check(spec)
    if errors:
        raise SpecError(f"spec has {len(errors)} error(s)", tuple(Issue(e) for e in errors))
    return spec


def can_animate(spec: dict) -> bool:
    """True when the spec has flows or a scene with changes, so render_anim has something to play."""
    return bool(spec.get("flows") or any(s.get("changes") for s in spec.get("scenes") or []))


_EPOCH = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)


def _byline_date(date, spec: dict) -> str:
    """The date the byline shows, YYYY-MM-DD: the first source that is set (ADR 0006).

    1. `date` (the API's `date=`, the CLI's `--date`): a `datetime.date` or a YYYY-MM-DD string;
    2. `meta.date`: a string, or a YAML date when it was written unquoted;
    3. `SOURCE_DATE_EPOCH`, seconds since 1970-01-01 UTC (an empty value counts as unset);
    4. today's local date.
    """
    if date is not None:
        if type(date) is datetime.date:
            return date.isoformat()
        if isinstance(date, str):
            try:
                if len(date) == 10:
                    return datetime.date.fromisoformat(date).isoformat()
            except ValueError:
                pass
        raise ValueError("date must be a datetime.date or a YYYY-MM-DD string")
    when = (spec.get("meta") or {}).get("date")
    if type(when) is datetime.date:
        return when.isoformat()
    if when:                              # validated already: a real YYYY-MM-DD day
        return when
    epoch = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    if epoch:
        try:
            seconds = int(epoch)
        except ValueError:
            raise NetcassoError("SOURCE_DATE_EPOCH must be an integer number of seconds") from None
        # timedelta, not fromtimestamp: negative values fail with fromtimestamp on Windows
        return (_EPOCH + datetime.timedelta(seconds=seconds)).date().isoformat()
    return datetime.date.today().isoformat()


def render_svg(spec: dict, *, scene: str | None = None,
               date: str | datetime.date | None = None) -> Render:
    spec = _checked(spec)
    svg, _layout, warnings = _svg.render(spec, scene, byline_date=_byline_date(date, spec))
    background = _svg.THEMES[(spec.get("meta") or {}).get("theme", "light")]["bg"]
    return Render(svg, tuple(warnings), background)


def render_anim(spec: dict, *, date: str | datetime.date | None = None) -> AnimRender:
    spec = _checked(spec)
    if not can_animate(spec):
        raise SpecError("nothing to animate (no flows and no scene changes)")
    byline_date = _byline_date(date, spec)
    svg, plan, loop_s, notes, warnings = render_anim_svg.build(spec, byline_date=byline_date)
    scenes = tuple(SceneSpan(s["id"], s.get("caption", ""), t0, t1) for s, t0, t1 in plan)
    return AnimRender(svg, scenes, loop_s, tuple(notes), tuple(warnings))


def render_drawio(spec: dict, *, scenes: bool = True) -> DrawioRender:
    spec = _checked(spec)
    xml, pages, warnings = _drawio.build(spec, with_scenes=scenes)
    return DrawioRender(xml, pages, tuple(warnings))


@dataclass(frozen=True)
class Capture:
    """One device's CLI output: a pasted text or a file's content. `name` is the slot or file
    name; it names the capture in rejections, and its stem is the hostname when the text has
    no prompt or config hostname."""
    name: str
    text: str


@dataclass(frozen=True)
class Note:
    """Something in an import to review (R-06).

    kind: one-sided, guessed-vendor, port-conflict, parallel, shared-segment or duplicate-hostname.
    device: the node id in the spec (None if the node isn't in it); port: the short interface
    name, or None.
    """
    kind: str
    device: str | None
    port: str | None
    text: str

    def __str__(self) -> str:
        return self.text


@dataclass(frozen=True)
class Rejection:
    """An input that was not imported (R-07): a capture, or a CSV line ("CSV line 3")."""
    name: str
    reason: str
    hint: str

    def __str__(self) -> str:
        return f"{self.name}: {self.reason}. {self.hint}"


@dataclass(frozen=True)
class ImportResult:
    spec: dict | None                    # None when nothing could be imported
    notes: tuple[Note, ...]
    rejected: tuple[Rejection, ...]
    summary: str


def import_captures(captures, *, csv_text: str | None = None, anonymize: bool = False,
                    keep_domain: bool = False, endpoints: bool = True,
                    title: str | None = None) -> ImportResult:
    """A spec from CDP/LLDP captures and configs (`Capture` objects) and an optional CSV link
    list (`a,a_port,b,b_port[,kind]` rows, as text).

    Captures are sorted by hostname first, so their order doesn't change the result. A capture
    with nothing recognisable, an empty one, or a bad CSV row goes to `rejected`; the rest still
    import. Raises CaptureImportError when there is no capture and no CSV text at all.
    """
    captures = list(captures)
    if not captures and not csv_text:
        raise CaptureImportError("nothing to import: give at least one capture or CSV text")
    spec, summary, notes, rejected = _import.build(
        [(c.name, c.text) for c in captures], csv_text=csv_text, anonymize=anonymize,
        keep_domain=keep_domain, endpoints=endpoints, title=title)
    return ImportResult(_import.plain(spec) if spec is not None else None,
                        tuple(Note(*n) for n in notes), tuple(Rejection(*r) for r in rejected), summary)
