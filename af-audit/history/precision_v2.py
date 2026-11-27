"""Offline second revision; do not flash. Stock shutdown and PID are retained."""
import argparse
import hashlib
from pathlib import Path
from offline_patch import BASE, ARRIVAL, patch as patch_v1

REPORT = 0x5D82
REPORT_STOCK = bytes.fromhex('0d4b98470d4b24229854')
REPORT_V2 = bytes.fromhex('00e0c0460d4b00e0c046')
ARRIVAL_V2 = bytes.fromhex('0e4a2723d05c002802d10533d05c704700201c21515e5369c91a0431082909d8118b002906d1518d01315185012900d9012070475085fce70000000040070020')


def patch(stock: bytes, tolerance: int) -> bytes:
    image = bytearray(patch_v1(stock, tolerance))
    start = ARRIVAL - BASE
    arrival = bytearray(ARRIVAL_V2)
    assert len(arrival) == 64 and arrival[0x1a:0x1e] == bytes.fromhex('04310829')
    arrival[0x1a] = tolerance
    arrival[0x1c] = 2 * tolerance
    image[start:start+64] = arrival
    start = REPORT - BASE
    if stock[start:start+len(REPORT_STOCK)] != REPORT_STOCK:
        raise ValueError('report hook does not match stock')
    image[start:start+len(REPORT_STOCK)] = REPORT_V2
    return bytes(image)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stock', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--tolerance', required=True, type=int)
    args = p.parse_args()
    if args.output.suffix != '.offline-image':
        p.error('output must be an .offline-image, not a flash release')
    stock = args.stock.read_bytes()
    image = patch(stock, args.tolerance)
    with args.output.open('xb') as f:
        f.write(image)
    print(len(image), 'bytes; changed:', sum(a != b for a,b in zip(stock,image)))
    print('SHA256:', hashlib.sha256(image).hexdigest())

if __name__ == '__main__':
    main()
