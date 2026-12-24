"""Radar around the region's window in map.html (wideClip, pickWideSum, regionAt), run under node; skipped where node is missing."""
import json
import os
import re
import shutil
import subprocess

import pytest

import region

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")

with open(os.path.join(region.ROOT, "map.html"), encoding="utf-8") as f:
    HTML = f.read()
REGIONS = {k: {"home": c["home"], "bounds": region.tiles_bounds(c["tiles"])} for k, c in region.REGIONS.items()}


def run(expr):
    block = re.search(r"// BEGIN radarWide[^\n]*\n(.*?)// END radarWide", HTML, re.S).group(1)
    js = block + "\nconst R = " + json.dumps(REGIONS) + ";\nprocess.stdout.write(JSON.stringify(" + expr + "));"
    return json.loads(subprocess.run([NODE, "-e", js], capture_output=True, text=True, check=True).stdout)


def test_page_scripts_parse():
    for s in re.findall(r"<script>\n(.*?)</script>", HTML, re.S):
        subprocess.run([NODE, "--check", "-"], input=s, text=True, encoding="utf-8", check=True, capture_output=True)


@pytest.mark.parametrize("key", region.WEST["regions"])
def test_clip_hole_is_the_region_window_in_whole_tiles(key):
    X0, X1, Y0, Y1 = region.WEST["tiles"]
    x0, x1, y0, y1 = region.REGIONS[key]["tiles"]
    clip = run("wideClip(%s, R.%s.bounds)" % (json.dumps(region.tiles_bounds(region.WEST["tiles"])), key))
    hole = [tuple(float(v.strip().rstrip("%)")) for v in p.split()) for p in clip.split(",")[6:]]
    w, h = X1 - X0 + 1, Y1 - Y0 + 1
    l, r, t, b = [100 * v for v in ((x0 - X0) / w, (x1 + 1 - X0) / w, (y0 - Y0) / h, (y1 + 1 - Y0) / h)]
    want = [(l, t), (r, t), (r, b), (l, b), (l, t)]
    assert all(abs(p - q) < 1e-3 for a, c in zip(hole, want) for p, q in zip(a, c)) and len(hole) == 5


def test_shared_sum_is_used_only_when_as_complete_and_current_as_the_region_sum():
    pick = lambda own, w: run("pickWideSum(%s, %s, 100000)" % (json.dumps(own), json.dumps(w)))
    full = {"scans": 144, "end_t": 100000}
    assert pick({"scans": 144}, full) == full
    assert pick({"scans": 144}, {"scans": 40, "end_t": 100000}) is None          # still filling
    assert pick({"scans": 144}, {"scans": 144, "end_t": 90000}) is None          # stopped updating
    assert pick(None, full) == full
    assert pick({"scans": 144}, None) is None


def test_region_offered_for_a_click_outside_the_window():
    assert run("regionAt(R, 'pnw', 38.5, -121.5)") == "sierra"
    assert run("regionAt(R, 'pnw', 39.7, -105.0)") == "utco"
    assert run("regionAt(R, 'sierra', 46.8, -114.0)") in ("imw", "pnw")
    assert run("regionAt(R, 'pnw', 53.5, -113.5)") is None                       # Edmonton: no region
