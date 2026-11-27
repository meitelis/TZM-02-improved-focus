"""Assemble the experimental v6.1 application in memory for offline review."""
from pathlib import Path
import re

from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB
import precision_v6 as v6

IMAGE_SHA = 'd80b373e5cd83e39e2f5e2723e4ada03b9a84caa05a718ab1d8237892b4ecdc7'

LAYOUT = {
    'speed': (0x8998, 0x89E0),
    'cutoff': (0x89E0, 0x89F4),
    'velocity': (0x8D60, 0x8DC8),
    'motor': (0x8C30, 0x8C8C),
    'poll': (0x8C8C, 0x8CB4),
    'rest': (0x8A78, 0x8A94),
    'service': (0x5C74, 0x5CF8),
}


def build(stock):
    image = bytearray(v6.patch(stock))
    text = Path(__file__).with_suffix('.s').read_text(encoding='utf-8')
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
    sections = dict(re.findall(r'\.section (\w+)\s*\n(.*?)(?=\.section|\Z)', text, re.S))
    if sections.keys() != LAYOUT.keys():
        raise ValueError('assembly section mismatch')
    assembler = Ks(KS_ARCH_ARM, KS_MODE_THUMB)
    for name, (start, limit) in LAYOUT.items():
        blob, _ = assembler.asm(sections[name], addr=start, as_bytes=True)
        if start + len(blob) > limit:
            raise ValueError(f'{name} requires {len(blob)} bytes, available {limit-start}')
        offset = start - v6.BASE
        image[offset:offset + len(blob)] = blob
    if len(image) != v6.IMAGE_SIZE or v6.digest(image) != IMAGE_SHA:
        raise ValueError('unexpected v6.1 application image')
    return bytes(image)
