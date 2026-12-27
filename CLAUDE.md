# radar/: Blackwater Radar (radar.blackwaterlabs.org)

Read `HANDOFF.md` here first if it exists. History is in `git log` (own repo, pushed to
github.com/SelkerMetricsCG/blackwater-radar); `README.txt` is partly stale (it still describes one
Northwest window, R2 paths without a region prefix, and drag-and-drop deploys). Trust this file over it.

## What lives here
- **The public weather map**: one Leaflet page, `map.html`, for five regions (`pnw` default, `sierra`,
  `utco`, `imw`, `ne`; defined in `region.py`). `ne` (New England & NY, added 2026-09-26) differs:
  GOES-East satellite (`"goes": "East"`), CONUS NDFD grid, no SNOTEL (so no SNOTEL layer).
  Each region's frame names and labels use the time zone most of its land is in, set per region in both
  workflows (Chris, 2026-09-27): `pnw`, `sierra` Pacific; `utco`, `imw` Mountain (`America/Denver`); `ne` Eastern.
  Radar and satellite loops, rain/snow totals, weather stations, webcams, NOAA (NDFD) forecast, NWAC,
  freezing level, SNODAS, SNOTEL (stations, basins or both, like NRCS iMap), rivers, USBR snow-to-flow, air quality (AirNow monitors, AirFire temporary smoke monitors, AirNow's
  interpolated AQI), fires (WFIGS, CWFIF and BC Wildfire Service incidents and perimeters) and
  satellite hotspots (NASA FIRMS, NOAA NGFS), the HRRR smoke forecast loop, NWS alerts, click-anywhere point values.
- **One passenger that uses the same Actions and R2 setup:**
  - `rivers/`: daily analysis behind rivers.blackwaterlabs.org (site itself is `BlackwaterLabs/rivers`).
    `rivers/wenatchee/` is a copy; develop in `BlackwaterLabs/Wenatchee_River_Analysis` and mirror with
    `rivers/sync_analysis.bat`.
- The Roaring Creek SolSat telemetry pull (`solsat.py`) moved to the roaring repo (private
  `SelkerMetricsCG/roaring`) on 2026-09-27; nothing here feeds `roaring-data` any more.
- **Snow-conditions tracker (started 2026-09-28, in progress)**: a snow-surface model for skiing, to be its own site
  (snow.blackwaterlabs.org) on this repo's Actions and R2. Spec `docs/superpowers/specs/2026-09-28-snow-conditions-model-design.md`,
  status and next steps in `HANDOFF.md`. Built so far: the season archive (`snow/archive.py`, run last in the hourly job for
  regions with `"snow": True` in `region.py`, `pnw` only), full avalanche.org products (`snow/avyproducts.py`), NAC
  observations gated on `NAC_OBS_ORIGIN` (`snow/observations.py`; never send an origin we were not given). Archive layout:
  `<region>/snow/archive/<local date>/HH.json.gz` (stations, HRRR freezing level f0, MRMS 1 h, zone danger), `daily.json.gz`
  (74 h SNOTEL series, NDFD grids, freezing f0..f18, MRMS 24 h, full station records; its SNODAS was always empty), `snodas.json.gz`
  (SNODAS for the folder's date, filed by the run that downloads it, from 2026-10-11), `mrms1h.json.gz` (only from
  `snow/backfill.py`: MRMS 1 h for hours the hourly files missed, from NOAA's AWS archive), `products/`, `obs/`; every
  file is written once and never rewritten (`r2sync` uploads it immutable). Grids are the click-anywhere grids
  (`values.read_grid`) at 64 px (smooth fields) or 256 px (precipitation), nodata -1. Static: the 100 m terrain lattice
  (`snow/lattice.py`, built by the `snow static` workflow into `<region>/snow/static/`), the solar term (`snow/solar.py`),
  the surface-state model (`snow/state.py`, `snow.yml` step 1 daily at 09:20 UTC, writes `<region>/snow/state/`; forcing from
  the archive in `snow/forcing.py`, R2 access in `snow/store.py`), the ledger and LLM passes (`snow/daily.py`, step 2: `ledger.py`,
  `llm.py` through the Claude API with the Actions secret `BW_SNOW_MODEL` (the key, expires 2027-07-31; model from the
  repository variable of the same name), `score.py`, `assimilate.py`; writes `<region>/snow/ledger/` and `brief/`),
  parameters in `snow/snow_config.yaml` (same protocol as `snotel_config.yaml`; nothing approved yet). The site: `snow.html`
  (map first since 2026-10-11: full-screen Leaflet map, scroll-wheel zoom, layer chips, basemaps Topo/Terrain/Hillshade/
  Satellite, zone tabs in a left panel that is a bottom sheet on phones, click readout of zone, surface class and
  elevation/slope/aspect, `#d=<date>&z=<zone id>` links, trip log in a dialog), `python build_snow.py` -> `web_snow/`
  (gitignored; bakes the R2 URL and the pnw window bounds), `npx wrangler deploy --config wrangler_snow.toml` (Worker
  `snow`: assets first, then `snow_worker.js` serves `/r2/<region>/snow/state/*.png` and `/r2/<region>/dem/v<n>/...` from
  the bucket through the `BUCKET` binding, because the page reads their pixels and the bucket sends no CORS header).
  Trip log: `snow/trips.json`. Offline: `snow/backfill.py` (fill archive gaps: SNODAS from NSIDC, MRMS hours from AWS;
  new files only), `python -m snow.state --start <d> --date <d>` (re-run the full model over a range from a fresh state
  after a fix), `snow/replay.py` (re-run a date range on a subset of cells), `snow/fit.py`
  (bounded parameter fit on the ledger's residuals; `snow_fit.yml` by hand proposes, `--apply` from a session changes
  `snow_config.yaml` and writes `param` ledger records), `snow/sunhours.py` (sunrise and sunset on terrain at a point, from
  the lattice's 16-direction horizons). `snow/tfield.py` builds each day's temperature field from the station network.
  Literature review and the ranked list of what to add next: `snow_research/lit_review.md` (2026-09-30).
- `tests/`: pytest, network blocked in `conftest.py`; webcams, SNOTEL, stations, air quality, the snow archive.

## How it runs (GitHub Actions, all free tier)
| Workflow | When | Does |
|---|---|---|
| `capture.yml` | every 15 min, started by Worker `radar-cron` | `python west.py` (radar of the whole West, below), then `REGION=<r> python cloud.py radar` for each region: radar/satellite frames, accumulation overlays, alerts, air quality (`airquality.py`), fires (`fires.py`), WSDOT road conditions (`roads.py`, pnw), `<r>/frames.js` |
| `hourly.yml` | minute 4 each hour, started by `radar-cron`; one job per region | `python cloud.py hourly`: snotel, stations, rivers, forecast, MRMS (Pass 2; Pass 1, then radar-only, when Pass 2 is 2 h behind), freezing level, smoke forecast (`smoke.py`, only when a new HRRR run is posted), SNODAS, webcams, avalanche, basins |
| `rivers.yml` | 15:30 UTC daily | `python rivers/run_rivers.py` → `rivers/<key>/`, `rivers/index.js` |
| `tests.yml` | every push/PR | `python -m pytest tests/ -v` |
| `snow.yml` | 09:20 UTC daily, started by `radar-cron` | `python -m snow.backfill --upload` (yesterday's archive gaps: SNODAS, MRMS hours NOAA's feed skipped), `python -m snow.state`, then `python -m snow.daily` (each skips a day already done, `--force` overrides): the surface-state model for the previous local day, then extraction, scoring and the brief through the Claude API; `<r>/snow/state/`, `ledger/`, `brief/` |
| `snow_fit.yml` | by hand | `python -m snow.fit`: replays the model around every scored report, proposes bounded parameter moves to `<r>/snow/fit/` |
| `snow_static.yml` | by hand | `python -m snow.lattice --upload`: the snow model's terrain lattice (20 USGS DEM tiles) to `<r>/snow/static/` |

GitHub's own `schedule:` fired `capture.yml` only every 2–6 h (40 runs 2026-09-20 to 09-26), so the Cloudflare
Worker `radar-cron` (`cron/`: `worker.js`, `wrangler.toml`) sends a `workflow_dispatch` on its cron triggers (capture, hourly and,
since 2026-09-30, snow: its GitHub schedule ran 6.5 h late on 09-29). Its secret
`GH_TOKEN` is a fine-grained token (this repo only, Actions read/write) that Chris made; when it expires the
dispatches fail (visible in the Worker's logs) and the GitHub schedules, kept on as a backstop, are all that runs.
The token expires 2027-09-27 (renewal steps in `cron/worker.js`). The last step of `capture.yml` is a watchdog: on a
GitHub-scheduled run it fails if the Worker has not started a run for an hour, so GitHub emails Chris. Caveat: GitHub
disables `schedule:` triggers after 60 days without a commit, and then the watchdog stops running too.
Deploy it with `npx wrangler deploy` from `cron/`.

Data goes to the public R2 bucket `radar` (https://radar-files.blackwaterlabs.org) under `<region>/`.
`cloud.py` rebuilds state from R2 each run and prunes scans older than 30 h. `r2sync.py` sets
cache headers per file type (frames immutable, `data/*.js` and `frames.js` no-cache).
Every PUT and LIST is an R2 Class A operation (free: 1 million a month, whole account). So `r2sync` skips a rewritten file
whose MD5 equals the ETag `cloud.py` listed; a state cache goes back only if the run changed it; and an hourly run exits if
the region's `stations.js` went up this UTC hour under 30 min ago (hourly.yml's `force` input overrides). List narrow
prefixes (`<region>/frames`, `<region>/data/`), never `<region>/`: pnw holds 109k slope tiles and 27.6k elevation tiles. Measured 2026-09-29:
~20k Class A a day before the smoke and snow jobs. Recheck with the bucket's Metrics tab or a read-only snapshot of
LastModified/ETag.

## Publishing the map page (no workflow does this)
```
python build_web.py      # bakes the R2 URL and region table into web/index.html
npx wrangler deploy      # Worker "radar": ./web plus site_worker.js; Node must be on PATH
```
- Since 2026-09-30 the Worker has a script, `site_worker.js`, and an R2 binding (`TILES`, bucket `radar`): assets are
  served first, and the script answers only `/<region>/dem/v<n>/<z>/<x>/<y>.png` (the sun & shade elevation tiles,
  same origin because WebGL reads their pixels and the bucket sends no CORS header); anything else goes to the assets.
- Ask Chris before deploying; he does `wrangler` and `gh` logins himself.
- Chris runs `git push` and the deploy himself from Run-button blocks (format in `../CLAUDE.md`). Run
  `build_web.py` yourself first, then hand him `npx --yes wrangler deploy` from `C:/Users/16035/Desktop/BlackwaterLabs/radar`.
  Afterwards, curl https://radar.blackwaterlabs.org/ (not `/index.html`, which answers empty) and diff it against `web/index.html`.
- `web/` is gitignored but holds the **only copies** of the icons, `manifest.webmanifest` and
  `vendor/leaflet*`. Never delete or regenerate it wholesale.
- The custom domain is attached in the Cloudflare dashboard, not in `wrangler.toml`.
- Local check: run `build_web.py`, serve `web/` with `python -m http.server <port> --bind 127.0.0.1`
  in the background, open it in the in-app browser. Data loads from live R2, so it shows real layers.

## map.html conventions
- Data comes in by `<script>` tags with a `?t=` cache-buster (the bucket has no CORS header). Globals:
  `RADAR_DATA`, `STATIONS`, `SNOTEL`, `SNOTEL_WY`, `SNOTEL_WYSTATS`, `BASINS`, `RIVERS`, `MRMS`, `SNODAS`, `FORECAST`, `FREEZING`, `ALERTS`,
  `AVALANCHE`, `WEBCAMS`, `AIRQ`, `FIRES`, `PERIMS`, `SMOKE`, `ROADS`, `VALUES`, `RADAR_WEST`.
- Panel: groups are `.sec.grp`; a layer is a `label.opt` checkbox followed by a `.subwrap data-for=<id>`
  that opens only while it is on. The group badge counts `.body > .opt > input:checked`, so sub-controls
  must not sit directly in an `.opt` under `.body`.
- "Make current map & settings my default" saves to `localStorage['radar.default']`. A new control must be
  added to `DEF_CHECKS` / `DEF_SELECTS` (or saved explicitly, like `stMode` and `stWin`), and old saved
  keys should keep restoring.
- "Share this map" (2026-12-01) builds a link from the same state (`captureState`): `?r=sierra&on=radar,stations&at=lat,lng,zoom`
  plus `b=` (basemap) and `set=key:value,...` for settings that differ from the standard opening. `on` names are the
  `DEF_CHECKS` ids without `ly`, lower-cased, so a new layer in `DEF_CHECKS` is shareable with no extra work; a new
  chip variable goes in `LINK_VARS` too. A link with `on`/`at`/`b`/`set` opens on top of the standard opening and
  leaves the viewer's saved default alone; `?r=` alone still loads the saved default. Phones get the system share
  sheet (the installed app has no browser menu), computers get the link copied. Tests: `tests/test_map_share.py`.

## Webcams (`webcams.py`, rebuilt by the hourly job)
- Sources: AlertWest (fire PTZ cams plus the DOT road, FAA and utility cams it aggregates; road vs fire comes
  from the agency in `src`, see `DOT_SRC`); USGS river (HIVIS), USGS volcano (Ashcam) and NOAA buoy cams pulled
  live each run; `webcams_extra.json`, the curated conditions cams (ski, water, town, park). The hourly job
  fetches each once and logs failures by host but drops only Brownrice offline cards: several hosts refuse or
  404 GitHub's runners while serving browsers (entries marked `robots` are never fetched, only hotlinked).
  Prune dead ones from a PC: `python cams_research/prune_extra.py` (lists), `--apply` (removes).
- Road cams within `SITE_M` (250 m) become one marker with `views`; road sites are thinned to one per
  `RURAL_KM` (3 km), or `URBAN_KM` (10 km) inside the hand-set metro circles in `URBAN`.
- The research behind the curated list (sources, URL patterns, terms, Chris's 2026-09-27 decisions) is in
  `cams_research/` (`sources_notes.md`; `make_extra.py` rebuilds the list from `combined.json`). Left out on
  purpose: ipcamlive/webcam.io cams (owner consent needed), SeeJH (Snow King's streams are SeeJH's too), Ambient Weather.
- YouTube-live cams (2026-09-27): `webcams_youtube.json` (163 cams, 19 marked `off` with the reason; kept by hand,
  `make_extra.py` never touches it) goes through `youtube.py` each hourly run, via the YouTube Data API only. Key:
  `YT_API_KEY` (Actions secret of that name; locally `youtube.env`, gitignored); no key = no YouTube cams, nothing fetched.
  `videos.list` says which ids are live and gives the thumbnail URL; a gone or ended stream triggers `search.list` on
  its channel, matched by the cam's `match` word (else its last title, else the channel's only stream); the new id is
  kept in `<region>/data/youtube_cache.json` (in `cloud.py STATE_FILES`; the `_cache.json` name keeps r2sync from
  publishing it). Quota: free 10,000 units/day per key; worst case ~5,200/day (`SEARCH_CAP` 10 searches per region
  per 24 h at 100 units, `videos.list` ~220/day); each run logs its units. They go to `WEBCAMS.yt`, not `cams`, so a
  page without the YouTube credit never shows them. Check the list against the API from a PC:
  `python cams_research/youtube_enrich.py` (4 units; `--search N` costs 100 each).
- YouTube terms (Developer Policies, read 2026-09-27) and how they are met: the job calls only
  `www.googleapis.com/youtube/v3` (never i.ytimg.com or youtube.com; the key rides in a header); API data is refreshed
  hourly, state unconfirmed for 30 days is dropped, and API-learnt channel ids and titles stay in the state file, not
  the list; the popup shows the YouTube icon and name linked to the video, says what is not from YouTube, and links
  YouTube's Terms and Google's Privacy Policy; `terms.html` (copied into `web/` by `build_web.py`, linked at the foot
  of the panel) is the site's terms and privacy notice.
- NPS cams: `python cams_research/refresh_nps.py` refreshes them with Chris's key from `nps.env` (gitignored).

## Rules
- Free tier only: GitHub Actions, R2, Workers. Do not scrape NWAC (its API is for approved researchers);
  Synoptic is paid; never reuse tokens found in web pages.
- `r2.env`, `nps.env`, `youtube.env` and `avcan.env` are private and gitignored: never print or commit them, and leave `*.env`
  out of any grep whose output is shown.
- Station windows (`stations.py WINDOWS = [1, 3, 6, 12, 24]`) are shared by every station source, the
  interpolation (`interp.py`) and the map's window chips.
- AgriMet precipitation (`stations.agrimet`, 2026-12-26): `api.weather.gov` relays Reclamation's AgriMet stations with
  temperature and wind but no rain gauge; weather.gov's own station pages get it from Synoptic (paid, not used). The
  accumulator (PC, inches, 15 min) comes from Reclamation's Hydromet service, `usbr.gov/pn-bin/instant.pl?list=<id> pc,...`
  (40 stations a request; station list `usbr.gov/pn/agrimet/agrimetmap/usbr_map.json`, kept in `station_meta_cache.json`).
  Each station is stamped in its own clock and the file does not say which, so stamps are never converted: a total is the
  newest reading minus the reading w hours earlier, and the window ends at the gauge's newest report. A gauge the NWS feed
  also has (same id) keeps one dot, marked `psrc: "AgriMet"`; the rest are their own dots (`src: "AgriMet"`, precipitation
  only, no report time). The same merge (`stations.merge_into_nws`) folds a HADS gauge into the NWS record of the same
  id (`psrc: "HADS"`, with its snow, swe and depth): 54 pnw stations were drawn twice before 2026-12-26. Outside airports
  the NWS feed has no precipitation at all, so a non-airport NWS dot has precipitation only through one of these two.
  usbr.gov drops or stalls about one request in three (GitHub's runners and this PC alike), so each request gets one 45 s
  try and one retry inside a 150 s budget, and regions with no AgriMet state (`AGRIMET_STATES`; ne) ask nothing.
  A station whose request got no answer keeps its last good totals for up to 3 h (`agrimet_cache.json`, in `cloud.py
  STATE_FILES`), marked `pstale` (epoch fetched); the page shows `¡` beside each such value and says when it was
  received (Chris, 2026-12-26). A gauge that answered with nothing is not carried.
  Guards and what set them are in the function's docstring. Data are preliminary (Reclamation's notice).
- SNOTEL is pulled once per hourly run by `snotel.py` (74 h hourly incl. soil sensors, SCAN soil sites, BC automated
  pillows daily); `stations.py` takes its records from there. New snow from any depth sensor is `newsnow.py`'s storm
  total; its parameters are in `snotel_config.yaml`, the method check in `snotel_check/` (method card `METHOD.md`),
  anomalies in `ANOMALY_LOG.md`.
- SNOTEL popup mini plot (`snotel_wy.py`, 2026-12-24, hourly job after `stations`): a small copy of NRCS's period-of-record
  SWE plot. History (min, 10/30/70/90th percentiles, max, 1991-2020 median, median peak) is NRCS's own, from the CSV behind
  each plot page (`.../site-plots/POR/WTEQ/<ST>/<name>.csv`), refetched every 30 days, 60 stations a run; this water year's
  daily SWE comes from AWDB once a day, from 6 AM local. Ask AWDB for `periodRef=START`: its default stamps the same value a
  day earlier than NRCS's plots and reports do. Writes `data/snotel_wy.js` (tenths of an inch) and `data/snotel_wystats.js`
  (hundredths, day-to-day differences; ~1.7 MB for pnw, ~350 KB compressed), state `snotel_wy_cache.json`. The page loads
  both only with the layer on (`loadSnWy`, `snPlot`); missing days stay gaps.
- Radar of the whole West (`west.py`, 2026-12-24, first step of the 15-minute job; `region.WEST`): each region still makes its own
  5x5-tile frames at 512 px per tile (`cref.py`); `west.py` adds one shared picture per scan for `pnw`, `sierra`, `utco`, `imw`
  (not `ne`): zoom-7 tiles x 17-27, y 40-52 (132.19-101.25 W, 29.54-55.78 N) at 256 px per tile, about the source's 0.01 degrees.
  The page (`radarWide` in `map.html`) draws it with the region's window cut out, loads it only while the view reaches past that
  window, and matches scans by exact epoch time (`west/` names are UTC, region names local). R2 `west/`: `frames/radar`,
  `frames/dbz`, `frames/accum/sum12h|sum24h.webp`, `frames.js` (`window.RADAR_WEST`), pruned at 30 h; missing scans of the last
  24 h are refilled 24 a run. The page uses the shared 12/24 h sum once it holds 90 % as many scans as the region's own and is under
  an hour behind it. MRMS ends at 130 W and 55 N and has no coverage far offshore; no RainViewer fallback outside the region windows. The
  regions skip a scan newer than the shared picture's newest (`cref.west_newest`), so a frame never lacks its surroundings.
  Rain totals (`accum`), click-anywhere values and every other layer stay on the region window; a click outside it says so and
  links to the region that holds the spot. About 670 Class A operations a day. Check without uploading: `python west.py <folder>`.
- Air quality (`airquality.py`, 15-minute job): permanent monitors show AirNow's `PM25_AQI` unchanged (AirNow
  guidelines); only temporary monitors (USFS AirFire export) get AQI from `aqi_from_pm25` (EPA 2024 breakpoints).
  Never take times from `AirNowWildfire.csv` (its rows carry the file's hour; values are 1-3 h older). State:
  `aq_cache.json`. Check a region with `python smoke_research/aq_check.py <region>` (no upload); preview the page with
  `smoke_research/aq_serve.py`. Spec and parameter ledger: `docs/superpowers/specs/2026-09-27-air-quality-layer-design.md`;
  sources and endpoints: `smoke_research/sources_notes.md`.
- Fires (`fires.py`, 15-minute job, after air quality): every fire the agencies list as
  current (WFIGS for the US, CWFIF joined with BC Wildfire Service by fire number for
  Canada), styled by activity: active = edited within 72 h, or a hotspot linked in the last
  24 h, or Canada out of control / being held; 100 % contained is quiet unless it has hotspots
  (Chris kept this rule 2026-09-28; measured alternatives are in the spec, "Activity rule:
  alternatives"). Complex children are not incidents, but their perimeters and GOES links are
  relabelled to the parent through WFIGS `CpxID`. Perimeters are refetched only when a layer's
  edit stamp changes; hotspots come from FIRMS 48 h + NGFS 24 h (newest detection per tracked
  feature; unconfirmed shown hollow); the page ages hotspots by the time since `FIRES.updated_t`.
  State `fires_cache.json` (keeps raw ids). Check a region with `python
  smoke_research/fires_check.py <region>` (no upload); preview with `smoke_research/fires_serve.py`
  (port 8796; it reads `web/index.html` once at start, so restart it after `build_web.py`). Spec
  and ledger: `docs/superpowers/specs/2026-09-28-fires-layer-design.md`; anomalies in
  `ANOMALY_LOG.md`.
- Smoke forecast (`smoke.py`, hourly job, after freezing level): HRRR near-surface smoke (`MASSDEN` 8 m) for f01-f48 of
  the newest complete 00/06/12/18Z run, one byte-range request per hour from AWS `noaa-hrrr-bdp-pds` (the record is
  found by its `.idx` text). It builds only when a newer run's f48 index exists (a run reaches the map ~2 h 05-25 min
  after its start), into the frame slot (`a`/`b`) the live `smoke.js` is not using, so an upload never pairs one run's
  image with another's time; a failed hour aborts and keeps the previous run. Colours: transparent < 2 ug/m3, light
  smoke 2-9.0 grey, then the PM2.5 AQI categories (9.1, 35.5, 55.5, 125.5, 225.5; judgment calls in the spec ledger).
  PNW north of the model's edge (~50-52 N, 18 % of the window) is masked and the edge drawn dashed. Click-anywhere reads
  `data/values/smoke_<slot>.js` (128 x 128 cells x 48 h, tenths of ug/m3). State `smoke_cache.json`. About 51 R2
  writes per new run per region (<= 32k a month). Check a region with `python smoke_research/smoke_check.py <region>`
  (no upload; geometry check against ecCodes' own coordinates, monitors check with a shift test, figure); preview with
  `smoke_research/smoke_serve.py` (port 8797; restart after `build_web.py`). RRFS (operational 2026-10-14) stays off
  until it is on AWS and checked side by side (spec, "RRFS: when and how to switch"). Spec and ledger:
  `docs/superpowers/specs/2026-09-28-hrrr-smoke-layer-design.md`; anomalies in `ANOMALY_LOG.md`.
- Sun & shade (`terrain/`, 2026-09-30): Terrarium elevation tiles built on the PC from the slope build's 3 m DEMs
  (`terrain/build_terrain.py`, QGIS Python) and uploaded once to R2 `pnw/dem/v1/` (`terrain/upload_tiles.py`); the page
  traces terrain shadows on the GPU (`SUN_FS`) and the click readout runs the same walk in JavaScript (`// BEGIN sunShade`,
  tested by `tests/test_map_sunshade.py`). Method card `terrain/METHOD.md`, parameters `terrain/terrain_config.yaml`,
  checks and gotchas `terrain/README.md`, spec `docs/superpowers/specs/2026-09-30-sun-shade-layer-design.md`.
- Coastal (2026-10-13, pnw only: `"coastal": True` and `"marine_cwa"` in `region.py`; other regions can turn it on, the
  sources are national): `buoys.py` and `tides.py` run in the half-hour slot, `marine.py` and `sst.py` in the hourly
  slot (`data/buoys.js`, `tides.js`, `marine.js`, `sst.js` + `frames/sst/sst.webp` + `values/sst.js`; state
  `tides_cache.json` holds station lists and a day's predictions, refreshed 60 stations per run). Sources and credits
  the page must keep: NOAA NDBC (public domain; the 3 m buoys' waves come from `realtime2/<id>.spec`, not
  `latest_obs.txt`), CDIP ("Data courtesy of CDIP"), Environment and Climate Change Canada buoys from the Datamart
  SWOB-ML (NDBC's relay drops their direction and period), NANOOS / UW APL (Cha'ba, the Sound met buoys), Backyard
  Buoys (Quileute Tribe / Quinault Indian Nation, **CC BY-NC 4.0**: non-commercial only, Chris accepted 2026-10-13),
  NOAA CO-OPS tides and current predictions (no live current meter in the window works), Canadian Hydrographic
  Service tides (licence: **not for navigation, no commercial derivatives**; accepted 2026-10-13, notice in the popup),
  NWS coastal-waters zones and surf-zone forecasts (SEW issues none), NOAA CoastWatch Geo-Polar Blended SST (5 km,
  two days behind). Marine (`PZ`) alerts are pulled with the state alerts and clipped to the window (`alerts.in_window`).
  Tide curves between predicted extremes are a cosine (judgment call; the extremes are exact). Spec and parameter
  ledger: `docs/superpowers/specs/2026-10-13-coastal-section-design.md`; sources and the deferred list (HF radar
  currents, HRDPS, biotoxin layers, the full spot table): `coastal_research/CATALOG.md`;
  checks: `coastal_research/CHECKS.md`. No name or email goes into a header these modules send.
- Surface currents (`currents.py`, 2026-10-13, hourly slot after `sst`, `"coastal"` regions): reads NOAA SSCOFS (4 cycles a day,
  03/09/15/21Z) and WCOFS (03Z, interpolated in time to SSCOFS's hours) as surface slices over the CO-OPS OPeNDAP server
  (`opendap.co-ops.nos.noaa.gov/thredds/dodsC/NOAA/<MODEL>/MODELS/...regulargrid.fNNN.nc`), netCDF4, 3 worker processes per
  model. Writes `frames/currents/<cycle>/hNN.png` (hours 1-24; RGB = u, v at 2 cm/s steps around 128; B = 255 valid),
  `data/currents.js` and state `data/currents_cache.json`. r2sync uploads the PNGs immutable; `cloud.py` prunes cycles older
  than 30 h by the hour in the cycle name. `site_worker.js` proxies `/<region>/currents/<cycle>/hNN.png` to R2 under `frames/`.
  A land mask on the output grid (`currents_landmask_<region>.png`, 1-bit, built once on a PC by
  `coastal_research/make_landmask.py` from the GSHHG full-resolution shoreline; cell centre in a land polygon = land) blanks the
  shelf model's 4 km cells where they reach over the shore (2026-10-15: Chris saw flow lines a mile inland); the page also kills
  a particle as soon as the cell under it is land. Rebuild the mask for any new coastal region.
  The page draws a canvas particle layer (`lyCurrents`, Coastal group): hour slider, Play, knots legend, "not for navigation"
  note; credit "NOAA CO-OPS SSCOFS and WCOFS operational forecast models". Spec
  `docs/superpowers/specs/2026-10-13-currents-flow-layer-design.md`.
- Swell forecast (`swell.py`, `nwps.py`, 2026-10-15, hourly slot after `currents`, `"coastal"` regions): GFS-Wave west-coast
  0.16° grid from AWS `noaa-gfs-bdp-pds` by byte range (through each step's `.idx`), four runs a day, 3-hourly to +168 h, three
  swell partitions. Writes `frames/swell/<cycle>/sNN.png` (three bands stacked, partition 1 on top; RGB = height 0.1 m, period
  0.5 s, direction/2; B 255 = nodata), `data/swell.js`, `data/swell_points.js` (buoy point series), state `swell_cache.json`.
  NWPS from NOMADS (offices sew, pqr, mfr): `filter_wrnwps.pl` subset of shts/perpw/dirpw, whole file as fallback. **No partitions,
  so the band is total swell.** sew has only the ~4 km CG1; pqr and mfr have ~0.4-0.7 km nests CG2-CG4. The "CG2" of sew and
  "CG5" of pqr/mfr are ~5 km copies with heights about a quarter of CG1's, so they are skipped.
  3-hourly to +72 h on the 0.01° grid, with the currents land mask. Writes `frames/nwps/<cycle>/hNN.png`, `data/nwps.js`,
  `data/beaches.js` from `surf_spots.json` (29 documented spots; sample point = nearest nest water cell within 3 km seaward along
  the facing), state `nwps_wave_cache.json` (`nwps_cache.json` is the river forecast's).
  Worker route `/<region>/(currents|swell|nwps)/...` serves the PNGs from R2. Page layers `lySwell`, `lyBeaches`; buoy popup charts.
  Credits: "NOAA GFS-Wave (WAVEWATCH III)", "NOAA NWPS (Seattle, Portland, Medford offices)". Spec `docs/superpowers/specs/2026-10-15-swell-forecast-design.md`.
- Road conditions (`roads.py`, 2026-12-24, 15-minute job after fires, regions with `"wsdot": True`, pnw only): WSDOT's keyless
  ArcGIS services under `data.wsdot.wa.gov/arcgis/rest/services/TravelInformation/`: `TravelInfoMtPassReports` (16 passes) and
  `TravelInfoRoadAlerts` (layers 0 points, 1 lines, 2 closures; dates are true UTC). Writes `data/roads.js` (`window.ROADS`,
  ~75 kB, one PUT a run); no state file. A failed request raises and the site keeps the previous file; the page flags a file
  over an hour old. The keyless pass service has **no temperature and an empty report time** (Tiger Mountain's report was 3 days
  old on 2026-12-24), so the card says so. With the Actions secret `WSDOT_ACCESS_CODE` (free Traveler Information API code, tied to
  an email; Chris requests it at wsdot.wa.gov/traffic/api) the passes come from that API with both; not yet run against the live API.
  Never log its URL (the code is in it). Text is WSDOT's as published, minus HTML tags; only the marker colour is ours
  (`roads.status`, word rules, worst first: closed, chains, traction, snow/ice/slush/frost, wet, bare, else grey). Rest-area
  notices are dropped; roadwork is behind the `roadWork` checkbox. Terms: "low volume" use, as is, no warranty; credit "Washington
  State Department of Transportation" (panel, `terms.html`). `data.wsdot.wa.gov/travelcenter/*.json` and the wsdot.com pages' own
  service are undocumented: not used. Check without uploading: `python roads.py <folder>`, then compare with
  wsdot.com/travel/real-time/mountainpasses/<pass>. Page layer `lyRoads`, under SNOTEL.
- Avalanche Canada (`avcan.py`, 2026-12-24, called by `avalanche.py` in the hourly slot, regions with `"avcan": True`: pnw, imw):
  `https://api.avalanche.ca/forecasts/en/areas` and `/products`, one request each a run, joined on `area.id`; key only from
  `AVCAN_API_KEY` (Actions secret; locally `avcan.env`, a bare key, never print it) in the `x-api-key` header. No key = no request.
  Written as `AVALANCHE.ca = {status, updated_t, features}`, **never into `AVALANCHE.features`**: the snow model reads those, and the
  API terms keep these forecasts out of derived products and AI. A failed or keyless fetch writes `status: "unavailable"` (nothing is
  carried over; the page says so) and leaves the US zones alone. Terms the page must keep: names, ratings and times as published, standard
  danger colours; a visible text credit "Avalanche forecast from <owner>" (the API's `owner.display`: Avalanche Canada, Parks Canada,
  Kananaskis, Avalanche Québec) linked to that region's forecast `url`, also in the map's corner and the panel; no logo; issue and
  expiry times on card and readout; expired = no ratings, no colour, "expired" with the time; no forecast = grey and said so; **no
  forecast text** (highlights, summaries, problems); the readout calls it the regional forecast, not the clicked spot's. Judgment calls:
  the day in force is the first whose published time (its end) is still ahead, as in the API's `/metadata` icons; No Rating and Early
  Season are grey. Special Public Avalanche Warnings (Chris, 2026-12-24) are shown in red on card, tooltip and readout by their
  published title and link only, never body text: each product's `notifications` of type `spaw`; type `info` is dropped. The API
  gives a warning no end time, so a copy over 2 h old says when it was fetched. A warning does not change the map colour. Check without uploading:
  `REGION=pnw python avalanche.py <folder>`, then compare with the region's page on avalanche.ca. Page block `// BEGIN avcan`.
- Ideas Chris has parked for this site: `BlackwaterLabs/NEXT_PROJECTS.md`, "Radar-site ideas parked for later".

## Gotchas
- `core.autocrlf=true`, no `.gitattributes`: files are LF in the index; git's CRLF warnings are harmless.
- `capture.capture_all()` run locally **uploads to the live bucket** whenever `r2.env` exists (`r2sync.sync`
  at the end), with frame names in this PC's Pacific time. To test a region without publishing, call the
  job modules' `build()` directly, or run with `r2.env` renamed.
- `capture.py` run locally stops at 10:00 or when a STOP file appears (`start_capture.cmd` is legacy;
  capture runs on Actions now).
- Slope from a DEM: compute it in true ground metres (UTM). In web-mercator metres it under-reads by
  cos(latitude); at 47°N a 35° slope comes out near 25°.
- Chris's router caches NXDOMAIN for new hostnames; test a new subdomain on his phone or 1.1.1.1.

## Timeline
- 2026-09-13: pipeline, map, Actions, multi-region engine, MRMS reflectivity (RainViewer fallback),
  stations, USBR snow-to-flow, saved defaults.
- 2026-09-14: `solsat.py`; `rivers/` daily analysis (Peshastin default gauge; Plain, Icicle, ENSO added).
- 2026-09-25/26: pytest suite for `solsat.py` (PR #1, the only merge).
- 2026-09-26: layer-panel reorder; slope-angle layer from WA lidar started (see `HANDOFF.md`).
- 2026-09-27: `solsat.py`, its tests and workflow moved to the roaring repo.
- 2026-09-27: SNOTEL layer (spec `docs/superpowers/specs/2026-09-27-snotel-layer-design.md`); new snow as a storm total.
- 2026-09-27: YouTube-live webcams through the YouTube Data API (`youtube.py`, `webcams_youtube.json`, `terms.html`).
- 2026-09-28: Air quality section (AQI stations, AirNow interpolated AQI); spec
  `docs/superpowers/specs/2026-09-27-air-quality-layer-design.md`.
- 2026-09-28: Smoke & fires section, phase 2 (fires, perimeters, satellite hotspots); spec
  `docs/superpowers/specs/2026-09-28-fires-layer-design.md`.
- 2026-09-28: snow-conditions tracker started: design spec, season archive (`snow/`), NWAC access request drafted.
- 2026-09-29: snow tracker: terrain lattice (USGS DEM, ESA WorldCover canopy), solar term, surface-state model, ledger and
  LLM passes, `snow.html`; workflows `snow.yml`, `snow_static.yml`.
- 2026-09-28/29: Smoke & fires section, phase 3 (HRRR near-surface smoke loop, `smoke.py`); spec
  `docs/superpowers/specs/2026-09-28-hrrr-smoke-layer-design.md`. Built and released in one session without review stops.
- 2026-09-30: Sun & shade layer (Terrain group): GPU terrain shadows for any date and time, click readout of sun windows;
  elevation tiles in `terrain/`, served by the new `site_worker.js`. Built in one session after Chris approved the design.
- 2026-10-13: Coastal group (pnw): buoys and shore stations (waves, wind, water temperature), tides and tidal currents,
  NWS marine and surf-zone forecasts, satellite SST; marine alerts; 23 ocean-facing webcams. Spec
  `docs/superpowers/specs/2026-10-13-coastal-section-design.md`; research `coastal_research/`.
- 2026-10-13: Surface currents flow layer (Coastal group): NOAA SSCOFS + WCOFS surface fields as animated particles; spec
  `docs/superpowers/specs/2026-10-13-currents-flow-layer-design.md`.
- 2026-10-15: Swell forecast (Coastal group): GFS-Wave offshore swell partitions to 7 days, NWPS nearshore swell, buoy forecast charts, 29 surf beaches; spec `docs/superpowers/specs/2026-10-15-swell-forecast-design.md`.
- 2026-12-24: Road conditions layer under SNOTEL (`roads.py`, WSDOT passes, road reports, closures, incidents).
- 2026-12-24: Avalanche Canada regions in the avalanche layer (`avcan.py`, pnw and imw).
- 2026-12-24: Radar loop and 12/24 h radar sums cover the whole West from any western region (`west.py`).
