#!/usr/bin/env python3
"""Is this MarineGram's weather file, whole and undamaged? The exit code is 0
if so. Used by .github/workflows/pages.yml before a file goes online; needs
nothing but Python. The format is at the top of make_weather.py.

    python3 -I _tools/weather/check_weather.py weather.bin
"""
import datetime as dt
import struct
import sys
import zlib

MAX_BYTES = 3 * 1024 * 1024     # the app refuses a bigger one
FIELDS = 6


def check(data):
    """The forecast's start; a ValueError says what is wrong."""
    if len(data) > MAX_BYTES:
        raise ValueError(f'{len(data)} bytes is too big for the app')
    try:
        if data[:5] != b'MGWX\x01':
            raise ValueError('not a weather file of version 1')
        start, times = struct.unpack_from('<IB', data, 5)
        at = 10 + 2 * times
        rows, cols, _, _, length = struct.unpack_from('<HHhHI', data, at)
    except struct.error:
        raise ValueError('cut off in its first lines') from None
    body = data[at + 12:]
    if not times or len(body) != length:
        raise ValueError('cut off, or something is added to it')
    size = (FIELDS * times + 1) * rows * cols
    unpack = zlib.decompressobj(31)
    try:
        cells = unpack.decompress(body, size + 1)
    except zlib.error as e:
        raise ValueError(f'damaged: {e}') from None
    if len(cells) != size or not unpack.eof:
        raise ValueError('not as many values as it says')
    return dt.datetime.fromtimestamp(start * 3600, dt.timezone.utc)


if __name__ == '__main__':
    try:
        with open(sys.argv[1], 'rb') as f:
            begins = check(f.read())
    except (OSError, ValueError) as e:
        sys.exit(f'{sys.argv[1]}: {e}')
    print(f'{sys.argv[1]}: forecast of {begins:%Y-%m-%d %H} UTC, good')
