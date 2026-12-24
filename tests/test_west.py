"""Radar of the whole West (west.py): window geometry, archive upkeep in R2, the 12/24 h sums, and the scan cap for the regions."""
import datetime as dt
import os
import re

import numpy as np
import pytest
from PIL import Image

import accumulate
import cref
import r2sync
import region
import west
from test_r2_uploads import FakeS3

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 24, 18, 5, tzinfo=UTC)
GEO = np.array([54.995, -129.995, 0.01, 0.01])            # the MRMS CONUS grid


def test_window_covers_the_requested_area_and_every_western_region():
    (s, w), (n, e) = region.tiles_bounds(west.TILES)
    assert s < 31 and n > 55.5 and w < -132 and e > -102
    x0, x1, y0, y1 = west.TILES
    for k in region.WEST["regions"]:
        a, b, c, d = region.REGIONS[k]["tiles"]
        assert x0 <= a and b <= x1 and y0 <= c and d <= y1, k
    assert "ne" not in region.WEST["regions"]


def test_tiles_bounds_agrees_with_the_region_bounds():
    assert region.tiles_bounds(region.cfg()["tiles"]) == region.bounds()


def test_region_time_zones_match_the_workflow():
    with open(os.path.join(region.ROOT, ".github", "workflows", "capture.yml"), encoding="utf-8") as f:
        yml = f.read()
    default = re.search(r"^      TZ: (\S+)", yml, re.M).group(1)
    for k in region.REGIONS:
        step = re.search(r"- name: %s\n(.*?)REGION=%s " % (k, k), yml, re.S).group(1)
        own = re.search(r"TZ: (\S+)", step)
        assert region.TZ[k] == (own.group(1) if own else default), k
    assert yml.index("python west.py") < yml.index("REGION=pnw")


def test_shared_crop_equals_the_region_crop_inside_each_region_and_is_empty_past_the_source():
    grid = np.random.default_rng(1).integers(1, 120, (3500, 7000), dtype=np.uint8)       # an echo in every cell
    big = cref.crop(grid, GEO, 64, west.TILES)
    X, _, Y, _ = west.TILES
    assert big.shape == (13 * 64, 11 * 64)
    for k in region.WEST["regions"]:
        x0, x1, y0, y1 = t = region.REGIONS[k]["tiles"]
        assert np.array_equal(cref.crop(grid, GEO, 64, t), big[(y0 - Y) * 64:(y1 - Y + 1) * 64, (x0 - X) * 64:(x1 - X + 1) * 64])
    (_, w), (n, _) = region.tiles_bounds(west.TILES)
    lon = w + (np.arange(big.shape[1]) + 0.5) * 2.8125 / 64
    assert not big[:, lon < -130.01].any() and big[-1, lon > -129.99].all()
    assert not big[0].any()                                # 55.8 N, north of the source


def _scan_files(out, t, value=62):
    for kind in ("dbz", "radar"):
        p = os.path.join(out, west.rel(kind, t))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        Image.fromarray(np.full((4, 4), value, np.uint8), "L").save(p)


@pytest.fixture
def bucket(tmp_path, monkeypatch):
    """The bucket with one good scan, one scan missing its dbz file and one expired; NOAA lists four scans."""
    seed = str(tmp_path / "seed")
    good, half, old = NOW.replace(minute=0), NOW.replace(hour=17, minute=50), NOW - dt.timedelta(hours=31)
    objs = {}
    for t in (good, half, old):
        _scan_files(seed, t)
        for kind in ("dbz", "radar"):
            if not (t == half and kind == "dbz"):
                with open(os.path.join(seed, west.rel(kind, t)), "rb") as f:
                    objs[west.PREFIX + west.rel(kind, t)] = f.read()
    objs["pnw/frames.js"] = b"x"
    s3 = FakeS3(objs, page=1000)
    listed = [(half - dt.timedelta(minutes=10), "k0"), (half, "k1"), (good, "k2")]
    monkeypatch.setattr(cref, "list_scans", lambda hours: listed)
    monkeypatch.setattr(west, "write_scan", lambda t, key, out: _scan_files(out, t))
    monkeypatch.setattr(cref, "CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(cref, "NEWEST_FILE", str(tmp_path / "cache" / "west_newest.txt"))
    return s3, str(tmp_path / "out"), good, half, old


def test_cycle_fills_gaps_prunes_and_publishes_the_manifest_last(bucket):
    s3, out, good, half, old = bucket
    assert west.cycle(s3, "radar", out, NOW) == 2                      # the half-uploaded scan and the missing one
    assert not [k for k in s3.objects if west.tag_of(old) in k]
    assert "pnw/frames.js" in s3.objects
    assert s3.puts[-1] == "west/frames.js" and s3.lists == 1
    assert s3.downloads == ["west/" + west.rel("dbz", good)]           # only what this machine lacks
    js = s3.objects["west/frames.js"][0].decode()
    assert [int(x) for x in re.findall(r'webp","t":(\d+)', js)] == [int((good - dt.timedelta(minutes=m)).timestamp()) for m in (20, 10, 0)]
    # nothing new: no writes at all
    s3.puts.clear()
    assert west.cycle(s3, "radar", out, NOW) == 0 and s3.puts == []
    assert cref.west_newest() == int(good.timestamp())


def test_every_scan_failing_raises_and_leaves_the_regions_free_to_try(bucket, monkeypatch):
    s3, out, *_ = bucket
    monkeypatch.setattr(west, "write_scan", lambda *a: (_ for _ in ()).throw(RuntimeError("down")))
    with pytest.raises(RuntimeError):
        west.cycle(s3, "radar", out, NOW)
    assert cref.west_newest() is None


def test_sums_match_accumulate(tmp_path):
    out, rng = str(tmp_path), np.random.default_rng(2)
    end = dt.datetime(2026, 12, 24, 8, 40, tzinfo=UTC)
    times = [end - dt.timedelta(hours=h) for h in (25, 24, 13, 12, 1, 0)]
    scans = []
    for t in times:
        p = os.path.join(out, west.rel("dbz", t))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        Image.fromarray(rng.choice(np.array([0, 20, 62, 110], np.uint8), (32, 32)), "L").save(p)
        scans.append((t, p))
    metas = west.build_sums(times, out)
    assert [(m["key"], m["scans"]) for m in metas] == [("sum12h", 2), ("sum24h", 4)]
    for m in metas:
        total, used = accumulate.radar_sum(scans, m["hours"])
        want = np.asarray(accumulate.colorize(total, accumulate.SUM_BINS))
        got = np.asarray(Image.open(os.path.join(out, "frames", "accum", m["key"] + ".webp")).convert("RGBA"))
        assert np.array_equal(got[..., 3], want[..., 3]) and np.array_equal(got[want[..., 3] > 0], want[want[..., 3] > 0])
        assert m["start_t"] == int(used[0][0].timestamp()) and m["end_t"] == int(end.timestamp())


def test_scan_cap_expires(tmp_path, monkeypatch):
    p = tmp_path / "n.txt"
    monkeypatch.setattr(cref, "NEWEST_FILE", str(p))
    assert cref.west_newest() is None
    p.write_text("1000")
    now = os.path.getmtime(p)
    assert cref.west_newest(now + 60) == 1000
    assert cref.west_newest(now + cref.NEWEST_MAX_AGE_S + 60) is None


@pytest.mark.parametrize("key,expected", [("pnw", 1), ("ne", 2)])
def test_a_western_region_waits_for_the_shared_picture(tmp_path, monkeypatch, key, expected):
    t = [NOW.replace(minute=0), NOW.replace(minute=10)]
    monkeypatch.setattr(region, "KEY", key)
    monkeypatch.setattr(cref, "RADAR_DIR", str(tmp_path / "radar"))
    monkeypatch.setattr(cref, "DBZ_DIR", str(tmp_path / "dbz"))
    monkeypatch.setattr(cref, "CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(cref, "west_newest", lambda: int(t[0].timestamp()))
    monkeypatch.setattr(cref, "list_scans", lambda h: [(x, "k") for x in t])
    monkeypatch.setattr(cref, "conus", lambda *a: (np.zeros((3500, 7000), np.uint8), GEO))
    monkeypatch.setattr(cref, "crop", lambda g, geo, px: np.zeros((8, 8), np.uint8))
    assert len(cref.capture(lambda m: None)) == expected
