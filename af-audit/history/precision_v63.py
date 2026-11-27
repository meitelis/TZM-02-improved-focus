"""Precision v6.3 offline-only image builder."""
from pathlib import Path
import argparse
from pinned_build import v62, apply, digest
from precision_v63_regions import REGIONS
BASE_SHA='c393634b4342256cd54940f7a2ef57db55f5a11b41fef092dc4290795dd8112b'

def build(stock):
 base=v62(stock)
 if digest(base)!=BASE_SHA:raise ValueError('incorrect v6.2 base')
 image=apply(base,REGIONS)
 for start,end in ((0x5000,0x5c74),(0x5cf8,0x8998),(0x89e0,0x8c30),(0x8c8c,0x8d60),(0x8dc8,0xa014)):
  assert base[start-0x5000:end-0x5000]==image[start-0x5000:end-0x5000]
 return image
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('stock',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 if a.output.suffix!='.offline-image':p.error('only .offline-image permitted')
 image=build(a.stock.read_bytes())
 with a.output.open('xb') as f:f.write(image)
 print(len(image),'bytes; SHA-256:',digest(image))
