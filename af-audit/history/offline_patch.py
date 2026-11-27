"""TZM-02 v1.3.0 experimental in-place patch; never flash this image.

Only two known instruction regions are changed. No additional flash or SRAM
is allocated. Stock shutdown and drive remain; hardware behavior is untested.
"""
import argparse
import hashlib
from pathlib import Path

BASE = 0x5000
SHA256 = 'b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e'
ARRIVAL = 0x8A08
SERVICE = 0x5CA2
STOCK_ARRIVAL = bytes.fromhex('2c230e4ad05c002806d1083bd35c012b03d0022b09d001207047084b1c215a5e5b699a42f8dc0120f6e7044b1c215a5e5b699a42f0db0120eee7c04640070020')
STOCK_SERVICE = bytes.fromhex('2423e05400280bd10e4b5b7f002be5d00c4b1b8c322b06d00133094a1384dde70b4b9847f0e7094b9847d7e7')
# Generated from arrival.s and service.s with Clang ARMv6-M assembler.
ARRIVAL_TEMPLATE = bytes.fromhex('0e4a2723d05c002809d12c23d05c002812d12423d35c002b01d101200ce000201c21515e5369c91a0431082904d81821515e002900d101207047c04640070020')
SERVICE_PATCH = bytes.fromhex('2423e054002808d1637f002be6d0238c322b05d201332384e0e70c4b9847dde70b4b984700202423e054d7e7')


def patch(stock: bytes, tolerance: int) -> bytes:
    if len(stock) != 20500 or hashlib.sha256(stock).hexdigest() != SHA256:
        raise ValueError('input is not the pinned stock v1.3.0 specimen')
    if not 0 <= tolerance <= 127:
        raise ValueError('tolerance must be 0..127 encoder counts (experimental)')
    arrival = bytearray(ARRIVAL_TEMPLATE)
    if arrival[0x28:0x2c] != bytes.fromhex('04310829'):
        raise AssertionError('unexpected instruction template')
    arrival[0x28] = tolerance
    arrival[0x2a] = 2*tolerance
    result = bytearray(stock)
    for va, before, after in ((ARRIVAL, STOCK_ARRIVAL, arrival),
                              (SERVICE, STOCK_SERVICE, SERVICE_PATCH)):
        off = va - BASE
        if len(before) != len(after) or stock[off:off+len(before)] != before:
            raise ValueError(f'patch precondition failed at {va:#x}')
        result[off:off+len(before)] = after
    return bytes(result)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stock', type=Path)
    p.add_argument('output', type=Path, help='new .offline-image file; not a flash release')
    p.add_argument('--tolerance', required=True, type=int, help='experimental encoder-count tolerance; no production default')
    a = p.parse_args()
    if a.output.suffix != '.offline-image':
        p.error('output must end in .offline-image')
    stock = a.stock.read_bytes()
    image = patch(stock, a.tolerance)
    with a.output.open('xb') as f:
        f.write(image)
    print(f'OFFLINE EXPERIMENT ONLY: {a.output} ({len(image)} bytes)')
    print('sha256:', hashlib.sha256(image).hexdigest())
    print('changed bytes:', sum(x != y for x, y in zip(stock, image)))


if __name__ == '__main__':
    main()
