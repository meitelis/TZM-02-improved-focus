"""Experimental v6.4: bounded motor-off settling after drive deadline."""
from pathlib import Path
import argparse
from pinned_build import apply,digest
from precision_v63 import build as prior
from precision_v64_regions import REGIONS
BASE_SHA='9ad926519f5880d8045250d072e42a85dd40962992c4679ac503efda5331af9c'
def build(stock):
 base=prior(stock)
 if digest(base)!=BASE_SHA:raise ValueError('unexpected v6.3 base')
 return apply(base,REGIONS)
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('stock',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 if a.output.suffix!='.offline-image':p.error('only .offline-image permitted')
 i=build(a.stock.read_bytes())
 with a.output.open('xb') as f:f.write(i)
 print(len(i),'bytes; SHA-256:',digest(i))
