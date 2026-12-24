"""
Avalanche Canada regional forecasts (and its partner agencies': Parks Canada, Kananaskis, Avalanche Quebec),
via the keyed public API https://api.avalanche.ca. Called by avalanche.py for regions with "avcan": True.

block() returns the "ca" part of data/avalanche.js. It is kept apart from AVALANCHE.features on purpose: the
snow model reads features, and the API terms do not let these forecasts into derived products.

The key comes only from the environment (AVCAN_API_KEY) and is sent in the x-api-key header. No key, no request.
Ratings, names and times are the API's own strings, unchanged. No forecast text is kept.
"""
import datetime as dt
import json
import os
import time
import urllib.error
import urllib.request

UA = "RadarTracker/1.0 (weather map; radar.blackwaterlabs.org)"
BASE = "https://api.avalanche.ca/forecasts/en/"
BANDS = ("alp", "tln", "btl")


def fetch(endpoint, key):
    req = urllib.request.Request(BASE + endpoint, headers={"User-Agent": UA, "Accept": "application/json"})
    req.add_unredirected_header("x-api-key", key)          # never follows a redirect to another host
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def when(iso):
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))


def forecast(p):
    """the fields the page shows, from one entry of /products"""
    r = p["report"]
    days = []
    for d in r.get("dangerRatings") or []:
        bands = [d["ratings"][b] for b in BANDS if b in d["ratings"]]
        when(d["date"]["value"])
        days.append({"end": d["date"]["value"], "day": d["date"]["display"],
                     "bands": [[b["display"], b["rating"]["value"], b["rating"]["display"]] for b in bands]})
    when(r["validUntil"])
    return {"name": r["title"], "url": p["url"], "owner": p["owner"]["display"], "issued": r["dateIssued"],
            "expires": r["validUntil"], "tz": r.get("timezone"), "days": days}


def features(areas, products, touches):
    """GeoJSON features for the areas in the window; an area without a forecast keeps only its id"""
    latest = {}
    for p in products:
        a = p["area"]["id"]
        if a not in latest or when(p["report"]["dateIssued"]) > when(latest[a]["report"]["dateIssued"]):
            latest[a] = p
    if latest and not any(f["id"] in latest for f in areas["features"]):
        raise ValueError("no forecast matches an area")       # the join broke; that is not 'no forecast'
    out = []
    for f in areas["features"]:
        if not touches(f.get("geometry")):
            continue
        props = {"id": f["id"]}
        if f["id"] in latest:
            props.update(forecast(latest[f["id"]]))
        out.append({"type": "Feature", "properties": props, "geometry": f["geometry"]})
    return out


def block(touches, log=print):
    """-> {"status": "ok" | "unavailable", "updated_t", "features"}; never raises"""
    out = {"status": "unavailable", "updated_t": int(time.time()), "features": []}
    key = os.environ.get("AVCAN_API_KEY", "").strip()
    if not key:
        log("avalanche canada: no AVCAN_API_KEY, not fetched")
        return out
    try:
        areas = fetch("areas", key)
        time.sleep(1.1)                                     # API limit: about one request a second
        feats = features(areas, fetch("products", key), touches)
    except Exception as e:  # noqa: BLE001
        # type and HTTP status only: an exception's text could quote the request's headers
        code = " %d" % e.code if isinstance(e, urllib.error.HTTPError) else ""
        log("avalanche canada FAILED: %s%s" % (type(e).__name__, code))
        return out
    out.update(status="ok", features=feats)
    log("avalanche canada: %d regions, %d with a forecast" % (len(feats), sum("issued" in f["properties"] for f in feats)))
    return out
