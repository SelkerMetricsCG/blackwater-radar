"""Canadian avalanche regions in map.html: the avcan block, run under node; skipped where node is missing."""
import json
import os
import re
import shutil
import subprocess

import pytest

import avcan
from test_avcan import by_name, load

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")

THU_NOON = "2026-12-24T19:00:00Z"
THU_EVE = "2026-12-24T23:10:00Z"      # after the one-day forecasts expired


def page():
    with open(os.path.join(ROOT, "map.html"), encoding="utf-8") as f:
        return f.read()


def js(expr, **data):
    block = re.search(r"// BEGIN avcan[^\n]*\n(.*?)// END avcan", page(), re.S).group(1)
    src = "".join("const %s = %s;\n" % (k, json.dumps(v)) for k, v in data.items()) + block + "\nprocess.stdout.write(JSON.stringify(" + expr + "));"
    r = subprocess.run([NODE, "-"], input=src, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def zone(name):
    d = load()
    return by_name(avcan.features(d["areas"], d["products"], lambda g: True))[name]


def on(fn, p, now):
    return js("%s(p, Date.parse('%s'))" % (fn, now), p=p)


def text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).strip()


def cells(card):
    return [[text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", r)] for r in re.findall(r"<tr>(.*?)</tr>", card)]


def test_card_lists_every_day_and_band_as_published():
    h = on("avcanCard", zone("Coquihalla"), THU_NOON)
    assert cells(h) == [["", "Thursday, Dec 24", "Friday, Dec 25", "Saturday, Dec 26"],
                        ["Alpine", "3 - Considerable", "3 - Considerable", "2 - Moderate"],
                        ["Treeline", "3 - Considerable", "2 - Moderate", "2 - Moderate"],
                        ["Below Treeline", "2 - Moderate", "1 - Low", "1 - Low"]]
    assert "Coquihalla-Harrison-Fraser-Manning-Skagit" in h
    assert re.search(r"issued Wed, Dec 23, \d:00 PM \S+ · expires Thu, Dec 24, \d:00 PM", text(h))
    assert "highest rating for Thursday, Dec 24" in text(h)
    z = zone("Coquihalla")
    assert '<a href="%s" target="_blank" rel="noopener">Avalanche forecast from Avalanche Canada →</a>' % z["url"] in h


def test_partner_agency_gets_the_credit():
    for name, owner in (("Waterton", "Parks Canada"), ("Bow Valley", "Kananaskis")):
        z = zone(name)
        for fn in ("avcanCard", "avcanReadout"):
            h = on(fn, z, THU_NOON)
            assert 'href="%s"' % z["url"] in h and "Avalanche forecast from " + owner in h and "from Avalanche Canada" not in h


def test_the_day_in_force_colours_the_map():
    w = zone("Waterton")                    # High on Tuesday only
    assert on("avcanDay", w, "2026-12-22T12:00:00Z") == 0 and on("avcanStyle", w, "2026-12-22T12:00:00Z")["fillColor"] == "#e32321"
    assert on("avcanDay", w, THU_NOON) == 2 and on("avcanStyle", w, THU_NOON)["fillColor"] == "#ff9933"
    k = zone("Bow Valley")                  # valid to Dec 26: Friday's column takes over on Thursday evening
    assert on("avcanDay", k, THU_EVE) == 1
    assert on("avcanTop", zone("Tutshi"), THU_NOON) == ["considerable", "3 - Considerable"]


def test_expired_forecast_shows_no_rating_and_no_colour():
    z = zone("Coquihalla")
    assert on("avcanState", z, "2026-12-24T22:59:59Z") == "current" and on("avcanState", z, "2026-12-24T23:00:00Z") == "expired"
    assert on("avcanStyle", z, THU_EVE)["fillColor"] == "#888888"
    assert on("avcanTip", z, THU_EVE).endswith(": forecast expired")
    for fn in ("avcanCard", "avcanReadout"):
        t = text(on(fn, z, THU_EVE))
        assert re.search(r"This forecast expired Thu, Dec 24, \d:00 PM", t) and "issued Wed, Dec 23" in t
        assert "Considerable" not in t and "Moderate" not in t and "Avalanche forecast from Avalanche Canada" in t


def test_region_without_a_forecast_is_grey_and_says_so():
    p = {"id": "x"}
    assert on("avcanStyle", p, THU_NOON) == {"color": "#888888", "weight": 1.5, "fillColor": "#888888", "fillOpacity": 0.1}
    for fn in ("avcanCard", "avcanReadout"):
        t = text(on(fn, p, THU_NOON))
        assert "No forecast for this region right now." in t and not re.search(r"Low|Moderate|Considerable|High|Extreme", t)


def test_values_off_the_danger_scale_stay_as_published():
    c = zone("Corner Brook")                # Early Season on Nov 26-28, forecast itself valid to Jan 29
    assert on("avcanTop", c, "2026-11-26T12:00:00Z") == ["earlyseason", "Early Season"]
    assert on("avcanStyle", c, "2026-11-26T12:00:00Z")["fillColor"] == "#888888"
    assert on("avcanTop", c, THU_NOON) is None and on("avcanTip", c, THU_NOON).endswith(": no rating for today")
    h = on("avcanCard", c, THU_NOON)
    assert cells(h)[1] == ["Alpine"] + ["Early Season"] * 3 and "No rating published for today." in h
    t = text(on("avcanCard", dict(c, days=[]), THU_NOON))
    assert "No danger ratings in the current forecast." in t and "expires" in t


def test_readout_is_regional_and_names_all_bands():
    t = text(on("avcanReadout", zone("Akamina"), THU_NOON))
    assert t.startswith("Regional avalanche forecast (Canada) For the region Akamina-Crowsnest South-Flathead-Lizard , not this spot")
    assert "Thursday, Dec 24: Alpine 3 - Considerable · Treeline 3 - Considerable · Below Treeline 2 - Moderate" in t
    assert "issued Wed" in t and "expires Thu" in t


def test_map_credit_names_each_agency_once():
    d = load()
    ca = {"status": "ok", "features": avcan.features(d["areas"], d["products"], lambda g: True)}
    assert text(js("avcanCredits(ca)", ca=ca)) == "Avalanche forecast from Avalanche Canada · Avalanche forecast from Kananaskis · Avalanche forecast from Parks Canada"
    assert "Canada: " in text(js("avcanNote(ca)", ca=ca))
    for bad in ({"status": "unavailable", "features": []}, None):
        assert js("avcanCredits(ca)", ca=bad) == "" and "not available right now" in js("avcanNote(ca)", ca=bad)


RED = '<a href="%s" target="_blank" rel="noopener" style="color:#dc2626;font-weight:700">SPAW In Effect</a>'


def test_warning_shows_its_published_title_in_card_tip_and_readout():
    z = zone("Akamina")
    link = RED % "https://avalanche.ca/spaw"
    card = on("avcanCard", z, THU_NOON)
    assert link in card and card.index(link) < card.index("<table") and link in on("avcanReadout", z, THU_NOON)
    assert text(on("avcanTip", z, THU_NOON)).endswith(": 3 - Considerable · SPAW In Effect")
    assert on("avcanStyle", z, THU_NOON) == on("avcanStyle", dict(z, warnings=[]), THU_NOON)
    for fn in ("avcanCard", "avcanReadout", "avcanTip"):
        assert "SPAW" not in on(fn, zone("Coquihalla"), THU_NOON)              # not in the warning
    own = dict(z, warnings=[dict(z["warnings"][0], url=None)])
    assert RED % z["url"] in on("avcanCard", own, THU_NOON)
    assert "Special Public Avalanche Warning in effect" in on("avcanCard", dict(z, warnings=[{"type": "spaw", "title": None, "url": None}]), THU_NOON)


def test_ended_warning_is_gone_and_one_in_force_outlives_the_forecast():
    z = zone("Akamina")
    ended = dict(z, warnings=[dict(z["warnings"][0], end=THU_NOON)])
    for fn in ("avcanCard", "avcanReadout", "avcanTip"):
        assert "SPAW" not in on(fn, ended, THU_NOON) and "SPAW" in on(fn, ended, "2026-12-24T18:59:59Z")
        assert "expired" in on(fn, z, THU_EVE) and "SPAW In Effect" in on(fn, z, THU_EVE)
        assert "SPAW In Effect" in on(fn, {"id": "x", "warnings": z["warnings"]}, THU_NOON)


def test_warning_from_an_old_copy_says_when_it_was_fetched():
    z = zone("Akamina")
    for fn in ("avcanCard", "avcanReadout", "avcanTip"):
        at = lambda now: text(js("%s(p, Date.parse('%s'), Date.parse('%s'))" % (fn, now, THU_NOON), p=z))
        assert "as of" not in at("2026-12-24T20:30:00Z")
        assert re.search(r"SPAW In Effect \(as of Thu, Dec 24, \d\d:00 PM \S+\)", at("2026-12-24T21:30:00Z"))


def test_every_level_has_its_colour_and_names_are_escaped():
    assert js("AVCAN_SCALE.map(avcanColor)") == ["#55b64f", "#f4e500", "#ff9933", "#e32321", "#231f20"]
    z = dict(zone("Coquihalla"), name="<img src=x>", owner="<b>", url="javascript:alert(1)")
    for fn in ("avcanCard", "avcanReadout"):
        h = on(fn, z, THU_NOON)
        assert "<img" not in h and "javascript:" not in h


LAYER_STUB = """
const els = {}, $ = id => els[id] = els[id] || { checked: false, innerHTML: '', textContent: '' };
const attr = new Set(), shown = new Set(), geo = o => { const l = { o, data: [], addTo() { shown.add(l); return l; }, clearLayers() { l.data = []; }, addData(d) { l.data.push(...d.features); }, setStyle() {} }; return l; };
const L = { geoJSON: (d, o) => geo(o) };
const map = { hasLayer: l => shown.has(l), removeLayer: l => shown.delete(l), attributionControl: { addAttribution: s => attr.add(s), removeAttribution: s => attr.delete(s) } };
const setInterval = () => {}, window = {}; let served = null;
function loadScript(p, ok, bad) { if (served) { window.AVALANCHE = served; ok(); } else bad(); }
"""


def layer(reg, served):
    src = re.search(r"  // BEGIN avcan.*?(?=\n  // ---------- USBR)", page(), re.S).group(0)
    code = LAYER_STUB + "const REG = %s;\n" % json.dumps(reg) + src + """
served = %s; const t = v => { $('lyAvy').checked = v; $('lyAvy').onchange({ target: $('lyAvy') }); return { us: avyLayer.data.length, ca: avcanLayer.data.length, on: [avyLayer, avcanLayer].map(l => shown.has(l)), attr: [...attr].join('|') }; };
process.stdout.write(JSON.stringify({ title: $('avyTitle').textContent, on: t(true), info: $('avyInfo').innerHTML, off: t(false) }));""" % json.dumps(served)
    r = subprocess.run([NODE, "-"], input=code, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_one_checkbox_draws_both_and_the_credit_follows_it():
    d = load()
    us = {"type": "Feature", "geometry": None, "properties": {"name": "Stevens", "center": "NWAC", "danger_level": 4, "link": "https://nwac.us"}}
    g = {"updated_t": 1, "features": [us], "ca": {"status": "ok", "features": avcan.features(d["areas"], d["products"], lambda x: True)}}
    r = layer({"avy": "NWAC", "avcan": True}, g)
    assert r["title"] == "Avalanche forecast (US + Canada)"
    assert (r["on"]["us"], r["on"]["ca"], r["on"]["on"]) == (1, 6, [True, True]) and "Avalanche forecast from Parks Canada" in r["on"]["attr"]
    assert "Avalanche forecast from Avalanche Canada" in r["info"] and "NWAC" in r["info"]
    assert r["off"]["on"] == [False, False] and r["off"]["attr"] == ""
    r = layer({"avy": "NWAC", "avcan": True}, {"updated_t": 1, "features": [us]})       # a file from before this layer
    assert (r["on"]["us"], r["on"]["ca"], r["on"]["attr"]) == (1, 0, "") and "Canadian forecasts are not available" in r["info"]


def test_other_regions_look_as_before():
    us = {"type": "Feature", "geometry": None, "properties": {"name": "Tahoe", "center": "SAC", "danger_level": 2, "link": "https://x"}}
    r = layer({}, {"updated_t": 1, "features": [us]})
    assert r["title"] == "" and r["on"]["attr"] == "" and "Canad" not in r["info"] and "US:" not in r["info"]
