"""avcan.py and avalanche.py: the Canadian block next to the US zones, on trimmed real answers of the keyed API."""
import copy
import io
import json
import os
import urllib.error

import pytest

import avalanche
import avcan
import region
from snow import archive, avyproducts

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "avcan_2026-12-24.json")
KEY = "not-a-real-key"
US = {"type": "FeatureCollection", "features": [{"id": 1130, "type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[[-121, 47.5], [-121, 47.6], [-121.1, 47.6], [-121, 47.5]]]},
      "properties": {"name": "Stevens Pass", "danger": "high", "danger_level": 4, "color": "#e32321", "center_id": "NWAC", "start_date": "a", "end_date": "b", "warning": {"product": None}}}]}


def load():
    with open(FIX, encoding="utf-8") as f:
        return json.load(f)


def by_name(feats):
    return {f["properties"]["name"].split("-")[0]: f["properties"] for f in feats}


class Net:
    """answers by URL; an exception instance is raised"""
    def __init__(self, **answers):
        d = load()
        self.answers = {"map-layer": US, "areas": d["areas"], "products": d["products"], **answers}
        self.asked = []

    def __call__(self, req, timeout=None):
        name = req.full_url.rsplit("/", 1)[1]
        self.asked.append(req)
        a = self.answers[name]
        if isinstance(a, Exception):
            raise a
        return io.BytesIO(json.dumps(a).encode())


@pytest.fixture
def run(tmp_path, monkeypatch):
    def go(net, key=KEY, reg="pnw"):
        monkeypatch.setattr(region, "KEY", reg)
        monkeypatch.setattr(avalanche, "OUT", str(tmp_path / "avalanche.js"))
        monkeypatch.setattr(avalanche, "_LAST", {"features": None})
        monkeypatch.setattr(avcan.time, "sleep", lambda s: None)
        monkeypatch.setattr("urllib.request.urlopen", net)
        monkeypatch.setenv("AVCAN_API_KEY", key) if key else monkeypatch.delenv("AVCAN_API_KEY", raising=False)
        logs = []
        n = avalanche.build(logs.append)
        return n, archive.read_js(avalanche.OUT), logs
    return go


def test_join_keeps_the_published_values():
    d = load()
    z = by_name(avcan.features(d["areas"], d["products"], lambda g: True))
    assert len(z) == 6
    w = z["Waterton"]
    assert (w["owner"], w["issued"], w["expires"], w["tz"]) == ("Parks Canada", "2026-12-21T23:00:00.000Z", "2026-12-24T23:00:00.000Z", "America/Edmonton")
    assert [x["day"] for x in w["days"]] == ["Tuesday", "Wednesday", "Thursday"]
    assert w["days"][0]["bands"] == [["Alpine", "high", "4 - High"], ["Treeline", "considerable", "3 - Considerable"], ["Below Treeline", "considerable", "3 - Considerable"]]
    assert z["Bow Valley"]["owner"] == "Kananaskis" and z["Coquihalla"]["owner"] == "Avalanche Canada"
    assert z["Corner Brook"]["days"][0]["bands"][0] == ["Alpine", "earlyseason", "Early Season"]
    assert z["Tutshi"]["days"][0]["bands"][2] == ["Below Treeline", "norating", "No Rating"]
    assert z["Coquihalla"]["url"].startswith("https://avalanche.ca/forecasts/")


def test_no_forecast_text_reaches_the_file():
    d = load()
    assert "FORECAST TEXT" in json.dumps(d) and "FORECAST TEXT" not in json.dumps(avcan.features(d["areas"], d["products"], lambda g: True))


SPAW = {"type": "spaw", "title": "SPAW In Effect", "url": "https://avalanche.ca/spaw"}


def test_warnings_follow_their_region_and_keep_only_title_and_link():
    d = load()
    z = by_name(avcan.features(d["areas"], d["products"], lambda g: True))
    assert {n for n, p in z.items() if "warnings" in p} == {"Waterton", "Akamina", "Bow Valley"}
    assert all(p["warnings"] == [SPAW] for p in z.values() if "warnings" in p)       # Bow Valley's "info" notice is dropped


def test_warning_content_that_is_not_a_linked_title_is_never_copied():
    for content in ("<p>Long body text.</p>", '<a href="https://avalanche.ca/spaw">SPAW</a> and body text', '<a href="javascript:x">SPAW</a>', None):
        assert avcan.warnings({"notifications": [{"type": "spaw", "content": content}]}) == [{"type": "spaw", "title": None, "url": None}]
    timed = {"type": "spaw", "content": '<a href="https://avalanche.ca/spaw">A &amp; B</a>', "from": "2026-12-23T08:00:00Z", "to": "2026-12-29T07:00:00Z"}
    assert avcan.warnings({"notifications": [timed]}) == [dict(SPAW, title="A & B", start=timed["from"], end=timed["to"])]
    assert avcan.warnings({"notifications": None}) == avcan.warnings({}) == []


def test_an_area_without_a_forecast_stays_empty_and_the_latest_of_two_wins():
    d = load()
    first, second = d["products"][:2]
    newer = copy.deepcopy(second)
    newer["report"].update(dateIssued="2026-12-24T23:00:00Z", title="Newer")
    feats = avcan.features(d["areas"], [newer, second], lambda g: True)
    got = {f["id"] if "id" in f else f["properties"]["id"]: f["properties"] for f in feats}
    assert got[first["area"]["id"]] == {"id": first["area"]["id"]}
    assert got[second["area"]["id"]]["name"] == "Newer"


def test_us_zones_unchanged_and_canada_apart(run):
    net = Net()
    n, g, logs = run(net)
    assert n == 1 and [f["properties"]["name"] for f in g["features"]] == ["Stevens Pass"]
    assert g["ca"]["status"] == "ok" and set(by_name(g["ca"]["features"])) == {"Coquihalla", "Akamina", "Waterton", "Bow Valley"}
    assert [r.full_url.rsplit("/", 1)[1] for r in net.asked] == ["map-layer", "areas", "products"]
    us, *ca = net.asked
    assert not any(k.lower() == "x-api-key" for k, _ in us.header_items())
    for r in ca:
        assert dict((k.lower(), v) for k, v in r.header_items())["x-api-key"] == KEY and KEY not in r.full_url
        assert "@" not in r.get_header("User-agent")
    with open(avalanche.OUT, encoding="utf-8") as f:
        assert KEY not in f.read() and KEY not in "".join(logs)


def test_snow_readers_see_only_us_zones(run):
    _, with_ca, _ = run(Net())
    zones_mem = avyproducts.zones(lambda *a: None)
    last = avalanche._LAST["features"]
    avalanche._LAST["features"] = None                     # the file path, as in a later process
    zones_file = avyproducts.zones(lambda *a: None)
    _, without, _ = run(Net(), key=None)
    assert with_ca["ca"]["features"] and not without["ca"]["features"]
    assert archive.zone_ratings(with_ca) == archive.zone_ratings(without) and len(archive.zone_ratings(with_ca)) == 1
    assert last == avalanche._LAST["features"] == with_ca["features"]
    assert zones_mem == zones_file == avyproducts.zones(lambda *a: None) and len(zones_mem) == 1


def test_without_a_key_nothing_canadian_is_asked(run):
    for key in (None, "  \n"):
        net = Net()
        n, g, logs = run(net, key=key)
        assert n == 1 and len(net.asked) == 1 and g["ca"]["status"] == "unavailable" and g["ca"]["features"] == []
        assert sum("AVCAN_API_KEY" in x for x in logs) == 1


@pytest.mark.parametrize("bad", [{"areas": urllib.error.HTTPError("u", 403, KEY, {}, None)}, {"products": TimeoutError(KEY)},
                                 {"products": {"message": "changed"}}, {"products": [{"area": {"id": "x"}}]}])
def test_canadian_failure_leaves_us_zones(run, bad):
    n, g, logs = run(Net(**bad))
    assert n == 1 and len(g["features"]) == 1 and g["ca"] == {"status": "unavailable", "updated_t": g["ca"]["updated_t"], "features": []}
    assert any("avalanche canada FAILED" in x for x in logs) and KEY not in "".join(logs)


def test_us_failure_raises_and_keeps_the_previous_file(run):
    run(Net())
    with open(avalanche.OUT, encoding="utf-8") as f:
        before = f.read()
    net = Net(**{"map-layer": urllib.error.URLError("down")})
    with pytest.raises(urllib.error.URLError):
        run(net)
    with open(avalanche.OUT, encoding="utf-8") as f:
        assert f.read() == before
    assert len(net.asked) == 1 and avalanche._LAST["features"] is None


def test_other_regions_have_no_canadian_block(run):
    net = Net()
    _, g, _ = run(net, reg="utco")
    assert "ca" not in g and len(net.asked) == 1
    assert [k for k, c in region.REGIONS.items() if c.get("avcan")] == ["pnw", "imw"]
