"""Shared links in map.html (linkFromState / stateFromLink), run under node; skipped where node is missing."""
import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")

# the standard opening for the sierra region, shaped like captureState() in map.html
STD = {
    "base": "topo",
    "checks": {"lyRadar": True, "lySat": False, "lyStations": False, "lySnotel": False, "lyFires": False,
               "fireQuiet": True, "fzBands": False},
    "selects": {"accumSrc": "stations", "fcSel": "qpf_24", "speed": "350", "span": "24"},
    "ranges": {"radarOpacity": "0.6", "satOpacity": "0.85"},
    "stWin": "24", "stMode": "precip", "skiWin": "h24", "buoyMode": "waves", "swLook": "streaks",
    "snMode": "stations", "snEl": "swe", "snWin": "24", "snDepth": "2",
    "views": {"sierra": {"c": [38.5, -119.5], "z": 7}},
}


def run(expr):
    with open(os.path.join(ROOT, "map.html"), encoding="utf-8") as f:
        html = f.read()
    block = re.search(r"// BEGIN mapLink[^\n]*\n(.*?)// END mapLink", html, re.S).group(1)
    js = block + "\nconst STD = " + json.dumps(STD) + ";\nprocess.stdout.write(JSON.stringify(" + expr + "));"
    return json.loads(subprocess.run([NODE, "-e", js], capture_output=True, text=True, check=True).stdout)


def link(state):
    return run("linkFromState(" + json.dumps(state) + ", STD, 'sierra')")


def parse(search):
    return run("stateFromLink(" + json.dumps(search) + ", STD, 'sierra')")


def with_changes(**kw):
    d = json.loads(json.dumps(STD))
    for k, v in kw.items():
        if isinstance(v, dict):
            d[k].update(v)
        else:
            d[k] = v
    return d


def test_sierra_with_precip_stations_makes_a_short_link():
    d = with_changes(checks={"lyStations": True}, views={"sierra": {"c": [39.1, -120.2], "z": 8}})
    assert link(d) == "?r=sierra&on=radar,stations&at=39.100,-120.200,8"


def test_the_short_link_opens_that_map():
    d = parse("?r=sierra&on=radar,stations&at=39.100,-120.200,8")
    assert d["checks"]["lyStations"] is True and d["checks"]["lyRadar"] is True and d["checks"]["lySat"] is False
    assert d["stMode"] == "precip" and d["views"]["sierra"] == {"c": [39.1, -120.2], "z": 8}
    assert d["checks"]["fireQuiet"] is True            # sub-options keep the standard opening


def test_every_setting_survives_the_round_trip():
    d = with_changes(base="sat", checks={"lyRadar": False, "lySnotel": True, "lyFires": True, "fireQuiet": False,
                                         "fzBands": True},
                     selects={"accumSrc": "mrms", "span": "6"}, ranges={"radarOpacity": "0.85"},
                     stWin="72", stMode="snow", skiWin="d7", snMode="both", snEl="new", snWin="48",
                     views={"sierra": {"c": [37.75, -119.6], "z": 11}})
    assert parse(link(d)) == d


def test_link_with_only_the_region_leaves_the_saved_default_in_charge():
    assert parse("?r=sierra") is None and parse("") is None


def test_empty_on_turns_everything_off():
    d = parse("?r=sierra&on=")
    assert not any(v for k, v in d["checks"].items() if k.startswith("ly"))


def test_hand_typed_links_are_forgiving_about_case_and_spaces():
    d = parse("?r=sierra&on=Radar, STATIONS&set=STMODE:snow")
    assert d["checks"]["lyStations"] is True and d["stMode"] == "snow"


def test_junk_in_a_link_is_ignored():
    d = parse("?r=sierra&on=stations,nosuchlayer&at=999,0,8&b=<script>&set=stWin:1;alert(1),evil:1,fireQuiet:2,span:6")
    assert d["checks"]["lyStations"] is True and "lyNosuchlayer" not in d["checks"]
    assert d["views"] == STD["views"] and d["base"] == "topo"
    assert d["stWin"] == "24" and "evil" not in d and d["checks"]["fireQuiet"] is True
    assert d["selects"]["span"] == "6"


def test_switching_region_drops_the_shared_view_and_layers():
    with open(os.path.join(ROOT, "map.html"), encoding="utf-8") as f:
        html = f.read()
    assert re.search(r"\['at', 'b', 'on', 'set'\]\.forEach\(k => u\.searchParams\.delete\(k\)\); u\.searchParams\.set\('r'", html)
