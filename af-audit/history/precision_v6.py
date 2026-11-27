"""Build the pinned, experimental TZM-02 v6 application for offline testing."""

import argparse
import hashlib
from pathlib import Path
import re

from precision_v4 import BASE, STOCK_SHA


IMAGE_SIZE = 20500
SECTIONS = {
    # Stock address, end of allocated instruction/literal range, machine code.
    'service': (0x5C74, 0x5CF8,
                '70b51c4d2879002832d0002028711a4ca189ea8b8a1a2282e983607f002825d0'
                '02f04cfe002823d0208c32280dd2134ee168a28a521a0432082a0ed8227f032a'
                '06d1b28d914203d1012002f0a3fe0fe0b185022002f09efe04e0d20f01322277'
                '02f08efe208c0130208401e002f0a6ff02f0cafe2c0800204807002040090020'),
    'startup': (0x8858, 0x8884,
                '10b5084b8222d2010b2101ca01c30139fbd12c3b5977d97780225202c023db059a6110bd48070020'),
    'feedback': (0x8930, 0x8998,
                 '10b5012000f0f0f9114c2081218a401a00b2104a914204d9002807da0f4a8018'
                 '04e00d4a904201dd0c4a101a0a4a904204d860618010e081012010bd2521605c'
                 '002802d0002000f047f8002010bd00bf40070020ff1f000010270000ff3f0000'),
    'speed': (0x8998, 0x89F4,
              '134a137f013b012b1fd80028014600da4042642801d8800813e00e4a904206d86438'
              'c008193032280bd9322009e0801ac82802d88008323003e06438c82800d9c8200029'
              '00da404270470020704700bf4807002090010000'),
    'drive': (0x89F4, 0x8A08, 'e27f002a04d1002800d1b1850122e27714e1'),
    'stop_mode': (0x8A08, 0x8A48,
                  '70b5064600f042f8094c00202077094de860286168616863012e07d024216054'
                  '022e03d1012060770320207770bd00bf4807002074070020'),
    'target': (0x8A48, 0x8A7C,
               '800080b2094b5a7f002a05d09a8a90420bd01a8a002a01d000221a62988201225a7700221a7724215a54704748070020'),
    'service_rest': (0x8A7C, 0x8A94, '044b1878002803d000201870fdf7d4f870bd00bf38090020'),
}

# Remove the stock crossing/latch update from report refresh. Preserve the
# following position copy and its r3 base, as in v4/v5.
REPORT_ADDRESS = 0x5D82
REPORT = bytes.fromhex('c046c0460d4bc046c046')
V6_SHA = '5a7e98bfe3e4d3cd9a457986e5eda64d70251ae69b030b905f0af880291d074b'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def patch(stock):
    if len(stock) != IMAGE_SIZE or digest(stock) != STOCK_SHA:
        raise ValueError('expected the pinned stock v1.3.0 application')
    image = bytearray(stock)
    for name, (start, end, encoded) in SECTIONS.items():
        code = bytes.fromhex(encoded)
        if not BASE <= start < start + len(code) <= end <= 0x9804:
            raise ValueError(f'patch section exceeds its allocated range: {name}')
        offset = start - BASE
        image[offset:offset + len(code)] = code
    offset = REPORT_ADDRESS - BASE
    image[offset:offset + len(REPORT)] = REPORT
    if len(image) != IMAGE_SIZE or digest(image) != V6_SHA:
        raise ValueError('unexpected v6 build output')
    return bytes(image)


def verify_source():
    from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB

    symbols = {name.upper(): section[0] for name, section in SECTIONS.items()}
    symbols.update(SHUTDOWN=0x8A94, MOTOR=0x8C30, SENSOR=0x8D18, SAVE=0x5C34)
    source = Path(__file__).with_suffix('.s').read_text(encoding='utf-8')
    source = re.sub(r'/\*.*?\*/', '', source, flags=re.S)
    parts = dict(re.findall(r'\.section (\w+)\s*\n(.*?)(?=\.section|\Z)', source, re.S))
    if parts.keys() != SECTIONS.keys():
        raise ValueError('assembly sections do not match the image layout')
    assembler = Ks(KS_ARCH_ARM, KS_MODE_THUMB)
    for name, part in parts.items():
        address, _, expected = SECTIONS[name]
        part = re.sub(r'\b[A-Z_]+\b', lambda match: hex(symbols[match[0]]), part)
        code, _ = assembler.asm(part, addr=address, as_bytes=True)
        if code != bytes.fromhex(expected):
            raise ValueError(f'assembled bytes differ in {name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stock', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--verify-source', action='store_true')
    args = parser.parse_args()
    if args.output.suffix != '.offline-image':
        parser.error('output must use the .offline-image suffix')
    if args.verify_source:
        verify_source()
    stock = args.stock.read_bytes()
    image = patch(stock)
    if args.output.exists():
        if args.output.read_bytes() != image:
            raise ValueError('existing output differs')
    else:
        with args.output.open('xb') as destination:
            destination.write(image)
    print(f'{len(image)} bytes; {sum(a != b for a, b in zip(stock, image))} changed from stock')
    print(f'SHA256: {digest(image)}')


if __name__ == '__main__':
    main()
