"""
Water-year snow water equivalent (SWE) for the SNOTEL popup's mini plot: a small copy of NRCS's period-of-record plot
(nwcc-apps.sc.egov.usda.gov/awdb/site-plots/POR/WTEQ/<state>/<station name>.html). Hourly job, after stations.py.

Two sources, both NRCS, values used as published:
  * history: the CSV behind that plot (same address, .csv), one per station, ~90 KB: the daily minimum, 10/30/70/90th
    percentiles, maximum, 1991-2020 median and median peak. NRCS computes the statistics; nothing is computed here.
    A station with too short a record for a 1991-2020 median gets NRCS's period-of-record median, as on the plot; one
    with no statistics yet is kept with none. Refetched every STATS_DAYS, at most STATS_PER_RUN stations a run.
  * this water year: daily SWE from the AWDB API, 60 stations per request, once a day. periodRef=START is the plot's
    dating (start-of-day values); without it AWDB stamps the same value one day earlier.
Writes data/snotel_wy.js (window.SNOTEL_WY, daily values, tenths of an inch, null = no value) and data/snotel_wystats.js
(window.SNOTEL_WYSTATS, hundredths of an inch, each value the difference from the one before, null = no value). Both run
from Oct 1, one entry per day. State: data/snotel_wy_cache.json. Neither is written in a run that fetched nothing.

Run standalone (no upload):  python snotel_wy.py
"""
import csv
import datetime as dt
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import region
import snotel

DATA = region.data_dir()
OUT_WY = os.path.join(DATA, "snotel_wy.js")
OUT_STATS = os.path.join(DATA, "snotel_wystats.js")
CACHE = os.path.join(DATA, "snotel_wy_cache.json")
PLOTS = "https://nwcc-apps.sc.egov.usda.gov/awdb/site-plots/POR/WTEQ/"
STATS_DAYS = 30          # NRCS's statistics leave out the current water year, so they change about once a year
KEEP_DAYS = 90           # drop the history of a station that has not been refetched for this long (retired)
STATS_PER_RUN = 60       # ~0.6 s each; the largest region (utco, 351 stations) fills in 6 hourly runs
MAX_FAILS = 5            # stop asking for CSVs after this many failures in a row
DAILY_HOUR = 6           # local hour of the once-a-day refresh: judgment call (the start-of-day value was in at 8:50 AM on 2026-12-24)
DEADLINE_S = 4 * 60
STATS = {"min": "Min", "p10": "10%", "p30": "30%", "p70": "70%", "p90": "90%", "max": "Max"}
MED_NORMAL = re.compile(r"^Median \('(\d\d)-'(\d\d)\)$")


def water_year(day):
    return day.year + (day.month >= 10)


def wy_days(wy):
    """every date of the water year, Oct 1 to Sep 30"""
    d0 = dt.date(wy - 1, 10, 1)
    return [d0 + dt.timedelta(days=i) for i in range((dt.date(wy, 10, 1) - d0).days)]


MMDD = [d.strftime("%m-%d") for d in wy_days(2024)]      # 366 days with Feb 29: the order the state keeps statistics in


def parse_stats(text):
    """NRCS plot CSV -> {"y0": first water year on record, "med_of": "1991-2020" | "record", "<stat>": [hundredths of an
    inch or None, one per MMDD], "peak": ["MM-DD", hundredths]}; no statistics when NRCS has none for the station yet."""
    rows = list(csv.reader(text.splitlines()))
    if not rows or not rows[0] or rows[0][0] != "date":
        raise ValueError("not a plot CSV")
    head = rows[0]
    years = [int(h) for h in head if h.isdigit()]
    out = {"y0": min(years) if years else None}
    cols = {k: head.index(h) for k, h in STATS.items() if h in head}
    normal = next((h for h in head if MED_NORMAL.match(h)), None)
    if normal:
        a, b = MED_NORMAL.match(normal).groups()
        cols["med"], out["med_of"] = head.index(normal), "%s%s-20%s" % ("19" if int(a) > int(b) else "20", a, b)
    elif "Median (POR)" in head:
        cols["med"], out["med_of"] = head.index("Median (POR)"), "record"
    for k, i in cols.items():
        by_day = {r[0]: round(float(r[i]) * 100) for r in rows[1:] if r[i] != ""}
        out[k] = [by_day.get(d) for d in MMDD]
    if "Median Peak SWE" in head and "med" in cols:
        i = head.index("Median Peak SWE")
        out["peak"] = next(([r[0], round(float(r[i]) * 100)] for r in rows[1:] if r[i] != ""), None)
    return out


def parse_daily(rows, wy):
    """AWDB daily rows -> {triplet: [tenths of an inch or None, one per day from Oct 1 to the last value]}"""
    out, d0 = {}, dt.date(wy - 1, 10, 1)
    for s in rows:
        for e in s.get("data", []):
            if e["stationElement"]["elementCode"] == "WTEQ":
                by_day = {(dt.date.fromisoformat(v["date"]) - d0).days: round(v["value"] * 10)
                          for v in e.get("values", []) if v.get("value") is not None}
                if by_day:
                    out[s["stationTriplet"]] = [by_day.get(i) for i in range(max(by_day) + 1)]
    return out


def deltas(vals):
    """each value as the difference from the previous value present; None stays None"""
    out, last = [], 0
    for v in vals:
        out.append(None if v is None else v - last)
        last = last if v is None else v
    return out


def payloads(cache):
    """cache -> (window.SNOTEL_WY, window.SNOTEL_WYSTATS)"""
    days = [d.strftime("%m-%d") for d in wy_days(cache["wy"])]
    keep = [i for i, d in enumerate(MMDD) if d in days]       # Feb 29 drops out in a 365-day water year
    stats = {}
    for sid, c in sorted(cache["stats"].items()):
        s = c["s"]
        if s is None:            # NRCS has no SWE plot for this station
            continue
        r = {"y0": s["y0"]}
        if "med" in s:
            r["med_of"] = s["med_of"]
            for k in ("med", *STATS):
                if k in s:
                    r[k] = deltas([s[k][i] for i in keep])
            if s.get("peak") and s["peak"][0] in days:
                r["peak"] = [days.index(s["peak"][0]), s["peak"][1]]
        stats[sid] = r
    return {"wy": cache["wy"], "sites": dict(sorted(cache["cur"].items()))}, {"wy": cache["wy"], "sites": stats}


def _write(path, text):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


def _load():
    try:
        with open(CACHE, encoding="utf-8") as f:
            c = json.load(f)
        if isinstance(c["stats"], dict) and isinstance(c["cur"], dict) and "wy" in c and "day" in c:
            return c
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {"wy": None, "day": None, "cur": {}, "stats": {}}


def fetch_csv(site):
    """the station's plot CSV as text, or None when NRCS has no SWE plot for it (404)"""
    url = PLOTS + "%s/%s.csv" % (site["id"].split(":")[1], urllib.parse.quote(site["name"], safe=""))
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": snotel.UA}), timeout=30) as r:
            return r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def refresh_daily(cache, sites, now, log, deadline):
    """This water year's daily values, once a local day. True if any request worked; the day is marked done only when
    all did, so a failed chunk keeps its earlier values and is asked for again next hour."""
    today = now.date().isoformat()
    if cache["day"] == today or (cache["day"] and now.hour < DAILY_HOUR):
        return False
    wy, ids, got, failed = water_year(now.date()), [s["id"] for s in sites], 0, False
    for i in range(0, len(ids), snotel.CHUNK):
        chunk = ids[i:i + snotel.CHUNK]
        if snotel._late(deadline, log, "water-year chunk %d" % (i // snotel.CHUNK)):
            failed = True
            break
        q = urllib.parse.urlencode({"stationTriplets": ",".join(chunk), "elements": "WTEQ", "duration": "DAILY",
                                    "beginDate": "%d-10-01" % (wy - 1), "endDate": today, "periodRef": "START"})
        try:
            new = parse_daily(snotel.fetch(snotel.API + "data?" + q, 60), wy)
        except Exception as e:  # noqa: BLE001
            log("snotel_wy: daily chunk %d failed: %r" % (i // snotel.CHUNK, e))
            failed = True
            continue
        if not new:                           # an empty answer for 60 stations is an outage, not a season without snow
            log("snotel_wy: daily chunk %d came back empty" % (i // snotel.CHUNK))
            failed = True
            continue
        if cache["wy"] != wy:                 # first good answer of a new water year
            cache.update(wy=wy, cur={})
        for sid in chunk:
            cache["cur"].pop(sid, None)
        cache["cur"].update(new)
        got += 1
    if got and not failed:
        cache["day"] = today
    return got > 0


def refresh_stats(cache, sites, now_t, log, deadline):
    """History for the stations that lack it, then those older than STATS_DAYS. Returns how many were fetched."""
    age = {s["id"]: now_t - cache["stats"].get(s["id"], {"t": 0})["t"] for s in sites}
    due = sorted((s for s in sites if age[s["id"]] > STATS_DAYS * 86400), key=lambda s: -age[s["id"]])
    n = fails = 0
    for s in due[:STATS_PER_RUN]:
        if fails >= MAX_FAILS or snotel._late(deadline, log, "the remaining station histories"):
            break
        try:
            text = fetch_csv(s)
            cache["stats"][s["id"]] = {"t": int(now_t), "s": None if text is None else parse_stats(text)}
        except Exception as e:  # noqa: BLE001
            log("snotel_wy: history of %s (%s) failed: %r" % (s["name"], s["id"], e))
            fails += 1
            continue
        fails = 0
        n += 1
    if n:
        cache["stats"] = {k: v for k, v in cache["stats"].items() if now_t - v["t"] < KEEP_DAYS * 86400}
    if len(due) > n:
        log("snotel_wy: %d station histories still to fetch" % (len(due) - n))
    return n


def build(log=print, now=None):
    """Returns the number of stations with this water year's values. Writes files only when something was fetched."""
    if not region.cfg()["snotel_states"]:
        return 0
    now, t0 = now or dt.datetime.now(), time.time()
    deadline = t0 + DEADLINE_S
    sites = [s for s in snotel.site_meta(log) if s["net"] == "SNTL"]
    cache = _load()
    daily = refresh_daily(cache, sites, now, log, deadline)
    n = refresh_stats(cache, sites, t0, log, deadline)
    if (daily or n) and cache["wy"]:
        cur, stats = payloads(cache)
        _write(OUT_WY, "window.SNOTEL_WY = " + json.dumps(cur, separators=(",", ":")) + ";")
        _write(OUT_STATS, "window.SNOTEL_WYSTATS = " + json.dumps(stats, separators=(",", ":")) + ";")
        log("snotel_wy: %d stations, %d histories (%d fetched), %.0f s, %d + %d KB"
            % (len(cur["sites"]), len(stats["sites"]), n, time.time() - t0, os.path.getsize(OUT_WY) // 1024,
               os.path.getsize(OUT_STATS) // 1024))
    if daily or n:
        _write(CACHE, json.dumps(cache, separators=(",", ":")))
    return len(cache["cur"])


if __name__ == "__main__":
    build()
