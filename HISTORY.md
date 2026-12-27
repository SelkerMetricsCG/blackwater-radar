# Blackwater Radar: history

Append-only, one dated entry per milestone, newest at the bottom. File-level detail is in `git log`;
the state of open work is in `HANDOFF.md`.

## 2026-09-13 to 2026-10-15: site built (backfilled 2026-12-01 from HANDOFF.md and the git log)
- 230 commits from `6656a38` (2026-09-13, capture pipeline, map page, GitHub Actions runner) to `d831879`
  (2026-10-15, swell look chips). Chris decided each layer's design; sessions built and released them.
- What landed: five regions; MRMS radar, satellite, stations, SNOTEL, SNODAS, forecasts, rivers, webcams,
  avalanche, air quality, fires, HRRR smoke, slope angle, sun and shade, ski reports, coastal layers.
  Numbered sections in `HANDOFF.md` give each one's release commit and checks.

## 2026-12-01: shared links and "Share this map"
- What: links now carry the layers, view, basemap and settings (`?r=sierra&on=radar,stations&at=39.100,-120.200,8`),
  and a "Share this map" button under the saved-default button makes one. Phones get the system share sheet,
  computers get the link copied.
- Why: Chris wanted to text a friend the Sierra map with precipitation stations already on. The installed phone
  app has no browser menu to share from, and Android opens radar links in the app rather than the browser.
- Who decided: Chris asked for the link option and the share button. Claude chose the link format and that a
  shared link leaves the viewer's own saved default untouched.
- Files: `map.html`, `tests/test_map_share.py`, `CLAUDE.md`, `HANDOFF.md`.

## 2026-12-01: NWS forecast link over water
- What: the point popup always shows the NWS forecast link where NWS covers the spot. Over water it reads
  "NWS marine point forecast", with a line saying NWS has no hourly forecast there.
- Why: Chris clicked the Santa Barbara Channel and got no NWS link. NWS's hourly API answers "Marine Forecast
  Not Supported" for ocean points, and the popup hid the link with the chart. NWS's own forecast page still gives
  a marine point forecast there. Chris suspected clicking over radar echoes; a land click under 2.5 in of radar
  rain showed the link normally, so radar was not the cause.
- Who decided: Chris asked for the fix. Claude chose the wording.
- Files: `map.html`, `HANDOFF.md`.

## 2026-12-13: SNOTEL popup link opens the snow water equivalent plot
- What: for Pacific Northwest SNOTEL sites (WA, OR, ID, MT; the PNW map also holds Montana sites) the popup link now opens
  NRCS's period-of-record plot, `nwcc-apps.sc.egov.usda.gov/awdb/site-plots/POR/WTEQ/<state>/<station name>.html?showYears=<water year>`,
  and reads "snow water equivalent plot". Water year is computed from the date (next year from October on). Other regions
  and SCAN sites keep the NRCS site page. Hozomeen Camp has no SWE sensor, so it opens the snow depth plot (SNWD).
- Why: Chris asked for links to go to the SWE figure instead of the page of tables.
- Checked: all 260 PNW SNTL sites tested with curl against the plot URL (259 returned 200; Hozomeen Camp 404 for WTEQ, 200 for SNWD; a made-up name returns 404, so 200 means a real plot page).
- Who decided: Chris asked; Claude chose to include Montana and the Hozomeen exception.
- Files: `map.html` (`snLink`, `snCard`), `HISTORY.md`.

## 2026-12-13: "Show my location" button under the zoom buttons
- What: a button under the map's plus/minus (top right) asks the device for its position once per tap, centres the map
  there (zoom 11 or closer) and draws a blue dot with a faint ring for the reported accuracy radius. No tracking, nothing saved.
  If location is blocked or unavailable it says so in a message.
- Why: Chris expected a locate-me button there; the page never had one (only the first-visit region pick used location).
- Checked: locally with a stand-in position near Stevens Pass (button sits under the zoom buttons, dot and ring drawn,
  map centred, no console errors); 125 map tests pass. The real permission prompt on a phone is not checkable here.
- Who decided: Chris asked; Claude chose one fix per tap and the zoom level.
- Files: `map.html`, `HISTORY.md`.

## 2026-12-24: station popups wait for the pointer to rest
- What: markers that open their card on hover (weather stations, SNOTEL, ski areas, fires, air-quality monitors) now
  open it only after the pointer has stayed on the marker for 350 ms (`HOVER_MS`, one helper `hoverPopup`). Leaving
  sooner cancels it. A click or tap still opens at once.
- Why: Chris found that moving the mouse across the map popped every station it crossed.
- Checked: locally in the in-app browser with weather stations on: brushing five markers at 60 ms each opened nothing;
  resting on one showed no card at 200 ms and the card at 500 ms; a click opened at once. 125 map tests pass.
- Who decided: Chris asked for a small delay; Claude chose 350 ms.
- Files: `map.html`, `HISTORY.md`.

## 2026-12-24: aggregated 12 h and 24 h radar under Radar loop
- What: two on/off chips under Radar loop, "Aggregated 24 hour radar" and "Aggregated 12 hour radar". Each shows the
  per-pixel sum of radar intensity (dBZ) over every scan in the window: no echo adds 0, an echo adds its dBZ. No
  rain-rate conversion, no time weighting. The 15-minute job builds both (`accumulate.radar_sum`, files
  `frames/accum/sum12h.webp`, `sum24h.webp`; `frames.js` gains `radar_sum` and `sum_legend`). While a chip is on it
  replaces the loop's frames. The choice is kept by saved defaults and shared links (`radSum`).
- Why: Chris asked for it, as a literal sum of intensity rather than a rainfall estimate.
- Judgment calls (Claude, not yet approved by Chris): echoes below 0 dBZ add 0; the colour bins (`SUM_BINS`, 20 to
  4,000 summed dBZ, same for both windows); the loop is hidden while a sum shows. Ground clutter near the radars adds
  up too, because nothing is filtered.
- Checked: on the 144 real pnw scans of 23-24 Dec 2026 the sum matched a separate pixel-by-pixel loop at 3 pixels per
  window (peak 5,101 in 24 h, 2,765 in 12 h); `tests/test_radar_sum.py`; 130 map tests pass.
- Files: `accumulate.py`, `capture.py` (`write_manifest`), `map.html`, `tests/test_radar_sum.py`, `HISTORY.md`.

## 2026-12-24: drop a pin on the map
- What: right-click the map (long-press on a phone), or "Pin this spot" in the click popup, drops a small dark dot
  with a white ring. Click a pin to name it or remove it. Pins draw above the radar and every marker (pane `pins`),
  and are kept in the browser (`localStorage['radar.pins']`, one list for all regions). They are not part of saved
  defaults or shared links.
- Why: Chris wanted to mark Stevens Pass and watch the radar loop at full opacity pass over it; with the loop opaque
  the basemap can't be read.
- Who decided: Chris asked and approved the design (right-click plus the popup link, pins left out of shared links).
- Checked: locally in the in-app browser: right-click dropped a pin within 1 px of the pointer; naming it "Stevens"
  showed the label and saved it; the popup link dropped a second; Remove deleted it; the pin was still there after a
  reload; visible with the radar at opacity 1. 125 map tests pass. Long-press on a real phone is not checkable here.
- Files: `map.html`, `HISTORY.md`.

## 2026-12-24: SNOTEL popup shows a mini version of the NRCS plot
- What: the SNOTEL station card now draws a 280 px copy of NRCS's period-of-record snow water equivalent plot: this water
  year's daily line, the 1991-2020 median, lowest and highest year, NRCS's percentile shading and the median-peak mark, Oct 1
  to Sep 30, with hover values. The link below it is unchanged. New module `snotel_wy.py` (hourly job, after stations).
- Why: Chris asked for the station card to show a mini version of the figure on the official SNOTEL site.
- How: NRCS's own statistics from the CSV behind each plot page (every 30 days, 60 stations a run) and daily values from the
  AWDB API once a day. AWDB's default dates daily values one day earlier than the plot; `periodRef=START` matches it.
- Checked: this year's values and medians equal those in NRCS's plot page and its report generator on three dates each at
  Stevens Pass, Easy Pass (high), Miller Woods (low), Holland Meadows (stopped Dec 18) and Bear Saddle (missing days); Satus
  Pass (short record) equals the plot, and the report has no 1991-2020 median for it. The statistics in the four regions'
  files decode back to the downloaded CSVs without a difference. The plot was rendered on a page of its own for eight
  stations. Not checked: the popup in the real map page (no `web/` in the worktree), and when AWDB posts the day's value.
- Who decided: Chris asked for the mini plot. Claude, not yet approved by Chris: showing all of NRCS's shading in muted
  colours; the period-of-record median where NRCS has no 1991-2020 one (as its plot does); the 30-day, 60-per-run and 6 AM
  settings; two files per region; the plot in every SNOTEL region, although only Pacific Northwest links open the NRCS plot.
- Files: `snotel_wy.py`, `capture.py`, `cloud.py`, `map.html`, `tests/test_snotel_wy.py`, `tests/test_map_snotel.py`,
  `tests/fixtures/snotel_por_stevens_pass.csv`, `CLAUDE.md`, `HISTORY.md`.

## 2026-12-24: road conditions layer from Washington State DOT
- What: a "Road conditions (WSDOT)" layer directly under SNOTEL, Pacific Northwest only: 16 mountain pass reports, road
  reports, closures (dashed lines), incidents, and roadwork behind a checkbox. Cards show WSDOT's own text, each direction's
  restrictions, weather, the time where WSDOT gives one, and a link to WSDOT. New module `roads.py` in the 15-minute job.
- Why: Chris asked for a WaDOT layer that overlays road conditions, under SNOTEL.
- Source: WSDOT's keyless ArcGIS services. They leave out the pass temperature and report time. The Traveler Information API
  documents both but needs a free access code tied to an email; `roads.py` uses it when the secret `WSDOT_ACCESS_CODE` exists.
  No code was requested.
- Checked: pulled live 08:57 PST and compared with WSDOT's pass pages: road, weather, elevation and both directions'
  restrictions agree for Snoqualmie, Mt. Baker, Stevens, White, Satus and Tiger Mountain. Alert times are true UTC (a collision
  "beginning at 5:57 am" was last changed 14:40 UTC, 6:40 PST). Tests on recorded answers. Not checked: the page in a browser
  (no `web/` in the worktree), the Traveler API path against the live API, alerts against WSDOT's map.
- Who decided: Chris asked for the layer and its place. Claude, not yet approved by Chris: keyless source first; the colour word
  rules (any mention of snow, ice, slush or frost counts as snow/ice; chains only for heavy vehicles counts as traction tires;
  "advised" does not count); rest-area notices left out; roadwork off by default; a line's marker sits on one of WSDOT's own
  points; the one-hour stale warning; the 15-minute slot.
- Files: `roads.py`, `capture.py`, `region.py`, `build_web.py`, `.github/workflows/capture.yml`, `map.html`, `terms.html`,
  `tests/test_roads.py`, `tests/test_map_roads.py`, `tests/fixtures/wsdot_2026-12-24.json`, `CLAUDE.md`, `HISTORY.md`.

## 2026-12-24: no email address in the jobs' User-Agent
- What: the User-Agent that 17 pipeline modules send (radar, alerts, stations, forecast, rivers, satellite, webcams,
  avalanche, the snow archive modules and others) now reads `RadarTracker/1.0 (weather map; radar.blackwaterlabs.org)`.
  It used to carry a personal email address.
- Why: the rule that no name or email goes into a header the jobs send. The site address stays as the contact the
  Weather Service asks automated clients to give.
- Who decided: Chris, after two agents flagged it.
- Checked: no email address left in the tracked files; the full test suite passes apart from the 3 known local-only failures.
- Files: the `UA =` line of each module, `HISTORY.md`.

## 2026-12-24: hover card closes when the mouse moves; a click pins it
- What: on the map, a station's card still appears after the pointer rests on it for 350 ms (`HOVER_MS`), but it now closes
  as soon as the mouse moves more than 4 px (`HOVER_SLACK`) or leaves the window. Clicking the station pins the card (the same
  card, no close and reopen); a pinned card closes as before (×, a map click, clicking another station). Applies to every
  marker that uses `hoverPopup`: weather stations, SNOTEL, road conditions, ski areas, fires, air-quality monitors.
- Why: Chris, 2026-12-24 10:02: the card should only stay up if you actually click the station.
- Who decided: Chris asked for the behaviour. Claude, not yet approved by Chris: the 4 px tolerance; no hover card opens
  while any popup is open (a pinned card or the click-anywhere readout), so hovering never replaces a pinned card; a hover
  card does not pan the map (near an edge it can be partly off screen until clicked) and ignores the pointer.
- Checked in the browser on the local build (weather stations, mouse): rest shows the card; an 8 px move closes it; resting
  again shows it; click pins it and it survives moving away and resting on another station; clicking another station
  switches; × closes; no console errors. `node --check` and `tests/test_map_*.py` (126 passed) by the Sonnet agent that
  wrote it. Not checked: fire icons, road lines, SNOTEL, touch (a long press without a tap), the live site.
- Uses Leaflet internals (`_openPopup`, `_adjustPan`, `map._popup`): recheck if Leaflet 1.9.4 is ever upgraded.
- Files: `map.html` (`hoverPopup`, `.hoverpeek`), `HISTORY.md`, `HANDOFF.md`.

## 2026-12-24: Avalanche Canada regions in the avalanche layer
- What: the avalanche checkbox (`lyAvy`, now labelled "Avalanche forecast (US + Canada)" in pnw and imw) also draws the Canadian
  forecast regions that touch the window: 16 in pnw, 6 in imw. A region's card lists the alpine, treeline and below-treeline ratings
  for each published day, issue and expiry times, and a credit linked to that forecast. The click readout has the same for the day in
  force. New module `avcan.py`, called by `avalanche.py`; new Actions secret `AVCAN_API_KEY`.
- Why: Chris asked for Canadian avalanche forecasts and accepted Avalanche Canada's API terms (v1, 17 Dec 2026). The terms decide
  the wording, the links, the times, the missing forecast text, and that the snow model never sees the Canadian ratings (they sit in
  `AVALANCHE.ca`, apart from `features`).
- Special Public Avalanche Warnings: Chris decided to show them before release. The region's card, tooltip and readout give the
  warning's published title ("SPAW In Effect") in red, linked to avalanche.ca/spaw, also when the forecast has expired; the map colour
  does not change. The API sends no start or end time with it (avalanche.ca says through Dec 28). Claude's calls, not yet approved:
  a copy over 2 h old adds the time it was fetched; type `info` notices (closures) are left out.
- Checked: five regions (Coquihalla, Akamina/Lizard, Glacier, Waterton, Kananaskis) agree with their avalanche.ca pages on every
  rating, day and time. The day rule agrees with the API's own map metadata for all 24 regions at five times.
  Not checked: the page in a browser; off-season answers of the API (none in December); a run on Actions with the secret.
- Judgment calls by Claude, not yet approved by Chris: the map colour uses the first day whose end time is still ahead; an expired
  forecast hides its ratings; a failed fetch shows "not available" for that hour, with no carry-over from the last run; No Rating and
  Early Season are grey (avalanche.ca colours Early Season blue); extreme uses avalanche.ca's colour because no US zone was extreme;
  the credit says "Kananaskis" because the API's owner field does (avalanche.ca writes "Kananaskis Mountain Rescue Program"); times are
  in the forecast's own time zone; the label no longer names NWAC in pnw.
- Files: `avcan.py`, `avalanche.py`, `region.py`, `build_web.py`, `.github/workflows/hourly.yml`, `map.html`, `terms.html`,
  `tests/test_avcan.py`, `tests/test_map_avcan.py`, `tests/fixtures/avcan_2026-12-24.json`, `CLAUDE.md`, `HISTORY.md`.

## 2026-12-24: radar covers the whole West from every western region (built, not released)
- What: a shared radar picture of the West (`west.py`, first step of `capture.yml`, R2 prefix `west/`), zoom-7 tiles
  x 17-27, y 40-52 (132.19-101.25 W, 29.54-55.78 N), 256 px per tile, drawn by the page around each western region's
  own window (pnw, sierra, utco, imw; their own 512 px frames unchanged; `ne` unchanged). Covers the radar loop and the
  12/24 h radar sums. Totals, click values and every other layer stay on the region window; a click outside it with
  radar on says so and links the region that covers the spot.
- Why: Chris, 09:51 and 10:00: "weather doesn't follow my prescribed boundaries ... i want every zone to have full
  radar coverage of the entire western US and Canada" (extent from his screenshot).
- Limits: MRMS ends at 130 W and 55 N, and has no radar coverage far offshore (blank there looks like no rain).
  About +670 R2 Class A operations a day (calculated), about +1 min per capture run (estimated).
- Who decided: Chris asked; the design and the choices below are an Opus agent's, not yet approved by Chris: 256 px
  per tile outside the window; shared sum used only at >= 90 % of the region's scan count and <= 1 h behind; no
  RainViewer fallback outside the windows; regions skip a scan newer than the shared picture (newest frame up to
  15 min later); zoomed out, the whole loop preloads (up to ~70 MB at 24 h); refill 24 scans a run, 30 h kept, WebP 80.
- Checked: 17 new tests pass; agent reports 579 pass and the 3 known local-only failures; 19 live scans built locally,
  shared grid equal to all four regions' 256 px crops on one scan; pnw zoomed out in the browser. Not checked: a real
  Actions/R2 run, a phone, sierra and utco in the browser, loop smoothness zoomed out.
- Files: `west.py`, `region.py`, `cref.py`, `build_web.py`, `map.html`, `.github/workflows/capture.yml`, `CLAUDE.md`,
  `tests/test_west.py`, `tests/test_map_radar_wide.py`. Branch `worktree-agent-a6fe040c1e16f0f63`, commit `c7320e4`.

## 2026-12-24: hover card change live
- What: the hover card change (`4f06c7a`) went live at 13:02 in deploy fcda9639-bcd0-40f3-a9c4-e428002c0277, made by the
  western-radar session from main `38ba626` together with the Avalanche Canada page; it reached GitHub at 10:11 inside the
  Avalanche Canada session's push. Chris said "Push and deploy" at 13:01; this session held its own deploy so only one ran.
- Checked: live page equals `web/index.html`; on radar.blackwaterlabs.org a weather station's card shows on rest, closes on
  an 8 px move, and stays after a click when the mouse moves away; no console errors.
- Files: `HANDOFF.md`, `HISTORY.md`.

## 2026-12-24: Avalanche Canada layer live; SNOTEL mini plot checked on real data
- Avalanche Canada: Chris pasted the API guidelines and terms of use (version 1, in effect 17 Dec 2026) at 09:44; they allow
  redisplay on a public map with the credit, times and colours the layer keeps (summary in `CLAUDE.md`). Chris made a fresh key
  (file `avcan.env` and the Actions secret, 09:49) and revoked the two earlier ones. At 10:02 he chose to show Special Public
  Avalanche Warnings before release (`c19d697`). Reviewed by the Fable session: code read against the terms, 590 tests pass (the 3
  known local-only `test_snow_terrain.py` failures), the page in the browser at desktop and phone width on live API data, the
  Bonnington-Kootenay Pass region compared with its avalanche.ca page (ratings, times, warning, issuer). Pushed about 13:00
  (`e696c3d`), page live 13:02 with deploy fcda9639 (made by the western-radar session), first Actions data 13:19: pnw 16 regions
  (11 with the warning), imw 6, utco no Canadian block; Glacier's card on the live site shows Parks Canada's ratings as published.
- User-Agent: the API guidelines suggest a contact address; the job sends the site name and URL only (Chris's no-email rule; the
  guidelines say they add nothing to the terms; his contact email is on the key account). Decided by Claude, told to Chris.
- SNOTEL mini plot (`4f46f82`): first files on R2 from the 10:04 run. Checked in the browser 13:01 (Stevens Pass 12.2 in against
  a 12.8 in median on 24 Dec, a station without statistics, one without a SWE sensor, a gap, missing files, phone width). Found, not
  fixed: tall cards slide under the Layers button and zoom controls on a phone.
- Files: `HANDOFF.md`, `HISTORY.md` (this entry); code as listed in the two entries above.

## 2026-12-24: wide western radar released
- What: the branch above merged into main (`38ba626`, after merging main with the Avalanche Canada and hover-card work
  into it), pushed 13:02 PST, page built and deployed (version `fcda9639-bcd0-40f3-a9c4-e428002c0277`).
- Who decided: Chris, 13:00 ("Merge and deploy"). The agent's design choices listed in the entry above went live as
  built; Chris was shown the two visible ones (half resolution outside the region window, newest frame up to 15 min
  later) and has not commented on the rest.
- Checked: full suite before the merge, 607 pass and the 3 known local-only failures; live page equal to
  `web/index.html`; first run with the `west` step (51668326873, 13:15 PST) took 64 s for 24 scans and the whole run
  8 min 12 s (the two runs before: 6 min 47 s and 5 min 56 s); `west/frames.js` held 48 scans after two runs; live
  site from Utah & Colorado zoomed out shows radar over Washington, Oregon, Idaho and Montana, no console errors;
  Sierra shows echoes outside its window.
- Not checked: a phone; loop playback zoomed out; the wide 12/24 h sums on the live site (they need the shared
  archive to reach 90 % of the region's scan count, about 2 h after release); the measured R2 operation count.
- Files: `HISTORY.md`, `HANDOFF.md`.

## 2026-12-25: phone cards clear the top buttons
- What: at phone width (<= 720 px) every popup card now stops just below the Layers button (`autoPanPaddingTopLeft` set on
  Leaflet's popup defaults, measured from the button), and the zoom and locate buttons are hidden while a card is open
  (`body.popopen`); computers are unchanged. Before, a tall card (worst: SNOTEL with the mini plot) slid under those
  buttons and hid its title and close button.
- Why / who: found in the 2026-12-24 SNOTEL plot check; Chris, 24 Dec 15:03: "Fix it now".
- Checked: preview and live site at 375x812, Stevens Pass card top at 57 px (button ends at 53), close button visible,
  zoom buttons hidden then back on close; desktop pad null and buttons shown; 600 tests pass (snow-terrain tests left out).
  Live page equals `web/index.html`. Commit `e0086ff`, deploy 88dc5fd2 (approved 25 Dec ~16:25 PST).
- Not seen: an expired Avalanche Canada forecast on the live page; at 16:29 PST all 16 pnw regions carried the new issue.
- Files: `map.html`, `HANDOFF.md`, `HISTORY.md`.

## 2026-12-26: AgriMet rain gauges in the weather-stations layer
- What: `stations.agrimet` pulls the precipitation accumulator of every Reclamation AgriMet station in the region window
  from Reclamation's Hydromet service (`instant.pl`, 3 requests a run for pnw) and `merge_agrimet` puts it on the NWS
  record of the same station where there is one; the others become their own dots. Station card credits "Reclamation
  AgriMet" and says the totals run to the gauge's newest reading.
- Why / who: Chris, 26 Dec 15:35: Entiat Fish Hatchery (EFHW) shows precipitation on weather.gov's station page but only
  temperature on the map. Cause: `api.weather.gov` carries no precipitation field for AgriMet stations (EFHW's
  observations have temperature, wind, humidity, `precipitationLast3Hours` null); weather.gov's page reads Synoptic.
- Checked: EFHW from the new code at 15:40 PST: 1 h 0.01, 3 h 0.02, 6 h 0.11, 24 h 0.39 in, the same as weather.gov's
  3:00 pm row (0.01 / 0.02 / 0.11 / 0.39). Live pull for pnw: 99 of 118 stations reporting, 95 with totals; merged
  with the live `stations.js`: 5 join an NWS record (all 5 had no precipitation), 94 new dots. Card seen in a local
  build with the values injected into the page (EFHW and a stand-alone dot; station-page link answers 200). 608 tests
  pass; the 3 `test_snow_terrain.py` failures are the known local-only ones.
- Judgment calls by the agent, not yet approved by Chris: (1) all AgriMet stations in the window, not only EFHW, so
  about 94 new precipitation-only dots in pnw, mostly Oregon and Idaho; (2) the window ends at the gauge's newest
  reading (15 to 60 min old), because the service's stamps are in each station's own clock and are never converted;
  (3) a window's first reading may be up to 60 min older than the window's start, else no total; (4) no total for a
  window holding a rise over 1.0 in between consecutive readings (ABPO, Awbrey Park all-in-one sensor: +3.59 in in two
  hours beside ABRO's +0.04); (5) no totals for a gauge that fell more than 0.05 in in a step in the last 24 h (EORO,
  CHVO, MRSO that day); (6) stand-alone dots show no report time. Gauge jitter of 0.01 to 0.06 in remains: 16 of 95
  stations had a shorter window a few hundredths above a longer one (largest DTRO, 12 h 0.83 vs 24 h 0.77).
- Not checked: a run on GitHub Actions (whether usbr.gov answers its runners); regions other than pnw; summer, when
  the stations' clocks may or may not move to daylight time (the totals do not depend on it, the freshness test has
  2 h of room).
- Files: `stations.py`, `map.html`, `tests/test_stations.py`, `CLAUDE.md`, `HANDOFF.md`, `HISTORY.md`.

## 2026-12-26: HADS gauges join the NWS dot of the same station
- What: `merge_agrimet` became `merge_into_nws`: a HADS record whose id the NWS feed also carries is folded into the
  NWS record (precipitation, snow, swe, depth; `psrc: "HADS"`), so the station is one dot. The card says "precipitation
  from NOAA HADS". A HADS gauge stays its own dot where the NWS record already has precipitation (none today).
- Why / who: the live pnw file held 54 ids twice, an NWS dot with temperature (hollow under Precipitation) on top of a
  HADS dot with the gauge. Outside airports the NWS feed has no precipitation: 0 of 322 stations, none in a sample of 24.
  Chris, 26 Dec 15:51: "Merge them ... push and deploy"; written by a Sonnet agent at his request, reviewed here.
- Checked: on the live `stations.js` of 15:11 PST plus the AgriMet pull: 1370 + 99 records -> 1410, no id twice, 54 NWS
  records marked HADS with precipitation identical to their HADS record, 3 of them carrying depth or snow, no HADS id
  lost. 610 tests pass (3 known local-only failures).
- Judgment calls not yet approved: the merged dot keeps the NWS report time and the weather.gov link, so the HADS
  report time and the water.noaa.gov gauge link are gone for those 54.
- Not checked: the HADS card line in a browser (one branch added to the AgriMet line that was seen); other regions.
- Files: `stations.py`, `map.html`, `tests/test_stations.py`, `CLAUDE.md`, `HANDOFF.md`, `HISTORY.md`.

## 2026-12-26: AgriMet requests get a retry and a time budget
- What: `stations.agrimet` asks nothing in a region with no AgriMet state (`AGRIMET_STATES`), gives each request one
  45 s try, retries a failed request once after the others, and starts no request after 150 s (`AGRIMET_BUDGET_S`).
  A failed station-list fetch logs and returns nothing instead of raising. Written by a Sonnet agent, reviewed here.
- Why: the first live run (hourly 52028947187, 16:04 PST, commit `4c56e8c`): pnw's AgriMet step took 6 min and one of
  three requests timed out, 69 of 118 stations reporting instead of about 99; ne, which has no AgriMet stations, spent
  2 min failing on the station list; sierra, utco, imw took 6 to 10 s (41/60, 50/82, 72/117 reporting).
- Checked: EFHW on the live 16:13 file: `psrc` AgriMet, 24 h 0.39 in. 615 tests pass (3 known local-only failures). One
  pull from the PC at 16:45: request 0 timed out, recovered on the retry, 99 of 118 reporting.
- Not checked: a GitHub run on this commit.
- Files: `stations.py`, `tests/test_stations.py`, `CLAUDE.md`, `HISTORY.md`.

## 2026-12-26: AgriMet and the HADS merge checked on live data
- Checked: hourly run 52035526193 (17:04 PST, `c8af59e`). pnw file of 17:16: 1431 stations, no id twice (54 at 16:13),
  67 NWS records carrying HADS precipitation, 5 carrying AgriMet, 91 stand-alone AgriMet dots; EFHW 24 h 0.38 in;
  GRWW1 one NWS record with HADS totals. Log: pnw 99 of 118 AgriMet stations, imw 72 of 117, sierra 41 of 60, ne asked
  nothing, utco 50 of 82 with request 2 timing out on both tries (the retry did not save it).
- Files: `HANDOFF.md`, `HISTORY.md`.

## 2026-12-26: AgriMet keeps the last good totals when Reclamation's server does not answer
- What: a station whose request got no answer (both tries failed, the time budget ran out, or the station list failed)
  is filled from its last good record in `data/agrimet_cache.json` (new, in `cloud.py STATE_FILES`) for up to 3 h,
  marked `pstale` with the time it was fetched; `merge_into_nws` passes the mark on. The map label reads `.38¡`, the
  card puts `¡` after each precipitation value and says "not current: Reclamation's server did not answer; totals as
  received 4:40 PM".
- Why / who: Chris, 26 Dec 17:35: "keep the last good AgriMet values when a request times out but as an upside down !
  next to it, indicating its not current". Written by a Sonnet agent to a design from this session, reviewed here.
- Checked: on a real pnw pull with request 0 made to fail: 63 fresh + 36 carried, carried totals equal to the earlier
  run's, EFHW's mark passed to its NWS record; with the clock moved 4 h on, nothing carried. Label and card seen in a
  local build with the mark injected on EFHW. 621 tests pass (3 known local-only failures).
- Judgment calls not yet approved: the 3 h limit (the age at which a silent NWS station is dropped); a gauge that
  answered with nothing is not carried; carried totals also feed the station interpolation, unmarked there; the totals
  still end at the gauge's reading of the earlier run, they are not recomputed.
- Not checked: a real carried record on the live site; the state file's round trip through R2.
- Files: `stations.py`, `cloud.py`, `map.html`, `tests/test_stations.py`, `CLAUDE.md`, `HANDOFF.md`, `HISTORY.md`.
