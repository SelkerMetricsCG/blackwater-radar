"""
Radar of the whole West, made once per 15-minute run and shared by the four western regions (region.WEST).

Each region keeps its own 5x5-tile radar frames (cref.py), at 512 px per tile. This adds one picture per scan of the
11x13-tile window around them, at 256 px per tile (0.011 degrees of longitude, about the source's own 0.01), which the
map draws outside the region's window. Same source and colours: NOAA MRMS composite reflectivity, which reaches
130 W and 55 N; there is no RainViewer fallback here, so in an MRMS outage only the region windows keep updating.

R2, under west/ (names are UTC; the page matches scans to a region's frames by epoch time, never by name):
  frames/radar/r<YYYYMMDD_HHMM>.webp   colour overlay
  frames/dbz/r<YYYYMMDD_HHMM>.png      8-bit, value = dBZ + 32, 0 = no echo / no coverage (kept for the sums)
  frames/accum/sum12h.webp, sum24h.webp  summed radar intensity (accumulate.py's bins)
  frames.js                            window.RADAR_WEST: bounds, scans, sums

A scan missing from the last BACKFILL_H hours is fetched again, MAX_NEW a run, newest first, so a new or interrupted
archive fills itself. Scans older than RETAIN_H are deleted.

Usage:  python west.py            one cycle against R2 (GitHub Actions; needs the R2 credentials, UPLOADS)
        python west.py <folder>   the newest scan, its sums and frames.js into <folder>, nothing uploaded
"""
import datetime as dt
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

import accumulate
import cref
import r2sync
import region

TILES = region.WEST["tiles"]
PREFIX = region.WEST["prefix"]
OUT = os.path.join(region.ROOT, "regions", "west")
PX = 256               # per zoom-7 tile
BACKFILL_H = 24        # the 24 h sum needs a full day
MAX_NEW = 24           # scans per run
RETAIN_H = 30          # as cloud.py
UTC = dt.timezone.utc


def log(msg):
    print("%s  west: %s" % (dt.datetime.now(UTC).strftime("%H:%M:%S"), msg), flush=True)


def tag_of(t):
    return t.strftime("r%Y%m%d_%H%M")


def time_of(name):
    """aware UTC time in a frame's file name or key, or None"""
    try:
        return dt.datetime.strptime(name.rsplit("/", 1)[-1][:14], "r%Y%m%d_%H%M").replace(tzinfo=UTC)
    except ValueError:
        return None


def rel(kind, t):
    return "frames/%s/%s.%s" % (kind, tag_of(t), "webp" if kind == "radar" else "png")


def complete(keys):
    """times of the scans that have both files among the R2 keys, oldest first"""
    have = {k: {time_of(x) for x in keys if x.startswith(PREFIX + "frames/%s/" % k)} - {None} for k in ("radar", "dbz")}
    return sorted(have["radar"] & have["dbz"])


def expired(keys, now):
    cut = now - dt.timedelta(hours=RETAIN_H)
    return [k for k in keys if k.startswith((PREFIX + "frames/radar/", PREFIX + "frames/dbz/")) and (time_of(k) or now) < cut]


def write_scan(t, key, out):
    """decode one MRMS scan and write its two files under out"""
    grid, geo = cref.conus(t, key, log)
    enc = cref.crop(grid, geo, PX, TILES)
    for kind, img, kw in (("dbz", Image.fromarray(enc, "L"), {"format": "PNG"}),
                          ("radar", cref.colorize(enc), {"format": "WEBP", "quality": 80, "method": 4})):
        dest = os.path.join(out, rel(kind, t))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        cref.save_atomic(img, dest, **kw)


def build_sums(times, out):
    """The 12 and 24 h dBZ sums over the scans on disk, in one pass; per-pixel rule as accumulate.radar_sum."""
    if not times:
        return []
    end, metas = times[-1], []
    windows = [(k, h, title, [t for t in times if t > end - dt.timedelta(hours=h)]) for k, h, title in accumulate.SUM_WINDOWS]
    lut = np.clip(np.arange(256) - 32, 0, None).astype(np.uint16)      # stored value -> dBZ added; 180 scans * 223 < 65536
    totals = {k: 0 for k, _, _, _ in windows}
    for t in times:
        inside = [k for k, _, _, used in windows if used and t >= used[0]]
        if inside:
            add = lut[np.asarray(Image.open(os.path.join(out, rel("dbz", t))))]
            for k in inside:
                totals[k] = totals[k] + add
    os.makedirs(os.path.join(out, "frames", "accum"), exist_ok=True)
    for k, h, title, used in windows:
        dest = os.path.join(out, "frames", "accum", k + ".webp")
        cref.save_atomic(accumulate.colorize(totals[k], accumulate.SUM_BINS), dest, format="WEBP", lossless=True, method=4)
        metas.append({"key": k, "hours": h, "title": title, "file": "frames/accum/%s.webp?v=%d" % (k, int(end.timestamp())),
                      "start_t": int(used[0].timestamp()), "end_t": int(end.timestamp()), "scans": len(used)})
    return metas


def write_manifest(times, sums, out):
    data = {"bounds": region.tiles_bounds(TILES), "radar": [{"file": rel("radar", t), "t": int(t.timestamp())} for t in times],
            "radar_sum": sums, "updated_t": int(time.time())}
    path = os.path.join(out, "frames.js")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write("window.RADAR_WEST = %s;\n" % json.dumps(data, separators=(",", ":")))
    os.replace(path + ".tmp", path)
    return path


def set_newest(times):
    """tell the region steps of this job which scan is the newest one here (cref.west_newest)"""
    if times:
        os.makedirs(cref.CACHE, exist_ok=True)
        with open(cref.NEWEST_FILE, "w", encoding="utf-8") as f:
            f.write(str(int(times[-1].timestamp())))


def cycle(s3, bucket, out=OUT, now=None):
    """One run against the bucket. Returns the number of new scans."""
    now = now or dt.datetime.now(UTC)
    keys = list(r2sync.list_objects(s3, bucket, PREFIX))
    old = expired(keys, now)
    if old:
        r2sync.delete_keys(s3, bucket, old)
        keys = [k for k in keys if k not in set(old)]
    have = set(complete(keys))
    scans = [(t, k) for t, k in cref.list_scans(BACKFILL_H) if t not in have]
    new = []
    for t, key in scans[-MAX_NEW:]:
        try:
            write_scan(t, key, out)
            for kind in ("radar", "dbz"):
                r2sync.put(s3, bucket, PREFIX + rel(kind, t), os.path.join(out, rel(kind, t)), "public, max-age=31536000, immutable")
            new.append(t)
        except Exception as e:  # noqa: BLE001
            log("%s failed: %r" % (tag_of(t), e))
    cref.prune_cache()
    times = sorted(have | set(new))
    if new or old:
        fetch = [t for t in times if not os.path.exists(os.path.join(out, rel("dbz", t)))]
        with ThreadPoolExecutor(8) as ex:
            list(ex.map(lambda t: r2sync.download(s3, bucket, PREFIX + rel("dbz", t), os.path.join(out, rel("dbz", t))), fetch))
        sums = build_sums(times, out)
        for m in sums:
            f = m["file"].split("?")[0]
            r2sync.put(s3, bucket, PREFIX + f, os.path.join(out, f), "public, max-age=60")
        # last, so the site never lists a frame that is not there yet
        r2sync.put(s3, bucket, PREFIX + "frames.js", write_manifest(times, sums, out), "no-cache")
    if scans and not new:       # before set_newest: the regions then try the source themselves, with their own fallback
        raise RuntimeError("all %d MRMS scans failed" % len(scans[-MAX_NEW:]))
    set_newest(times)
    log("+%d scans (%d still missing), %d in the archive, %d files pruned" % (len(new), len(scans) - len(new), len(times), len(old)))
    return len(new)


def main():
    if len(sys.argv) > 1:
        t, key = cref.list_scans(1)[-1]
        write_scan(t, key, sys.argv[1])
        print(write_manifest([t], build_sums([t], sys.argv[1]), sys.argv[1]))
        return
    env = r2sync.load_env()
    if not env:
        raise SystemExit("no R2 credentials")
    t0 = time.time()
    cycle(r2sync.client(env), env["R2_BUCKET"])
    log("done in %.0fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
