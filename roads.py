"""
Washington State road conditions from WSDOT (the map's Now & forecast > "Road conditions (WSDOT)" layer).
Every 15-minute run, for a region with "wsdot" set:
  data/roads.js   window.ROADS = {updated, updated_t, pass_src, passes: [...], alerts: [...]}
Sources:
  WSDOT's public ArcGIS services (keyless): TravelInfoMtPassReports (mountain pass reports) and TravelInfoRoadAlerts
  (layer 0 points, 1 lines, 2 road closures). They carry no temperature and an empty DisplayDate for the passes.
  Optional: with a Traveler Information API access code in WSDOT_ACCESS_CODE the passes come from that API instead, which
  adds temperature and the report's own time. Without the code, or if the call fails, the keyless passes are used.
Text and numbers are WSDOT's, unchanged except that HTML tags in alert messages are removed. `status` only picks the
marker colour: it is read from the words of the report (see status()); None = nothing recognised, drawn grey.
All-or-nothing: if a keyless request fails, build() raises and the previous roads.js stays on the site.
Run standalone (writes a local file, uploads nothing):  python roads.py [output folder]
"""
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

import region

UA = "BlackwaterRadar/1.0"
TIMEOUT = 20
TRIES = 2
ARC = ("https://data.wsdot.wa.gov/arcgis/rest/services/TravelInformation/%s/FeatureServer/%d/query"
       "?where=1%%3D1&outFields=*&outSR=4326&f=json")
PASSES_URL = ARC % ("TravelInfoMtPassReports", 0)
ALERT_URLS = [ARC % ("TravelInfoRoadAlerts", i) for i in (0, 1, 2)]      # points, lines, closures (lines)
API_URL = ("https://wsdot.wa.gov/Traffic/api/MountainPassConditions/MountainPassConditionsREST.svc/"
           "GetMountainPassConditionsAsJson?AccessCode=%s")
PASS_PAGE = "https://wsdot.com/travel/real-time/mountainpasses"
# WSDOT's page name per MountainPassId (2026-12-24); an id not listed links to the list of passes
PASS_SLUG = {1: "blewett", 2: "cayuse", 3: "chinook", 5: "crystal-to-greenwater", 6: "mt.-baker", 7: "north-cascade-hwy",
             8: "satus", 9: "sherman", 10: "stevens", 11: "snoqualmie", 12: "white", 13: "manastash-ridge", 14: "loup-loup",
             15: "disautel", 16: "wauconda", 17: "tiger"}

# ---- marker colour from the report's words, worst first ----------------------------------------------------------
_ROAD = r"(?:pass|highway|hwy|road|roadway|(?:sr|us|i)[ -]?\d+)"
CLOSED_ROAD = re.compile(r"\b%s\s+(?:(?:is|remains|has|has been|is currently|is temporarily)\s+)?closed\b" % _ROAD, re.I)
CLOSED_DIR = re.compile(r"^\s*(?:the\s+)?(?:%s\s+)?(?:is\s+)?closed\b" % _ROAD, re.I)       # a direction's restriction text
_NOT = r"(?<!no )(?<!no tire )"
CHAINS_HEAVY = re.compile(_NOT + r"\bchains?\s+(?:are\s+)?required\s+(?:on|for)\s+(?:all\s+)?vehicles\s+over\b", re.I)
CHAINS = re.compile(_NOT + r"\bchains?\s+(?:are\s+)?required\b(?!\s+(?:on|for)\s+(?:all\s+)?vehicles\s+over\b)", re.I)
TRACTION = re.compile(r"(?<!no )\btraction\s+tires?\s+(?:are\s+)?required\b", re.I)
NEGATED = re.compile(r"\b(?:no|free of|clear of)\s+(?:snow|ice)(?:\s+(?:or|and)\s+(?:snow|ice))?\b", re.I)
SNOW = re.compile(r"\b(?:snow|ice\b|icy\b|slush|frost|frozen|freezing)", re.I)
WET = re.compile(r"\b(?:wet|damp|standing water)\b", re.I)
BARE = re.compile(r"\b(?:bare|dry)\b", re.I)


def status(road, restrictions=()):
    """'closed' | 'chains' (all vehicles, or all but all-wheel drive) | 'traction' (traction tires required, or chains
    only on vehicles over a weight) | 'snow' (any snow, ice, slush or frost named) | 'wet' | 'bare' | None"""
    road = road or ""
    rules = [r or "" for r in restrictions]
    text = [road] + rules
    if CLOSED_ROAD.search(road) or any(CLOSED_DIR.search(r) or CLOSED_ROAD.search(r) for r in rules):
        return "closed"
    if any(CHAINS.search(t) for t in text):
        return "chains"
    if any(TRACTION.search(t) or CHAINS_HEAVY.search(t) for t in text):
        return "traction"
    surface = NEGATED.sub(" ", road)
    for name, rx in (("snow", SNOW), ("wet", WET), ("bare", BARE)):
        if rx.search(surface):
            return name
    return None


# ---- parsing -----------------------------------------------------------------------------------------------------

def _s(v):
    """a text field: outer blanks dropped, empty -> None (the page then says 'not reported')"""
    return (v or "").strip() or None


def plain(msg):
    """an alert message without its HTML: <br> becomes a line break, other tags go, their text stays"""
    s = re.sub(r"<\s*(?:br|/p|/li|/div)\b[^>]*>", "\n", msg or "", flags=re.I)
    s = html.unescape(re.sub(r"<[^>]+>", "", s)).replace("\xa0", " ")
    return re.sub(r"\n\s*\n+", "\n", "\n".join(line.strip() for line in s.split("\n"))).strip() or None


def _pass(pid, name, elev, lat, lon, road, weather, rules):
    rules = [[_s(d), _s(t)] for d, t in rules if _s(d) or _s(t)]
    road = _s(road)
    slug = PASS_SLUG.get(pid)
    return {"id": pid, "name": re.sub(r"\s+", " ", name or "").strip(), "elev": elev, "lat": round(lat, 5), "lon": round(lon, 5),
            "road": road, "weather": _s(weather), "rules": rules, "temp": None, "t": None,
            "status": status(road, [t for _, t in rules]), "link": PASS_PAGE + ("/" + slug if slug else "")}


def features(raw):
    """the features of an ArcGIS query; ArcGIS reports errors as HTTP 200 with an "error" object"""
    d = json.loads(raw)
    if "error" in d or "features" not in d:
        raise ValueError("ArcGIS error: %s" % (d.get("error") or {}).get("message", "no features in the answer"))
    if d.get("exceededTransferLimit"):
        raise ValueError("ArcGIS answer was cut at its record limit")
    return d["features"]


def _ms(v):
    return None if v is None else int(v // 1000)


def parse_passes(raw):
    out = []
    for f in features(raw):
        a, g = f["attributes"], f.get("geometry") or {}
        if g.get("x") is None or g.get("y") is None:
            continue
        p = _pass(a["OBJECTID"], a.get("PassName"), a.get("Elevation"), g["y"], g["x"], a.get("RoadCondition"), a.get("Weather"),
                  [(a.get("TravelDirection%d" % i), a.get("PublicMessage%d" % i)) for i in (1, 2)])
        p["t"] = _ms(a.get("DisplayDate"))
        out.append(p)
    return out


def parse_api_passes(raw):
    """Traveler Information API, GetMountainPassConditionsAsJson (field names from WSDOT's class_pass_condition page)"""
    out = []
    for a in json.loads(raw):
        if not a.get("Latitude") or not a.get("Longitude"):
            continue
        rules = [a.get("RestrictionOne") or {}, a.get("RestrictionTwo") or {}]
        p = _pass(a["MountainPassId"], a.get("MountainPassName"), a.get("ElevationInFeet"), a["Latitude"], a["Longitude"],
                  a.get("RoadCondition"), a.get("WeatherCondition"), [(r.get("TravelDirection"), r.get("RestrictionText")) for r in rules])
        p["temp"] = a.get("TemperatureInFahrenheit")
        m = re.match(r"/Date\((-?\d+)", a.get("DateUpdated") or "")       # milliseconds are UTC; the offset is only for display
        p["t"] = _ms(int(m.group(1))) if m else None
        out.append(p)
    return out


def alert_kind(category, etype, closed):
    """which group a WSDOT alert goes in, from its own category and type; None = left out (rest areas)"""
    if closed:
        return "closed"
    if category == "Rest Area":
        return None
    if etype == "Weather" or category in ("Road Report", "Pass Report"):
        return "report"
    if etype in ("Construction", "Maintenance"):
        return "work"
    return "incident"


def parse_alerts(raws):
    """raws: the three layers' answers in ALERT_URLS order -> alert records, one per event id (closure layer wins)"""
    out = {}
    for layer, raw in reversed(list(enumerate(raws))):
        for f in features(raw):
            a, g = f["attributes"], f.get("geometry") or {}
            if a["OBJECTID"] in out:
                continue
            kind = alert_kind(a.get("EventCategoryDescription"), a.get("EventCategoryTypeDescription"),
                              layer == 2 or a.get("RoadClosedFlag") == 1)
            if kind is None:
                continue
            rec = {"id": a["OBJECTID"], "kind": kind, "cat": _s(a.get("EventCategoryDescription")), "road": _s(a.get("Road")),
                   "dir": _s(a.get("RoadDirection")), "text": plain(a.get("HeadlineMessage")), "t": _ms(a.get("LastModifiedDate"))}
            if kind == "report":
                rec["status"] = status(rec["text"])
            paths = [[[round(y, 5), round(x, 5)] for x, y in p] for p in g.get("paths") or [] if p]
            if paths:
                rec["paths"] = paths
            elif g.get("x") is not None and g.get("y") is not None:
                rec["at"] = [round(g["y"], 5), round(g["x"], 5)]
            else:
                continue
            out[rec["id"]] = rec
    return sorted(out.values(), key=lambda r: r["id"])


# ---- fetch and build ---------------------------------------------------------------------------------------------

def fetch(url):
    last = None
    for i in range(TRIES):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=TIMEOUT) as r:
                return r.read().decode("utf-8-sig")
        except urllib.error.HTTPError as e:
            last = e
            if e.code < 500:
                break
        except OSError as e:
            last = e
        if i + 1 < TRIES:
            time.sleep(2)
    raise last


def get_passes(log):
    code = os.environ.get("WSDOT_ACCESS_CODE", "").strip()
    if not code:
        log("roads: no WSDOT_ACCESS_CODE, passes from the keyless service (no temperature or report time)")
    else:
        try:
            passes = parse_api_passes(fetch(API_URL % code))
            if passes:
                return passes, "api"
            log("roads: Traveler API returned no passes; using the keyless service")
        except Exception as e:  # noqa: BLE001
            # the code is in the URL: log the error's type and HTTP status only
            log("roads: Traveler API failed (%s %s); using the keyless service" % (type(e).__name__, getattr(e, "code", "")))
    passes = parse_passes(fetch(PASSES_URL))
    if not passes:
        raise ValueError("WSDOT's pass service returned no passes")
    return passes, "arcgis"


def build(log=print, out_dir=None):
    if not region.cfg().get("wsdot"):
        return 0
    passes, src = get_passes(log)
    alerts = parse_alerts([fetch(u) for u in ALERT_URLS])
    data = {"updated": dt.datetime.now().strftime("%a %b %d %I:%M %p"), "updated_t": int(time.time()), "pass_src": src,
            "passes": passes, "alerts": alerts}
    out_dir = out_dir or region.data_dir()
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "roads.js")
    with open(out + ".tmp", "w", encoding="utf-8") as f:
        f.write("window.ROADS = %s;\n" % json.dumps(data, separators=(",", ":")))
    os.replace(out + ".tmp", out)
    log("roads: %d passes (%s), %d alerts (%d closures)" % (len(passes), src, len(alerts), sum(a["kind"] == "closed" for a in alerts)))
    return len(passes) + len(alerts)


if __name__ == "__main__":
    build(out_dir=sys.argv[1] if len(sys.argv) > 1 else None)
