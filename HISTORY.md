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
