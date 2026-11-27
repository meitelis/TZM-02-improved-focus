"""Experimental v6.2 offline builder; no installer or hardware approval."""
import argparse
import re
from pathlib import Path
from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB
import precision_v61 as v61
import precision_v6 as v6

REGIONS = {
    'speed': (0x8998, 0x89e0, bytes.fromhex('0e4a1278013a012a15d80146002800da40420b4a904206d9801a80083230c82805d9c82003e08008322800d93220002900da4042704700207047c0466407002090010000')),
    'target': (0x8a48, 0x8a78, bytes.fromhex('800080b2084b5a7f002a03d09a8a904209d001e000221a62988201225a7700221a7724215a54704748070020')),
    'settle_compare': (0x8db8, 0x8dc8, bytes.fromhex('b38dcb1a0133022b7047')),
    'service': (0x5c74, 0x5cf8, bytes.fromhex('70b54b4d2879002836d0002028711b4ca189ea8b8a1a2282e983607f002829d002f04cfe002827d0208c322811d2144ee168a28a521a0332062a12d8227f032a0ad303f07ff807d801322277062a0dd3012002f09ffe0fe0b185022002f09afe04e0d20f0132227702f08afe208c0130208401e002f0a2ff02f0c4fe4807002040090020')),
}

def build(stock):
    prior = v61.build(stock)
    if v6.digest(prior) != v61.IMAGE_SHA:
        raise ValueError('incorrect v6.1 base')
    # Check that the added leaf helper does not overlap the live PI routine.
    source = Path(v61.__file__).with_suffix('.s').read_text(encoding='utf-8')
    source = re.sub(r'/\*.*?\*/', '', source, flags=re.S)
    parts = dict(re.findall(r'\.section (\w+)\s*\n(.*?)(?=\.section|\Z)', source, re.S))
    pi, _ = Ks(KS_ARCH_ARM, KS_MODE_THUMB).asm(parts['velocity'], addr=0x8d60, as_bytes=True)
    if 0x8d60 + len(pi) > 0x8db8 or prior[0x8d60-v6.BASE:0x8d60-v6.BASE+len(pi)] != pi:
        raise ValueError('PI helper space is not independently verified; abort')
    image = bytearray(prior)
    for name, (start, end, blob) in REGIONS.items():
        if not v6.BASE <= start < start+len(blob) <= end <= 0x9804:
            raise ValueError(f'patch outside allocated region: {name}')
        i = start-v6.BASE
        image[i:i+len(blob)] = blob
    if len(image) != v6.IMAGE_SIZE:
        raise ValueError('unexpected image size')
    for start,end in ((0x5000,0x5c74),(0x5cf8,0x8930),(0x8a94,0x8c30),(0x934c,0xa014)):
        assert image[start-v6.BASE:end-v6.BASE] == prior[start-v6.BASE:end-v6.BASE]
    return bytes(image)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stock',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    if a.output.suffix!='.offline-image':p.error('only .offline-image allowed')
    stock=a.stock.read_bytes(); image=build(stock)
    if a.output.exists():
        if a.output.read_bytes()!=image:raise ValueError('refusing to overwrite different file')
    else:
        with a.output.open('xb') as f:f.write(image)
    print(len(image),'bytes; SHA-256:',v6.digest(image))
    print('OFFLINE REVIEW ONLY: run complete emulator tests before further consideration.')
if __name__=='__main__':main()
