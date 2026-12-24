"""
Avalanche forecast zones of every center that touches the map window (NWAC, Sawtooth, CAIC,
Mount Washington, ...), via the avalanche.org public API.

Writes data/avalanche.js -> window.AVALANCHE = GeoJSON FeatureCollection with
danger level, color, travel advice, dates and a link per zone. Off season the
zones carry 'no rating'.

Regions with "avcan": True also get AVALANCHE.ca, Avalanche Canada's regions (avcan.py). They stay out of
features, which the snow model reads.

Run standalone:  python avalanche.py [folder]     (a folder writes there instead of the region's data folder)
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.request

import region

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = region.data_dir()
OUT = os.path.join(DATA, "avalanche.js")
UA = "RadarTracker/1.0 (weather map; radar.blackwaterlabs.org)"
URL = "https://api.avalanche.org/v2/public/products/map-layer"
_LAST = {"features": None}        # this run's zones, for snow/avyproducts.py
KEEP = ("name", "danger", "danger_level", "travel_advice", "start_date", "end_date", "link", "color",
        "fillOpacity", "off_season", "center", "center_id", "center_link", "warning")


def build(log=print, out_dir=None):
    req = urllib.request.Request(URL, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        g = json.load(r)
    lat0, lat1, lon0, lon1 = region.bbox()

    def touches(geom):
        def walk(c):
            if isinstance(c[0], (int, float)):
                return lon0 <= c[0] <= lon1 and lat0 <= c[1] <= lat1
            return any(walk(x) for x in c)
        return bool(geom) and walk(geom["coordinates"])

    feats = []
    for f in g.get("features", []):
        if not touches(f.get("geometry")):
            continue
        p = f.get("properties", {})
        props = {k: p.get(k) for k in KEEP}
        props["zone_id"] = f.get("id", p.get("id"))          # snow/avyproducts.py fetches each zone's full product by it
        w = props.get("warning") or {}
        props["warning"] = (w.get("product") or {}).get("title") if isinstance(w, dict) else None
        feats.append({"type": "Feature", "properties": props, "geometry": f.get("geometry")})
    _LAST["features"] = feats
    data = {"type": "FeatureCollection", "features": feats,
            "updated": dt.datetime.now().strftime("%a %b %d %I:%M %p"), "updated_t": int(time.time())}
    if region.cfg().get("avcan"):
        import avcan
        data["ca"] = avcan.block(touches, log)
    out = os.path.join(out_dir, "avalanche.js") if out_dir else OUT
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out + ".tmp", "w", encoding="utf-8") as f:
        f.write("window.AVALANCHE = %s;\n" % json.dumps(data, separators=(",", ":")))
    os.replace(out + ".tmp", out)
    log("avalanche: %d zones, %s" % (len(feats), ", ".join(sorted(set(x["properties"]["danger"] or "?" for x in feats)))))
    return len(feats)


if __name__ == "__main__":
    build(out_dir=sys.argv[1] if len(sys.argv) > 1 else None)
