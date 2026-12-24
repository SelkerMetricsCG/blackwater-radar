"""SNOTEL layer symbol choice in map.html (snMissingKind), run under node; skipped where node is missing."""
import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")


def kind(site, el):
    with open(os.path.join(ROOT, "map.html"), encoding="utf-8") as f:
        html = f.read()
    block = re.search(r"// BEGIN snMissingKind[^\n]*\n(.*?)// END snMissingKind", html, re.S).group(1)
    js = block + "\nprocess.stdout.write(JSON.stringify(snMissingKind(" + json.dumps(site) + ", " + json.dumps(el) + ")));"
    return json.loads(subprocess.run([NODE, "-e", js], capture_output=True, text=True, check=True).stdout)


def test_percent_of_median_shows_even_without_a_current_hourly_reading():
    assert kind({"swe_day": 13.5, "swe_med": 15.0, "swe_pct": 90}, "swe") is None


def test_zero_median_is_median_missing_not_no_reading():
    assert kind({"swe_day": 0.0, "swe_med": 0.0}, "swe") == "med"


def test_a_reading_without_any_median_is_median_missing():
    assert kind({"swe": 4.2}, "swe") == "med"


def test_nothing_at_all_is_no_reading():
    assert kind({}, "swe") == "obs"
    assert kind({}, "depth") == "obs"


def test_precip_uses_the_same_rules():
    assert kind({"wy": 30.0, "wy_med": 25.0, "wy_pct": 120}, "prec") is None
    assert kind({"wy": 0.4, "wy_med": 0.0}, "prec") == "med"


def test_raw_elements_need_their_value():
    assert kind({"depth": 12}, "depth") is None
    assert kind({"soil": {"2": {"m": 20.0, "t": None}}}, "sto") == "obs"


def plot(site_id, wy, stats):
    with open(os.path.join(ROOT, "map.html"), encoding="utf-8") as f:
        html = f.read()
    trk = re.search(r"  const COAST_TRK = [^\n]+\n", html).group(0)
    chart = re.search(r"  function coChart\(.*?\n  }\n", html, re.S).group(0)
    block = re.search(r"// BEGIN snPlot[^\n]*\n(.*?)// END snPlot", html, re.S).group(1)
    js = trk + chart + block + "\nprocess.stdout.write(snPlot(%s, %s, %s));" % tuple(json.dumps(x) for x in (site_id, wy, stats))
    return subprocess.run([NODE, "-e", js], capture_output=True, text=True, check=True, encoding="utf-8").stdout


def hover(html):
    return [p[5] for p in json.loads(re.search(r"data-pts='([^']*)'", html).group(1))]


FLAT = [0] * 365
STATS = {"wy": 2027, "sites": {"A": {"y0": 1981, "med_of": "1991-2020", "med": [635] + FLAT[1:], "min": FLAT, "p10": FLAT,
                                     "p30": FLAT, "p70": [900] + FLAT[1:], "p90": [1000] + FLAT[1:], "max": [2000] + FLAT[1:],
                                     "peak": [183, 3980]},
                               "NEW": {"y0": 2027}}}


def test_plot_shows_published_values_and_leaves_missing_days_as_gaps():
    h = plot("A", {"wy": 2027, "sites": {"A": [0, 12, None, 30, 31]}}, STATS)
    labels = hover(h)
    assert len(labels) == 365
    assert labels[1] == "Oct 2: 1.2 in, median 6.35 in"
    assert labels[2] == "Oct 3: no reading, median 6.35 in"
    assert labels[-1] == "Sep 30: median 6.35 in"
    assert h.count('stroke="#111"') == 2            # two unbroken runs, nothing drawn across Oct 3
    assert "Oct 5: 3.1 in</b>, median 6.35 in" in h and "1991–2020" in h and "since 1981" in h


def test_plot_without_statistics_draws_this_year_only():
    h = plot("NEW", {"wy": 2027, "sites": {"NEW": [0, 5]}}, STATS)
    assert hover(h) == ["Oct 1: 0.0 in", "Oct 2: 0.5 in"]
    assert "no statistics for this station yet" in h and "<path" not in h


def test_no_plot_without_data_and_no_statistics_from_another_water_year():
    assert plot("B", {"wy": 2027, "sites": {}}, STATS) == ""
    assert plot("A", None, STATS) == ""
    assert "median" not in plot("A", {"wy": 2028, "sites": {"A": [0, 5]}}, STATS)
