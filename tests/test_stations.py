"""HADS parsing in stations.py (no network: fetch and the metadata cache are replaced)."""
import datetime as dt
import time

import stations


def test_a_gauge_with_only_blank_values_does_not_drop_the_rest(monkeypatch):
    # 2026-09-27: Colorado gauge VCRC2 sent 181 PC lines with an empty value; the one gauge took down
    # every HADS station in the utco, sierra and imw regions (IndexError on an empty series)
    now = dt.datetime.now().replace(second=0, microsecond=0)
    utc = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, second=0, microsecond=0)
    lines = []
    for h in range(25, -1, -1):
        ts = (utc - dt.timedelta(hours=h)).strftime("%Y-%m-%d %H:%M")
        lines.append("1900A51C|VCRC2|PC|%s||  |" % ts)
        lines.append("DD0012AB|GOOD1|PC|%s|%.2f|  |" % (ts, 10.0 + 0.01 * (25 - h)))
    meta = {"VCRC2": {"lat": 39.0, "lon": -106.0, "owner": "X"}, "GOOD1": {"lat": 39.1, "lon": -106.1, "owner": "X"}}
    monkeypatch.setattr(stations, "_cache", lambda: {"_t": time.time(), "hads_meta": meta})
    monkeypatch.setattr(stations, "HADS_STATES", ["CO"])
    monkeypatch.setattr(stations, "fetch", lambda *a, **k: "\n".join(lines).encode())
    out = stations.hads(now, lambda *a: None)
    assert [r["id"] for r in out] == ["GOOD1"]


# ---------------------------------------------------------------- AgriMet (Reclamation)
def _agrimet_csv(now, cols):
    """cols: {id: (clock offset in hours, minutes since the newest report, [(hours before newest, value)])}"""
    times = {}
    for sid, (off, lag, pts) in cols.items():
        for back, v in pts:
            t = now + dt.timedelta(hours=off) - dt.timedelta(minutes=lag) - dt.timedelta(hours=back)
            times.setdefault(t.strftime("%Y-%m-%d %H:%M"), {})[sid] = v
    ids = list(cols)
    out = ["DateTime," + ",".join("%s_pc" % s for s in ids)]
    for t in sorted(times):
        out.append(t + "," + ",".join("%.2f" % times[t][s] if s in times[t] else "" for s in ids))
    return "\n".join(out)


def _agrimet(monkeypatch, cols, now):
    meta = {s: {"name": s.upper(), "lat": 47.0, "lon": -120.0, "elev": 1000, "page": s + "da.html"} for s in cols}
    monkeypatch.setattr(stations, "_cache", lambda: {"_t": time.time(), "agrimet_meta": meta})
    monkeypatch.setattr(stations, "fetch", lambda *a, **k: _agrimet_csv(now, cols).encode())
    monkeypatch.setattr(stations.time, "sleep", lambda s: None)
    return {r["id"]: r for r in stations.agrimet(now, lambda *a: None)}


def test_agrimet_totals_are_differences_of_the_gauge_own_readings(monkeypatch):
    # 2026-12-26: Entiat Fish Hatchery (EFHW) had precipitation on weather.gov and none on the map,
    # because api.weather.gov carries no precipitation for AgriMet stations
    now = dt.datetime(2026, 12, 26, 15, 37)
    hourly = [(h, 12.10 - 0.01 * h) for h in range(0, 30)]
    out = _agrimet(monkeypatch, {
        "efhw": (0, 37, hourly),                       # Pacific clock, newest report 37 min old
        "boii": (1, 37, hourly),                       # Mountain clock: its stamps read an hour ahead
        "dead": (0, 37, []),                           # blank column
        "old1": (0, 9 * 60, hourly),                   # newest report 9 h old
        "gap1": (0, 37, [(0, 5.0), (1, 4.9), (8, 4.0), (30, 3.0)]),
        "code": (0, 37, [(h, -7999.0) for h in range(0, 30)]),                              # missing-data code
        "jump": (0, 37, [(h, 17.31 if h < 2 else 15.90 if h < 3 else 13.77 - 0.01 * h) for h in range(0, 30)]),
        # a gauge that wanders (EORO, 2026-12-26): down 0.9 in, back up. Its 12 h "total" would be its own noise
        "wand": (0, 37, [(h, 8.5 if h < 5 else 7.6 if h < 12 else 8.5) for h in range(0, 30)]),
    }, now)
    assert set(out["WAND"]["precip"].values()) == {None}
    del out["WAND"]
    assert sorted(out) == ["BOII", "EFHW", "GAP1", "JUMP"]
    # 2026-12-26, Awbrey Park all-in-one sensor: +3.5 in in two hours beside a gauge reading +0.04. Not rain.
    assert out["JUMP"]["precip"] == {1: 0.0, 3: None, 6: None, 12: None, 24: None}
    assert out["EFHW"]["src"] == "AgriMet"
    assert out["EFHW"]["precip"] == {1: 0.01, 3: 0.03, 6: 0.06, 12: 0.12, 24: 0.24}
    assert out["BOII"]["precip"] == out["EFHW"]["precip"]          # a clock an hour off changes nothing
    # no reading within an hour of the window's start: no total for that window, never a longer span passed off as it
    assert out["GAP1"]["precip"] == {1: 0.1, 3: None, 6: None, 12: None, 24: None}


def test_agrimet_fetches_nothing_in_a_region_without_agrimet_states(monkeypatch):
    # 2026-12-26: the ne job waited two minutes on a station list that holds nothing for it
    def never(*a, **k):
        raise AssertionError("fetched " + str(a))

    monkeypatch.setattr(stations.region, "cfg", lambda: {"states": ["ME", "VT", "NH", "RI", "MA", "CT", "NY"]})
    monkeypatch.setattr(stations, "_cache", lambda: {"_t": 0})
    monkeypatch.setattr(stations, "fetch", never)
    assert stations.agrimet(dt.datetime(2026, 12, 26, 15, 37), lambda *a: None) == []


def _agrimet_slow(monkeypatch, fails, took):
    """Three stations, one a request. fails: {id: times its request times out first}; took: seconds each request takes.
    Returns (ids in the output, ids in the order asked, fetch keyword sets, log lines)."""
    now = dt.datetime(2026, 12, 26, 15, 37)
    hourly = [(h, 12.10 - 0.01 * h) for h in range(0, 30)]
    meta = {s: {"name": s, "lat": 47.0, "lon": -120.0, "elev": 1000, "page": ""} for s in ("aaaa", "bbbb", "cccc")}
    clock, asked, kws, lines, left = [1000.0], [], [], [], dict(fails)

    def fetch(url, **kw):
        sid = url.split("list=")[1].split("%20")[0]
        asked.append(sid)
        kws.append(kw)
        clock[0] += took
        if left.get(sid, 0):
            left[sid] -= 1
            raise TimeoutError("timed out")
        return _agrimet_csv(now, {sid: (0, 37, hourly)}).encode()

    def sleep(s):
        clock[0] += s

    monkeypatch.setattr(stations, "AGRIMET_CHUNK", 1)
    monkeypatch.setattr(stations, "_cache", lambda: {"_t": time.time(), "agrimet_meta": meta})
    monkeypatch.setattr(stations, "fetch", fetch)
    monkeypatch.setattr(stations.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(stations.time, "sleep", sleep)
    out = stations.agrimet(now, lines.append)
    return sorted(r["id"] for r in out), asked, kws, lines


def test_agrimet_retries_a_failed_request_after_all_the_others(monkeypatch):
    out, asked, kws, lines = _agrimet_slow(monkeypatch, {"aaaa": 1}, took=1)
    assert out == ["AAAA", "BBBB", "CCCC"]
    assert asked == ["aaaa", "bbbb", "cccc", "aaaa"]
    assert kws == [{"timeout": 45, "tries": 1}] * 4
    assert any("request 0 failed" in s for s in lines) and any("request 0 recovered" in s for s in lines)


def test_agrimet_retries_a_failed_request_only_once(monkeypatch):
    out, asked, _, lines = _agrimet_slow(monkeypatch, {"aaaa": 5}, took=1)
    assert out == ["BBBB", "CCCC"]
    assert asked == ["aaaa", "bbbb", "cccc", "aaaa"]
    assert sum("request 0 failed" in s for s in lines) == 2


def test_agrimet_stops_asking_when_the_time_budget_is_spent(monkeypatch):
    out, asked, _, lines = _agrimet_slow(monkeypatch, {}, took=stations.AGRIMET_BUDGET_S + 1)
    assert out == ["AAAA"]
    assert asked == ["aaaa"]
    assert [s for s in lines if "budget" in s] == ["agrimet: time budget spent, 1 of 3 requests done"]


def test_agrimet_station_list_failure_returns_nothing_and_caches_nothing(monkeypatch):
    def down(url, **kw):
        assert url == stations.AGRIMET_LIST and kw == {"timeout": 45, "tries": 1}
        raise TimeoutError("timed out")

    saved, lines = [], []
    monkeypatch.setattr(stations, "_cache", lambda: {"_t": 0})
    monkeypatch.setattr(stations, "_save_cache", saved.append)
    monkeypatch.setattr(stations, "fetch", down)
    assert stations.agrimet(dt.datetime(2026, 12, 26, 15, 37), lines.append) == []
    assert not saved
    assert len(lines) == 1 and lines[0].startswith("agrimet station list failed: ")


def test_agrimet_precip_joins_the_nws_record_of_the_same_station():
    nws = {"id": "EFHW", "src": "NWS", "precip": {}, "snow": {}, "swe": {}, "temp": {"now": 31}}
    nws2 = {"id": "KEAT", "src": "NWS", "precip": {1: 0.0}, "snow": {}, "swe": {}}
    ag = {"id": "EFHW", "src": "AgriMet", "precip": {24: 0.39}, "snow": {}, "swe": {}}
    alone = {"id": "XXXW", "src": "AgriMet", "precip": {24: 0.1}, "snow": {}, "swe": {}}
    out = stations.merge_into_nws([nws, nws2, ag, alone])
    assert [(s["id"], s["src"]) for s in out] == [("EFHW", "NWS"), ("KEAT", "NWS"), ("XXXW", "AgriMet")]
    assert out[0]["precip"] == {24: 0.39} and out[0]["psrc"] == "AgriMet" and out[0]["temp"] == {"now": 31}
    assert "psrc" not in out[1]


def test_hads_record_joins_the_nws_record_of_the_same_station():
    def rec(sid, src, precip, **kw):
        return dict({"id": sid, "name": sid + " " + src, "src": src, "precip": precip, "snow": {}, "swe": {}}, **kw)

    nws = rec("GRWW1", "NWS", {}, lat=47.0, lon=-121.0, elev=900, temp={"now": 31}, wind={"spd": 3}, rh=80, last="1:00 PM")
    hads = rec("GRWW1", "HADS", {24: 0.5}, lat=47.001, lon=-121.001, elev=905, snow={24: 2.0}, swe={24: 0.2}, depth=14,
               last="12:00 PM")
    wet = rec("KEAT", "NWS", {1: 0.0})                       # NWS has its own rain: both stay, neither touched
    wet_h = rec("KEAT", "HADS", {24: 0.7}, depth=3)
    snowy = rec("SNOW1", "NWS", {}, temp={"now": 20})        # a HADS gauge with no rain numbers still brings its snow
    snowy_h = rec("SNOW1", "HADS", {1: None, 24: None}, depth=30)
    alone = rec("XXXW1", "HADS", {24: 0.1})
    out = stations.merge_into_nws([hads, wet_h, snowy_h, alone, nws, wet, snowy])
    by = {(s["id"], s["src"]): s for s in out}
    assert sorted(by) == [("GRWW1", "NWS"), ("KEAT", "HADS"), ("KEAT", "NWS"), ("SNOW1", "NWS"), ("XXXW1", "HADS")]
    assert len(out) == 5
    assert by["GRWW1", "NWS"] == rec("GRWW1", "NWS", {24: 0.5}, lat=47.0, lon=-121.0, elev=900, temp={"now": 31}, wind={"spd": 3},
                                     rh=80, last="1:00 PM", snow={24: 2.0}, swe={24: 0.2}, depth=14, psrc="HADS")
    assert by["KEAT", "NWS"] == rec("KEAT", "NWS", {1: 0.0})
    assert by["KEAT", "HADS"] == rec("KEAT", "HADS", {24: 0.7}, depth=3)
    assert by["SNOW1", "NWS"] == rec("SNOW1", "NWS", {}, temp={"now": 20}, depth=30)
    assert by["XXXW1", "HADS"] == rec("XXXW1", "HADS", {24: 0.1})


def test_hads_is_applied_before_agrimet_on_the_same_station():
    nws = {"id": "EFHW", "src": "NWS", "precip": {}, "snow": {}, "swe": {}}
    ag = {"id": "EFHW", "src": "AgriMet", "precip": {24: 0.39}, "snow": {}, "swe": {}}
    hads = {"id": "EFHW", "src": "HADS", "precip": {24: 0.41}, "snow": {}, "swe": {}}
    out = stations.merge_into_nws([ag, nws, hads])
    assert [s["src"] for s in out] == ["NWS"]
    assert out[0]["precip"] == {24: 0.41} and out[0]["psrc"] == "HADS"
