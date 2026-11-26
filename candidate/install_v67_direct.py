"""Experimental USB programming only; not a hardware-validated release.

Read-only unless --install and the exact typed confirmation are provided.
The pinned firmware can have mechanical and protocol failures. Do not mount
on a camera simply because the byte readback succeeds.
"""
import argparse
from pathlib import Path
import base64
import struct
import zlib
import precision_v5 as v5
import stock_restore_v2 as recovery

EXPECTED = 'c025cec2aee74bb6eb02923e9bff255058c7f8e138a45c44da7c8f028680cb54'
SIZE = 20500

# Delta extracted from the exact v6.7 offline-review build. No vendor firmware.
PATCH = 'eNpVU19MG3Uc//7uWlpasAeo644Yrz/YuJYKpKKBDbUc5FrbssTaJaPZQwt9mDqT27JYZkw4CjhaZsISHxZejOzF7WEZOHxrVjIfUDTetdEUDMlBYsS97JIlUtS1/m7MxD38vv/u+/18f9/P93dBlABptWXk/FxL6HMBKagXNGg/L9N67HHKxYm0/k81uwJupCLsudA5AZ3PKbYncZ3EEQY3pZrDrERrZpJjIpaU91qB+8kC8DHRl8m51DBDeoRH+MvAv64Ax19ojXyZfTCfY3Hmj+nEJPBuhdIjVeA7FO5qnG8qPn9q59xSLsrSvjpPcxlP0h5bidanKpYy8uF0naexhDhK/6Lq0JZnKWItVk1a0WF8o/QrVe4q6uFmkEbpSzVK/7YatADnrwcu02iDglgQG8OGjPcdB2s4g4vI7kLfo/uo/2/Ve3I0vZmWcZQqtP1qXkwyeaO2tz8OoOsHTRFuypXzs7DChK4Jpk3gLVuOkOw0aY2hBQFtN4QY1kYsUzmRlBltCnFM/pgrcRZ4ikwNeqACJAL3/ASz9jIA0wFQe+t6/1/AhJon0AnkOVpGAFt+YR1HYUGo35TZdZ4u+62+nhQ2aam+dYw02erDCwJsMiK4jVwpAJwUKIgpgnpNoEuAqSSzyu1Kgd1J8JhU4EFdnkV4N/3izqFu2ZFW60TQhYo9AhyXto/sJfjkXubcOOqyK+2uRIzqQgrdZVYRl0gTW6VJlpQviAYbl8iRQV6pD8cJPq0s5hYEm0JpgNkxNnU9g3A8Tex0uyseM+5l1JjCzgngacKCU3q8/0vFwOojG+mr10/cBX116o5J7BgBfYwwtJcB77ByO9ce/FTwF+XW7vdS3QNl6AY11XGFzG0RORFc4EVbScFgNXLwrH/m4OEjZubiNy8EByfB/ZKyRiSr/Hn0duZhpinYi4ddUzGz7zSRyBXE02ftQ9Mx5DvU9b5n/ZlHzBy6o5PbGlPPtQAY08AwDBZO9oEtaH8bJezBQ5z5p3XzT3H+70sBJ0AC6AYwaq0DTjAF13LgphXUv5YBtfS7wZTRwzdgAceI49TN7N03By6CN7M8+4DQ3Kx89eTh1fZvVG/mbmWzLCYLbKygVl709oD+SaVnvLY/WJPy/z32jSOj/u/YuL/IkiVtRyHLws/gMofeGco2nPEX2DlCpVU0LCnw4w8ARvMu8rOOvZGCmfd/A+GDd/2kAoeh6LwlwLZH/FAgessjCuN1baNDUSe00cnSEaND0bpE0LAoH/8IVgRLMXXs9JD82is2c9InggqYOeyT32C//myDRa9SnVLgX/xVdjg='

def build(stock):
    if len(stock) != SIZE or recovery.digest(stock) != recovery.SHA256:
        raise ValueError('not the pinned original stock image')
    data = zlib.decompress(base64.b64decode(PATCH, validate=True))
    out = bytearray(stock)
    pos = last = 0
    while pos < len(data):
        start, size = struct.unpack_from('<HH', data, pos)
        pos += 4
        if not (last <= start < start + size <= SIZE and pos + size <= len(data)):
            raise ValueError('invalid delta range')
        out[start:start+size] = data[pos:pos+size]
        pos += size
        last = start + size
    result = bytes(out)
    if recovery.digest(result) != EXPECTED or sum(a != b for a,b in zip(stock,result)) != 1037:
        raise ValueError('unexpected v6.7 output')
    return result


def images(backup, stock_path):
    prefix, original = recovery.inputs(backup, stock_path)
    stock = stock_path.read_bytes()
    candidate = build(stock)
    if len(candidate) != SIZE or recovery.digest(candidate) != EXPECTED:
        raise ValueError('unexpected v6.7 image')
    prior = v5.patch(stock)
    if recovery.digest(prior) != v5.V5_SHA:
        raise ValueError('unexpected v5 baseline')
    tail = original[SIZE:]
    return prefix, (original, prior + tail), candidate + tail


def check_live(dev, prefix, allowed):
    live = recovery.read_range(dev, recovery.APP, recovery.END)
    if live not in allowed:
        raise ValueError('expected byte-exact stock or Precision v5; no programming allowed')
    recovery.preflight(dev, prefix, live)
    return live


def verify(dev, prefix, candidate):
    if recovery.read_range(dev, 0, recovery.APP) != prefix:
        raise ValueError('PROTECTED PREFIX MISMATCH: do not mount or write again; investigate')
    if recovery.read_range(dev, recovery.APP, recovery.END) != candidate:
        raise ValueError('APPLICATION MISMATCH: do not mount; stock recovery required')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('backup', type=Path)
    p.add_argument('stock', type=Path)
    p.add_argument('--install', action='store_true')
    args = p.parse_args()
    prefix, allowed, candidate = images(args.backup, args.stock)
    import usb.util
    dev = recovery.cold_dock()
    try:
        live = check_live(dev, prefix, allowed)
        print('PASS: protected prefix, installed stock/v5, metadata tail and pinned v6.7')
        print('Image SHA-256:', EXPECTED)
        print('Plan: 1 metadata start packet plus', len(candidate)//recovery.PAGE, 'application pages')
        if not args.install:
            print('Read-only preflight; no programming reports sent.')
            return
        print('WARNING: all 52 mechanical-model cases pass; physical motor cutoff timing and Nikon behavior unverified.')
        if input('Type INSTALL EXPERIMENTAL V67 to program: ') != 'INSTALL EXPERIMENTAL V67':
            print('Cancelled without programming.')
            return
        if check_live(dev, prefix, allowed) != live:
            raise ValueError('installed application changed during confirmation')
        try:
            recovery.program_stock(dev, prefix, candidate)
        except BaseException:
            print('ABORT: unplug USB immediately. Do not retry packets or mount the adapter on a camera.', flush=True)
            raise
    finally:
        usb.util.dispose_resources(dev)
    print('Reports acknowledged; physical reset required before readback.')
    dev = recovery.cold_dock()
    try:
        verify(dev, prefix, candidate)
        print('PASS: Precision v6.7 and all backed-up protected bytes verified after cold reconnect')
        print('This proves programming integrity only, not safe motor or camera operation.')
    finally:
        usb.util.dispose_resources(dev)


if __name__ == '__main__':
    main()
