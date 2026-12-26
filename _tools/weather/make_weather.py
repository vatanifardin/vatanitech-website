#!/usr/bin/env python3
"""Makes the one weather file of the app, for the whole world, from the free
forecasts of the US weather service (NOAA GFS and GFS-Wave). See
docs/WEATHER.md. Needs numpy and eccodes (pip install numpy eccodes).

    python3 tool/make_weather.py OUT.bin [--steps 0,6,12] [--truth points.json]

Takes the newest run that is complete, checks the finished file, and only
then writes OUT.bin (first beside it, then renamed), so a failed run leaves
the last good file alone. The exit code is 1 if nothing was written.

Format, little endian: 'MGWX', u8 version 1, u32 hours since 1970 of the
forecast's start (UTC), u8 n, n x u16 hours ahead, u16 rows, u16 columns, i16
top latitude x 100, u16 step in degrees x 1000, u32 length, gzip. Unpacked,
one byte a cell from the north-west corner (180 W) row by row, each byte the
difference (mod 256) to the one before it in its row, the first to 0:
  6 fields, each for all n times: wind to the east and to the north (m/s =
  v / 2 - 60), air pressure (hPa = v + 850), wave height (m = v / 10), wave
  period (s = v), where the waves come from (degrees = v x 22.5);
  then the water temperature once (Celsius = v / 5 - 5).
255 = no value: land for the waves and the water.
"""
import argparse
import datetime as dt
import gzip
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.request
import warnings

import eccodes
import numpy as np

HOURS = list(range(0, 73, 6)) + [84, 96, 108, 120]
TOP, ROWS, COLS = 84, 142, 360
NOMADS = "https://nomads.ncep.noaa.gov/cgi-bin/"
MAX_BYTES = 3 * 1024 * 1024


def addresses(run, hour):
    day, h = run.strftime("%Y%m%d"), run.strftime("%H")
    air = (f"{NOMADS}filter_gfs_0p25.pl?file=gfs.t{h}z.pgrb2.0p25.f{hour:03d}&var_UGRD=on&var_VGRD=on"
           f"&lev_10_m_above_ground=on&var_PRMSL=on&lev_mean_sea_level=on"
           + ("&var_TMP=on&var_LAND=on&lev_surface=on" if hour == 0 else "")
           + f"&dir=%2Fgfs.{day}%2F{h}%2Fatmos")
    sea = (f"{NOMADS}filter_gfswave.pl?file=gfswave.t{h}z.global.0p25.f{hour:03d}.grib2"
           f"&var_HTSGW=on&var_DIRPW=on&var_PERPW=on&dir=%2Fgfs.{day}%2F{h}%2Fwave%2Fgridded")
    return air, sea


def download(url, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "MarineGram-weather"}),
                                        timeout=60) as r:
                data = r.read()
            if data[:4] != b"GRIB" or data[-4:] != b"7777":
                raise ValueError("not a whole GRIB file")
            return data
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            error = e
        except (OSError, ValueError) as e:
            error = e
        time.sleep(3 * (i + 1))
    raise error


def fields(data):
    """The fields of a GRIB file, 720 x 1440: row 0 is 90 N to 89.75 N, column
    0 begins at 180 W."""
    out, at = {}, 0
    while at < len(data):
        size = int.from_bytes(data[at + 8:at + 16], "big")
        g = eccodes.codes_new_from_message(data[at:at + size])
        at += size
        v = eccodes.codes_get_values(g)
        if eccodes.codes_get(g, "bitmapPresent"):
            v = np.where(v == eccodes.codes_get(g, "missingValue"), np.nan, v)
        assert (eccodes.codes_get(g, "Nj"), eccodes.codes_get(g, "Ni")) == (721, 1440)
        out[eccodes.codes_get(g, "shortName")] = np.roll(v.reshape(721, 1440), 720, 1)[:720]
        eccodes.codes_release(g)
    return out


def degree(a):
    """Means over whole degrees, only of the cells that have a value."""
    b = a.reshape(180, 4, 360, 4)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.nanmean(b, (1, 3))[90 - TOP:90 - TOP + ROWS]


def coded(a, scale, zero):
    v = np.clip(np.round(np.nan_to_num(a) * scale + zero), 0, 254)
    return np.where(np.isfinite(a), v, 255).astype(np.uint8)


def one_time(run, hour):
    air, sea = (fields(download(u)) for u in addresses(run, hour))
    d = np.radians(sea["dirpw"])
    came = np.degrees(np.arctan2(degree(np.sin(d)), degree(np.cos(d)))) % 360
    out = [coded(degree(air["10u"]), 2, 120), coded(degree(air["10v"]), 2, 120),
           coded(degree(air["prmsl"]) / 100, 1, -850), coded(degree(sea["swh"]), 10, 0),
           coded(degree(sea["perpw"]), 1, 0)]
    way = coded(came, 1 / 22.5, 0)
    out.append(np.where(way == 16, 0, way).astype(np.uint8))
    warm = None
    if hour == 0:
        water = np.where(air["lsm"] < 0.5, np.maximum(air["t"] - 273.15, -1.9), np.nan)
        warm = coded(degree(water), 5, 25)
    return out, warm


def newest_run(last_hour):
    now = dt.datetime.now(dt.timezone.utc)
    run = now.replace(hour=now.hour // 6 * 6, minute=0, second=0, microsecond=0)
    for _ in range(6):
        try:
            for url in addresses(run, last_hour):
                download(url, tries=2)
            return run
        except (OSError, ValueError):
            run -= dt.timedelta(hours=6)
    raise SystemExit("no complete run found")


def pack(run, hours, planes, warm):
    a = np.concatenate([np.stack([p[f] for p in planes]) for f in range(6)] + [warm[None]])
    body = gzip.compress(np.diff(a, axis=2, prepend=np.uint8(0)).astype(np.uint8).tobytes(), 9, mtime=0)
    return (b"MGWX\x01" + struct.pack("<IB", int(run.timestamp()) // 3600, len(hours))
            + struct.pack(f"<{len(hours)}H", *hours)
            + struct.pack("<HHhHI", ROWS, COLS, TOP * 100, 1000, len(body)) + body)


def check(planes, warm):
    """Stops a file with nonsense in it from going out."""
    for u, v, p, h, t, _ in planes:
        assert (u != 255).all() and (v != 255).all() and (p != 255).all(), "hole in the air"
        sea = np.mean(h != 255)
        assert 0.55 < sea < 0.8, f"waves on {sea:.0%} of the map"
        assert 970 < np.mean(p) + 850 < 1040 and 0.8 < np.mean(h[h != 255]) / 10 < 6
    assert 5 < np.mean(warm[warm != 255]) / 5 - 5 < 25, "strange water temperature"


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("out")
    ask.add_argument("--steps", default=",".join(map(str, HOURS)))
    ask.add_argument("--truth", help="also write source values at a few spots, for the app's test")
    a = ask.parse_args()
    hours = [int(s) for s in a.steps.split(",")]
    run = newest_run(hours[-1])
    planes, warm = [], None
    for hour in hours:
        p, w = one_time(run, hour)
        planes.append(p)
        warm = w if w is not None else warm
    check(planes, warm)
    data = pack(run, hours, planes, warm)
    assert len(data) < MAX_BYTES, f"{len(data)} bytes is too big"
    with open(a.out + ".new", "wb") as f:
        f.write(data)
    os.replace(a.out + ".new", a.out)
    print(f"{run:%Y-%m-%d %H} UTC, {len(hours)} times, {len(data)} bytes")
    if a.truth:
        air, sea = (fields(download(u)) for u in addresses(run, hours[-1]))
        spots = []
        for lon, lat in [(-40.5, 30.5), (2.5, 56.5), (65.5, 10.5), (179.5, 0.5), (-179.5, -40.5), (51.5, 39.5)]:
            r, c = int((90 - lat) * 4), int((lon + 180) * 4)
            cell = np.s_[r - 2:r + 2, c - 2:c + 2]
            spots.append({"lon": lon, "lat": lat, **{k: (None if np.isnan(x[cell]).all() else round(float(np.nanmean(x[cell])), 2))
                                                     for k, x in {**air, **sea}.items() if k in ("10u", "10v", "prmsl", "swh")}})
        json.dump({"run": f"{run:%Y-%m-%dT%HZ}", "hour": hours[-1], "spots": spots}, open(a.truth, "w"), indent=1)


if __name__ == "__main__":
    sys.exit(main())
