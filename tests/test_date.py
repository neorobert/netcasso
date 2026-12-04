"""Byline date precedence (migration step 5, ADR 0006).

The first source that is set wins: the `date=` argument (CLI `--date`), then `meta.date`, then
`SOURCE_DATE_EPOCH` (as a UTC date), then today. Each test below sets one source and every source
under it, so it shows that source beats the ones below.
"""
import datetime
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from netcasso import api
from netcasso.api import NetcassoError

REPO = Path(__file__).resolve().parent.parent
EXAMPLES = REPO / "src" / "netcasso" / "data" / "examples"
SCRIPTS = REPO / "skill" / "netcasso" / "scripts"
BYLINE_DATE = re.compile(r"(?:>|·\s+)(\d{4}-\d{2}-\d{2})</text>")

STATIC = EXAMPLES / "fw-ha-lan.yaml"
ANIMATED = EXAMPLES / "fw-ha-failover.yaml"
EPOCH_2026_01_02 = "1767312000"   # 2026-01-02T00:00:00Z


def byline(svg):
    dates = BYLINE_DATE.findall(svg)
    assert len(dates) == 1, dates
    return dates[0]


def load(path, meta_date=None):
    spec = api.load_spec(path.read_text(encoding="utf-8"))
    if meta_date is not None:
        spec["meta"]["date"] = meta_date
    return spec


@pytest.fixture(params=["static", "animated"])
def render(request):
    """(example, function returning the SVG) for the static and the animated byline."""
    if request.param == "static":
        return STATIC, lambda spec, **kw: api.render_svg(spec, **kw).svg
    return ANIMATED, lambda spec, **kw: api.render_anim(spec, **kw).svg


def test_today_when_nothing_is_set(render, monkeypatch):
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    path, fn = render
    before = datetime.date.today().isoformat()
    got = byline(fn(load(path)))
    after = datetime.date.today().isoformat()
    assert got in {before, after}


@pytest.mark.parametrize("epoch,expected", [("0", "1970-01-01"), (EPOCH_2026_01_02, "2026-01-02"),
                                            ("-86400", "1969-12-31")])
def test_source_date_epoch_beats_today(render, monkeypatch, epoch, expected):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", epoch)
    path, fn = render
    assert byline(fn(load(path))) == expected


def test_meta_date_beats_source_date_epoch(render, monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "0")
    path, fn = render
    assert byline(fn(load(path, "2026-01-02"))) == "2026-01-02"


def test_argument_beats_meta_date(render, monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "0")
    path, fn = render
    spec = load(path, "2026-01-02")
    assert byline(fn(spec, date="2026-03-04")) == "2026-03-04"
    assert byline(fn(spec, date=datetime.date(2026, 5, 6))) == "2026-05-06"


def test_unquoted_yaml_date(monkeypatch):
    """`date: 2026-01-02` without quotes loads as a datetime.date: valid, and shown as written."""
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "0")
    text = STATIC.read_text(encoding="utf-8").replace("meta:\n", "meta:\n  date: 2026-01-02\n", 1)
    spec = api.load_spec(text)
    assert spec["meta"]["date"] == datetime.date(2026, 1, 2)
    assert api.validate(spec).ok
    assert byline(api.render_svg(spec).svg) == "2026-01-02"


@pytest.mark.parametrize("bad", ["2026-02-30", "2026-1-2", "02/01/2026", "", 20260102])
def test_bad_meta_date_is_a_validation_error(bad):
    v = api.validate(load(STATIC, bad))
    assert not v.ok
    assert any("meta" in str(e) and "date" in str(e) for e in v.errors), v.errors


def test_bad_source_date_epoch(monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "yesterday")
    with pytest.raises(NetcassoError, match="SOURCE_DATE_EPOCH"):
        api.render_svg(load(STATIC))


@pytest.mark.parametrize("bad", ["2026-02-30", "26-01-02", 20260102, datetime.datetime(2026, 1, 2)])
def test_bad_date_argument(bad):
    with pytest.raises(ValueError):
        api.render_svg(load(STATIC), date=bad)


def test_cli_precedence(tmp_path):
    """--date beats meta.date, which beats SOURCE_DATE_EPOCH, through the documented scripts."""
    env = {**os.environ, "SOURCE_DATE_EPOCH": "0", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    plain = yaml.safe_load(ANIMATED.read_text(encoding="utf-8"))
    dated = {**plain, "meta": {**plain["meta"], "date": "2026-01-02"}}
    for name, spec in (("plain.yaml", plain), ("dated.yaml", dated)):
        (tmp_path / name).write_text(yaml.safe_dump(spec, sort_keys=False), encoding="utf-8", newline="\n")

    def run(script, spec, *extra):
        out = tmp_path / "out.svg"
        r = subprocess.run([sys.executable, str(SCRIPTS / script), str(tmp_path / spec), "-o", str(out), *extra],
                           cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stdout + r.stderr
        return byline(out.read_text(encoding="utf-8"))

    for script in ("render_svg.py", "render_anim_svg.py"):
        assert run(script, "plain.yaml") == "1970-01-01"
        assert run(script, "dated.yaml") == "2026-01-02"
        assert run(script, "dated.yaml", "--date", "2026-03-04") == "2026-03-04"


def test_cli_rejects_bad_date(tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPTS / "render_svg.py"), str(STATIC), "-o",
                        str(tmp_path / "x.svg"), "--date", "2026-02-30"],
                       cwd=tmp_path, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 2 and "YYYY-MM-DD" in r.stderr
    assert not (tmp_path / "x.svg").exists()


def test_engine_never_reads_the_clock():
    """ADR 0006: the API resolves the date; the engine only prints what it is given."""
    for py in (REPO / "src" / "netcasso" / "engine").glob("*.py"):
        text = py.read_text(encoding="utf-8")
        for clock in ("today(", ".now(", "time.time(", "localtime(", "gmtime("):
            assert clock not in text, f"{py.name} calls {clock}"
