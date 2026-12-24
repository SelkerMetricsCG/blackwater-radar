"""roads.py: parsing WSDOT's answers (recorded 2026-12-24) and the word rules that pick a marker's colour."""
import json
import os
import urllib.error

import pytest

import region
import roads

with open(os.path.join(os.path.dirname(__file__), "fixtures", "wsdot_2026-12-24.json"), encoding="utf-8") as f:
    FIX = json.load(f)
PASSES = json.dumps(FIX["passes"])
ALERTS = [json.dumps(a) for a in FIX["alerts"]]
API = json.dumps([{"DateUpdated": "/Date(1798124400000-0800)/", "ElevationInFeet": 3022, "Latitude": 47.4, "Longitude": -121.4,
                   "MountainPassId": 11, "MountainPassName": "Snoqualmie Pass I-90",
                   "RestrictionOne": {"RestrictionText": "No restrictions", "TravelDirection": "Eastbound"},
                   "RestrictionTwo": {"RestrictionText": "No restrictions", "TravelDirection": "Westbound"},
                   "RoadCondition": "Bare and dry", "TemperatureInFahrenheit": 0, "TravelAdvisoryActive": True, "WeatherCondition": ""}])
HEAVY = "Traction Tires Required, Chains required on Vehicles over 10,000 gross vehicle weight.  Oversize Vehicles Prohibited."
AWD = "Chains required on all vehicles except all wheel drive, Oversize Vehicles Prohibited."


@pytest.mark.parametrize("road, rules, want", [
    ("Compact snow and ice", [AWD, AWD], "chains"),
    ("Compact snow and ice", [HEAVY, HEAVY], "traction"),                     # cars need traction tires, only trucks chains
    ("Bare and dry", ["No restrictions", AWD], "chains"),                    # one direction is enough
    ("Bare & wet", ["Traction Tires Advised, Oversize Vehicles Prohibited."], "wet"),       # advised is not required
    ("Bare and wet, frost in places", ["No restrictions"], "snow"),
    ("The road is bare and dry.", [], "bare"),
    ("Bare and dry, no snow or ice.", [], "bare"),
    ("No chains required. Bare and wet.", [], "wet"),
    ("", ["Closed for the season"], "closed"),
    ("SR 20 North Cascades Highway is closed for the winter", [None, None], "closed"),
    ("US 2 is closed in both directions", [], "closed"),
    ("Compact snow. The road to Artist Point is closed.", [], "snow"),        # a side road, not the highway
    ("Pass will be closed at 8 PM. Compact snow.", [], "snow"),               # not closed yet
    ("Notice: service vehicles working", [], None),                          # 'ice' inside a word
    (None, ["No restrictions"], None),
])
def test_status_words(road, rules, want):
    assert roads.status(road, rules) == want


def test_passes_keep_wsdots_text():
    p = {x["id"]: x for x in roads.parse_passes(PASSES)}
    assert len(p) == 16
    s = p[11]
    assert (s["name"], s["elev"], s["road"], s["weather"]) == ("Snoqualmie Pass I-90", 3022, "Compact snow and ice", "Snowing")
    assert s["rules"] == [["Eastbound", AWD], ["Westbound", AWD]] and s["status"] == "chains"
    assert s["temp"] is None and s["t"] is None                               # the keyless service has neither
    assert s["link"].endswith("/mountainpasses/snoqualmie")
    assert p[12]["status"] == "traction" and p[8]["status"] == "wet" and p[3]["status"] == "closed"
    assert p[17]["road"] is None and p[17]["weather"] == "Bare and wet." and p[17]["status"] is None    # never guessed from weather
    assert p[14]["rules"] == [["Eastbound", None], ["Westbound", None]]
    lat0, lat1, lon0, lon1 = region.bbox()
    assert all(lat0 < x["lat"] < lat1 and lon0 < x["lon"] < lon1 for x in p.values())


def test_alert_kinds_times_and_geometry():
    a = {x["id"]: x for x in roads.parse_alerts(ALERTS)}
    assert 728482 not in a                                                    # rest area
    assert {i: a[i]["kind"] for i in (731693, 692593, 727460, 698412, 725203, 731950, 728151)} == {
        731693: "incident", 692593: "work", 727460: "report", 698412: "closed", 725203: "work", 731950: "incident", 728151: "closed"}
    assert (a[727460]["status"], a[727457]["status"], a[727467]["status"]) == ("snow", "bare", "snow")
    assert a[731958]["t"] == 1798123217                                        # 2026-12-24 14:40 UTC, 6:40 PST
    assert a[727460]["text"] == "I-90 FROM SR 904 TO US 195: The road is snow covered."
    assert a[727460]["at"] == [47.54188, -117.63526]
    assert a[731950]["paths"][0][0][0] > 40 and "at" not in a[731950]         # [lat, lon] for Leaflet
    assert "<" not in a[725203]["text"] and "project webpage" in a[725203]["text"]


def test_plain_text():
    assert roads.plain('Closed.<br/><br/>See <a href="https://x.y">the page</a> &amp; wait.') == "Closed.\nSee the page & wait."
    assert roads.plain("") is None


def test_arcgis_errors_are_not_empty_data():
    with pytest.raises(ValueError):
        roads.features('{"error": {"code": 500, "message": "down"}}')
    with pytest.raises(ValueError):
        roads.features('{"features": [], "exceededTransferLimit": true}')


def feed(api=API):
    def fetch(url):
        if url.startswith("https://wsdot.wa.gov/"):
            if isinstance(api, Exception):
                raise api
            return api
        return PASSES if "MtPass" in url else ALERTS[roads.ALERT_URLS.index(url)]
    return fetch


def load(d):
    s = (d / "roads.js").read_text(encoding="utf-8")
    return json.loads(s[len("window.ROADS = "):].rstrip().rstrip(";"))


def test_build_without_a_code(tmp_path, monkeypatch):
    monkeypatch.delenv("WSDOT_ACCESS_CODE", raising=False)
    monkeypatch.setattr(roads, "fetch", feed(AssertionError("the API must not be called")))
    lines = []
    assert roads.build(lines.append, str(tmp_path)) == 16 + 11
    d = load(tmp_path)
    assert d["pass_src"] == "arcgis" and len(d["passes"]) == 16 and "no WSDOT_ACCESS_CODE" in lines[0]


def test_build_with_a_code_adds_temperature_and_time(tmp_path, monkeypatch):
    monkeypatch.setenv("WSDOT_ACCESS_CODE", "test-code")
    monkeypatch.setattr(roads, "fetch", feed())
    roads.build(lambda m: None, str(tmp_path))
    d = load(tmp_path)
    assert d["pass_src"] == "api"
    assert (d["passes"][0]["temp"], d["passes"][0]["t"], d["passes"][0]["weather"]) == (0, 1798124400, None)


def test_a_failing_api_falls_back_and_never_logs_the_code(tmp_path, monkeypatch):
    monkeypatch.setenv("WSDOT_ACCESS_CODE", "test-code")
    err = urllib.error.HTTPError(roads.API_URL % "test-code", 401, "no: test-code", {}, None)
    monkeypatch.setattr(roads, "fetch", feed(err))
    lines = []
    roads.build(lines.append, str(tmp_path))
    assert load(tmp_path)["pass_src"] == "arcgis"
    assert "HTTPError 401" in lines[0] and "test-code" not in " ".join(lines)


def test_a_failed_alert_request_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.delenv("WSDOT_ACCESS_CODE", raising=False)
    monkeypatch.setattr(roads, "fetch", lambda url: PASSES if "MtPass" in url else '{"error": {"message": "down"}}')
    with pytest.raises(ValueError):
        roads.build(lambda m: None, str(tmp_path))
    assert not (tmp_path / "roads.js").exists()                               # the site keeps the previous file


def test_other_regions_do_nothing(monkeypatch):
    monkeypatch.setattr(region, "KEY", "sierra")
    assert roads.build() == 0
    assert [k for k, c in region.REGIONS.items() if c.get("wsdot")] == ["pnw"]
