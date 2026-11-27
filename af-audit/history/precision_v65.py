"""Experimental v6.5 offline builder; bounded coasting, no renewed power."""
from pathlib import Path
import argparse
from pinned_build import apply,digest
from precision_v64 import build as prior
from precision_v65_regions import REGIONS
BASE_SHA='7eb18ea6c60cf62d9784bfaa4867311e67f99c662903cacf3be4f075d1a7d5a1'
def build(stock):
 base=prior(stock)
 if digest(base)!=BASE_SHA:raise ValueError('unexpected v6.4 base')
 return apply(base,REGIONS)
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('stock',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 if a.output.suffix!='.offline-image':p.error('only .offline-image permitted')
 i=build(a.stock.read_bytes())
 with a.output.open('xb') as f:f.write(i)
 print(len(i),'bytes; SHA-256:',digest(i))
