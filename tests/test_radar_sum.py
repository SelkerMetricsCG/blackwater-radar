"""Aggregated radar: per-pixel sum of dBZ over the scans in the window (accumulate.radar_sum)."""
import datetime as dt

import numpy as np
from PIL import Image

import accumulate


def _scan(tmp_path, t, arr):
    p = tmp_path / ("r%s.png" % t.strftime("%Y%m%d_%H%M"))
    Image.fromarray(np.array(arr, np.uint8), "L").save(p)
    return (t, str(p))


def test_sum_adds_dbz_per_pixel_inside_the_window(tmp_path):
    end = dt.datetime(2026, 12, 24, 8, 40)
    # stored value = dBZ + 32, 0 = no echo. Pixels: [steady 30 dBZ, one 40 dBZ echo, never an echo, -5 dBZ echo]
    scans = [
        _scan(tmp_path, end - dt.timedelta(hours=13), [[62, 72, 0, 27]]),       # outside 12 h, inside 24 h
        _scan(tmp_path, end - dt.timedelta(hours=12), [[62, 72, 0, 27]]),       # exactly 12 h old: outside 12 h
        _scan(tmp_path, end - dt.timedelta(minutes=10), [[62, 72, 0, 27]]),
        _scan(tmp_path, end, [[62, 0, 0, 27]]),
    ]
    s12, used12 = accumulate.radar_sum(scans, 12)
    s24, used24 = accumulate.radar_sum(scans, 24)
    assert len(used12) == 2 and len(used24) == 4
    assert s12.tolist() == [[60.0, 40.0, 0.0, 0.0]]
    assert s24.tolist() == [[120.0, 120.0, 0.0, 0.0]]


def test_no_scans():
    assert accumulate.radar_sum([], 24) == (None, [])


def test_sum_colours_follow_the_bins():
    img = accumulate.colorize(np.array([[0.0, 19.0, 20.0, 5000.0]], np.float32), accumulate.SUM_BINS)
    px = [img.getpixel((x, 0)) for x in range(4)]
    assert px[0][3] == 0 and px[1][3] == 0
    assert px[2][:3] == accumulate.SUM_BINS[0][1] and px[3][:3] == accumulate.SUM_BINS[-1][1]
