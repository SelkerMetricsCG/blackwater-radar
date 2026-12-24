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
