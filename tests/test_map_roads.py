"""Road conditions in map.html: the roadHelpers block and the layer's render code, run under node with a stub map."""
import json
import os
import re
import shutil
import subprocess

import pytest

import roads
from test_roads import ALERTS, PASSES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")

STUB = """
const els = {}, $ = id => els[id] = els[id] || { checked: false, innerHTML: '' };
const REG = { roads: true }, made = [], BASE = '';
const obj = kind => (...a) => { const o = { kind, a, on() { return o; }, bindPopup(h) { o.html = h; }, bindTooltip(t) { o.tip = t; } }; return o; };
const L = { marker: obj('marker'), polyline: obj('line'), divIcon: o => o, layerGroup: () => ({ clearLayers() { made.length = 0; }, addLayer(m) { made.push(m); }, addTo() {} }) };
const map = { on: true, hasLayer() { return true; }, removeLayer() {} };
const hoverPopup = m => { m.hover = true; }, setInterval = () => {};
let served = null; const window = {};
function loadScript(p, ok, bad) { if (served) { window.ROADS = served; ok(); } else bad(); }
"""


def page():
    with open(os.path.join(ROOT, "map.html"), encoding="utf-8") as f:
        return f.read()


def run(expr, layer=False):
    pat = r"// BEGIN roadHelpers[^\n]*\n(.*?)" + (r"// ---------- rivers ----------" if layer else r"// END roadHelpers")
    js = (STUB if layer else "") + re.search(pat, page(), re.S).group(1) + "\nprocess.stdout.write(JSON.stringify((() => { " + expr + " })()));"
    r = subprocess.run([NODE, "-"], input=js, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def data():
    return {"updated_t": 1798131000, "pass_src": "arcgis", "passes": roads.parse_passes(PASSES), "alerts": roads.parse_alerts(ALERTS)}


def test_every_status_the_job_writes_has_a_colour():
    names = run("return ROAD_STATUS.map(s => s[0])")
    assert names == ["closed", "chains", "traction", "snow", "wet", "bare", ""]
    assert run("return [roadStatus('wet')[1], roadStatus(null)[1], roadStatus('zz')[1]]") == ["Wet", "See the report", "See the report"]


def test_pass_card_without_and_with_time():
    p = next(x for x in data()["passes"] if x["id"] == 17)
    h = run("return passCard(%s, 'arcgis')" % json.dumps(p))
    assert re.search(r"Road:</span> <span[^>]*>not reported", h) and "Bare and wet." in h and "No restrictions" in h
    assert re.search(r"Temperature:</span> <span[^>]*>not reported", h) and "Report time: not reported. It can be hours or days old" in h
    h = run("return passCard(%s, 'api')" % json.dumps(dict(p, temp=0, t=1798124400)))
    assert "0°F" in h and "WSDOT report Dec 24, 2026, 7:00 AM PST" in h.replace("\u202f", " ")


def test_text_is_escaped():
    a = {"kind": "incident", "cat": "Slide", "road": "US <2>", "dir": None, "text": "<img src=x onerror=1>", "t": None}
    h = run("return alertCard(%s)" % json.dumps(a))
    assert "<img" not in h and "US &lt;2&gt;" in h and "Time: not reported" in h


def test_layer_draws_everything_and_roadwork_only_when_asked():
    n = run("served = %s; $('lyRoads').onchange({ target: { checked: true } }); const a = made.slice(); $('roadWork').checked = true; $('roadWork').onchange();"
            "return { off: a.length, on: made.length, hover: made.every(m => m.hover && m.html), lines: made.filter(m => m.kind === 'line').length, info: $('rdInfo').innerHTML,"
            " tips: made.map(m => m.tip) }" % json.dumps(data()), layer=True)
    lines = sum("paths" in a for a in data()["alerts"])
    work = [a for a in data()["alerts"] if a["kind"] == "work"]
    assert n["on"] == 16 + 11 + lines and n["lines"] == lines and n["hover"]
    assert n["on"] - n["off"] == len(work) + sum("paths" in a for a in work)
    assert "16 passes" in n["info"] and "Washington State Department of Transportation" in n["info"]
    assert "Snoqualmie Pass I-90: Chains required" in n["tips"] and "can be days old" in n["info"]


def test_missing_file_says_so():
    assert "not available yet" in run("$('lyRoads').onchange({ target: { checked: true } }); return $('rdInfo').innerHTML", layer=True)


def test_panel_place_and_registration():
    h = page()
    assert h.index('data-for="lySnotel"') < h.index('id="lyRoads"') < h.index('id="lyCams"')
    checks = re.search(r"const DEF_CHECKS = \[(.*?)\]", h).group(1)
    assert "'lyRoads'" in checks and "'roadWork'" in checks


def test_the_whole_page_script_parses(tmp_path):
    """a name declared twice stops every layer, and the block tests above cannot see it"""
    js = tmp_path / "page.js"
    js.write_text(max(re.findall(r"<script>(.*?)</script>", page(), re.S), key=len), encoding="utf-8")
    r = subprocess.run([NODE, "--check", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
