"""Renders don't depend on the string hash seed (N-08, migration step 5).

Every example is rendered (static, each scene, animated, draw.io), and both capture sets are
imported, in a fresh interpreter under PYTHONHASHSEED=0 and under one random seed. The random
seed is in the test id and in the failure message, so a failure can be reproduced with
`PYTHONHASHSEED=<seed>`. The bytes must be identical. Marked `seeds`: CI runs it on Linux 3.10 (siphash24) and 3.14 (siphash13) only.
"""
import json
import os
import random
import subprocess
import sys

import pytest

CHILD = r"""
import hashlib, json
from pathlib import Path
from netcasso import api

root = Path("src/netcasso/data/examples")
out = {}
for path in sorted(root.glob("*.yaml")) + sorted((root / "import").glob("*.yaml")):
    spec = api.load_spec(path.read_text(encoding="utf-8"))
    renders = {"static.svg": api.render_svg(spec).svg, "diagram.drawio": api.render_drawio(spec).xml}
    for scene in spec.get("scenes") or []:
        renders[f"scene-{scene['id']}.svg"] = api.render_svg(spec, scene=scene["id"]).svg
    if api.can_animate(spec):
        renders["anim.svg"] = api.render_anim(spec).svg
    for name, text in renders.items():
        out[f"{path.stem}/{name}"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
for folder in ("cisco-cdp", "multivendor-lldp"):
    caps = [api.Capture(p.name, p.read_text(encoding="utf-8")) for p in sorted((root / "import" / folder).glob("*.txt"))]
    r = api.import_captures(caps)
    out[f"import/{folder}"] = hashlib.sha256(json.dumps([r.spec, [n.text for n in r.notes]]).encode()).hexdigest()
print(json.dumps(out, sort_keys=True))
"""

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RANDOM_SEED = random.SystemRandom().randrange(1, 2**32)


def digests(seed):
    env = {**os.environ, "PYTHONHASHSEED": str(seed), "SOURCE_DATE_EPOCH": "0",
           "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-c", CHILD], cwd=REPO, env=env,
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, f"PYTHONHASHSEED={seed}:\n{r.stderr}"
    return json.loads(r.stdout)


@pytest.mark.seeds
@pytest.mark.parametrize("seed", [RANDOM_SEED], ids=lambda s: f"seed-{s}")
def test_renders_do_not_depend_on_hash_seed(seed):
    base, other = digests(0), digests(seed)
    assert len(base) >= 20 and base.keys() == other.keys()
    differ = sorted(k for k in base if base[k] != other[k])
    assert not differ, f"differ between PYTHONHASHSEED=0 and PYTHONHASHSEED={seed}: {differ}"
