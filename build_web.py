"""
Build the public site into web/ for the Cloudflare Worker (publish with `npx wrangler deploy`).

  web/index.html   map.html with the R2 public URL and the region table baked in
  web/stf.js       USBR snow-to-flow site list (from stf_sites.json)
  web/terms.html   terms and privacy notice (a copy of terms.html; the YouTube API Services policies ask for one)

Usage:  python build_web.py
"""
import json
import os
import shutil

import r2sync
import region

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "web")

env = r2sync.load_env() or {}
base = env.get("R2_PUBLIC_URL", "").rstrip("/")
if not base:
    raise SystemExit("R2_PUBLIC_URL is not set in r2.env")

with open(os.path.join(ROOT, "map.html"), encoding="utf-8") as f:
    html = f.read()
marker = '<meta name="radar-base" content="">'
if marker not in html:
    raise SystemExit("map.html is missing the radar-base meta tag")
regions = {}
for key, c in region.REGIONS.items():
    x0, x1, y0, y1 = c["tiles"]
    regions[key] = {"name": c["name"], "home": c["home"],
                    "bounds": [[region.tile_lat(y1 + 1), region.tile_lon(x0)], [region.tile_lat(y0), region.tile_lon(x1 + 1)]]}
    if key in region.WEST["regions"]:      # radar beyond the region's window (west.py)
        regions[key]["wide"] = {"dir": region.WEST["prefix"], "bounds": region.tiles_bounds(region.WEST["tiles"]), "tz": region.TZ[key]}
    regions[key]["snotel"] = bool(c.get("snotel_states"))
    regions[key]["coastal"] = bool(c.get("coastal"))
    regions[key]["roads"] = bool(c.get("wsdot"))
    regions[key]["avcan"] = bool(c.get("avcan"))
    if c.get("avy"):
        regions[key]["avy"] = c["avy"]
html = html.replace(marker, '<meta name="radar-base" content="%s/">\n<script>window.REGIONS = %s;</script>' % (base, json.dumps(regions)))

os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
    f.write(html)
# USBR snow-to-flow site list (static; parsed from their site map) served next to the page
with open(os.path.join(ROOT, "stf_sites.json"), encoding="utf-8") as f:
    sites = json.load(f)
with open(os.path.join(OUT, "stf.js"), "w", encoding="utf-8") as f:
    f.write("window.STF_SITES = %s;" % json.dumps(sites, separators=(",", ":")))
shutil.copyfile(os.path.join(ROOT, "terms.html"), os.path.join(OUT, "terms.html"))
print("built web/index.html with base", base, "and regions", ", ".join(regions))
