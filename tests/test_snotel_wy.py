"""snotel_wy.py: the NRCS plot CSV, AWDB daily rows, the two published files and the refresh rules (no network)."""
import datetime as dt
import json
import os

import pytest

import snotel
import snotel_wy as wy

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
A, B = "791:WA:SNTL", "1231:WA:SNTL"
SITES = [{"id": A, "name": "Stevens Pass", "net": "SNTL"}, {"id": B, "name": "Satus Pass", "net": "SNTL"},
         {"id": "2198:WA:SCAN", "name": "Soil", "net": "SCAN"}]
NOW = dt.datetime(2026, 12, 24, 9, 0)


def fixture(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


def undelta(a):
    out, v = [], 0
    for d in a:
        v += d or 0
        out.append(None if d is None else v)
    return out


def awdb(values):
    return [{"stationTriplet": k, "data": [{"stationElement": {"elementCode": "WTEQ"},
             "values": [{"date": d, "value": v} for d, v in vals.items()]}]} for k, vals in values.items()]


def test_recorded_csv_keeps_the_published_statistics():
    s = wy.parse_stats(fixture("snotel_por_stevens_pass.csv"))
    i = wy.MMDD.index("12-24")
    assert (s["y0"], s["med_of"]) == (1981, "1991-2020")
    assert (s["min"][i], s["p10"][i], s["med"][i], s["p90"][i], s["max"][i]) == (360, 600, 1280, 1970, 2910)
    assert s["med"][wy.MMDD.index("02-29")] == 3190
    assert s["peak"] == ["04-02", 3980]
    assert len(s["med"]) == 366 and None not in s["med"]


def test_short_record_falls_back_to_the_por_median_and_new_station_has_none():
    s = wy.parse_stats("date,2025,2026,10%,30%,70%,90%,Min,Median (POR),Max,Median Peak SWE\n10-01,0.0,0.1,0,0,0,0.1,0,0.05,0.1,\n")
    assert s["med_of"] == "record" and s["med"][0] == 5 and s["med"][1] is None and s["peak"] is None
    assert wy.parse_stats("date,2027,Median Peak SWE\n10-01,0.0,0.0\n") == {"y0": 2027}
    with pytest.raises(ValueError):
        wy.parse_stats("<!doctype html><html>")


def test_daily_values_sit_at_their_dates_with_gaps():
    d = wy.parse_daily(awdb({A: {"2026-10-01": 0.0, "2026-10-04": 1.2, "2026-10-05": None}, B: {}}), 2027)
    assert d == {A: [0, None, None, 12]}


def test_payloads_drop_feb_29_only_in_a_common_year_and_deltas_reverse():
    s = wy.parse_stats(fixture("snotel_por_stevens_pass.csv"))
    for year, n in ((2027, 365), (2028, 366)):
        _, st = wy.payloads({"wy": year, "cur": {}, "stats": {A: {"t": 0, "s": s}, "991:WA:SNTL": {"t": 0, "s": None}}})
        rec = st["sites"][A]
        days = [d.strftime("%m-%d") for d in wy.wy_days(year)]
        assert list(st["sites"]) == [A] and len(rec["med"]) == n
        assert undelta(rec["max"])[days.index("03-01")] == 5600
        assert rec["peak"] == [days.index("04-02"), 3980]


@pytest.fixture
def job(tmp_path, monkeypatch):
    for k in ("OUT_WY", "OUT_STATS", "CACHE"):
        monkeypatch.setattr(wy, k, str(tmp_path / os.path.basename(getattr(wy, k))))
    monkeypatch.setattr(snotel, "site_meta", lambda log: SITES)
    calls = {"csv": [], "api": []}
    state = {"rows": awdb({A: {"2026-10-01": 0.0, "2026-12-24": 12.2}, B: {"2026-12-24": 1.5}}), "calls": calls}

    def api(url, *a):
        calls["api"].append(url)
        if isinstance(state["rows"], Exception):
            raise state["rows"]
        return state["rows"]

    def fetch_csv(s):
        calls["csv"].append(s["id"])
        return fixture("snotel_por_stevens_pass.csv") if s["id"] == A else None

    monkeypatch.setattr(snotel, "fetch", api)
    monkeypatch.setattr(wy, "fetch_csv", fetch_csv)
    return state


def published(path):
    with open(path, encoding="utf-8") as f:
        return json.loads(f.read().split(" = ", 1)[1].rstrip(";"))


def test_build_writes_both_files_then_does_nothing_more_that_day(job):
    assert wy.build(lambda m: None, NOW) == 2
    cur = published(wy.OUT_WY)
    assert cur["wy"] == 2027 and cur["sites"][A][84] == 122 and cur["sites"][B] == [None] * 84 + [15]
    assert list(published(wy.OUT_STATS)["sites"]) == [A]
    assert "periodRef=START" in job["calls"]["api"][0] and "SCAN" not in job["calls"]["api"][0]
    os.remove(wy.OUT_WY)
    wy.build(lambda m: None, NOW + dt.timedelta(hours=1))
    wy.build(lambda m: None, NOW + dt.timedelta(hours=17))          # 2 AM: before DAILY_HOUR
    assert len(job["calls"]["api"]) == 1 and len(job["calls"]["csv"]) == 2 and not os.path.exists(wy.OUT_WY)
    wy.build(lambda m: None, NOW + dt.timedelta(hours=22))
    assert len(job["calls"]["api"]) == 2 and os.path.exists(wy.OUT_WY)


@pytest.mark.parametrize("bad", [RuntimeError("down"), []])
def test_failed_or_empty_pull_keeps_the_last_values_and_retries(job, bad):
    wy.build(lambda m: None, NOW)
    job["rows"] = bad
    assert wy.build(lambda m: None, NOW + dt.timedelta(days=1)) == 2
    assert published(wy.OUT_WY)["sites"][A][84] == 122
    wy.build(lambda m: None, NOW + dt.timedelta(days=1, hours=1))
    assert len(job["calls"]["api"]) == 3


def test_new_water_year_starts_empty(job):
    wy.build(lambda m: None, NOW)
    job["rows"] = awdb({A: {"2027-10-01": 0.0}})
    wy.build(lambda m: None, dt.datetime(2027, 10, 1, 7, 0))
    assert published(wy.OUT_WY) == {"wy": 2028, "sites": {A: [0]}}
    assert len(published(wy.OUT_STATS)["sites"][A]["med"]) == 366


def test_histories_are_capped_per_run_and_stop_on_an_outage(job, monkeypatch):
    many = [{"id": "%d:WA:SNTL" % i, "name": str(i), "net": "SNTL"} for i in range(100)]
    c = {"stats": {}}
    assert wy.refresh_stats(c, many, 1e9, lambda m: None, None) == wy.STATS_PER_RUN
    assert wy.refresh_stats(c, many, 1e9, lambda m: None, None) == 100 - wy.STATS_PER_RUN
    asked = []

    def down(s):
        asked.append(s)
        raise OSError("down")
    monkeypatch.setattr(wy, "fetch_csv", down)
    assert wy.refresh_stats({"stats": {}}, many, 1e9, lambda m: None, None) == 0 and len(asked) == wy.MAX_FAILS
