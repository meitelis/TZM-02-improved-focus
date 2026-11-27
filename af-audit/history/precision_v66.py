"""Experimental v6.6 offline builder; bounded coasting, no renewed power."""
from pathlib import Path
import argparse
from pinned_build import apply,digest
from precision_v65 import build as prior
from precision_v66_regions import REGIONS
BASE_SHA='467232208a2ba54f6ab0755232942c35130189bb39de9017f01030c2ddefab5f'
def build(stock):
 base=prior(stock)
 if digest(base)!=BASE_SHA:raise ValueError('unexpected v6.5 base')
 result=apply(base,REGIONS)
 if digest(result)!='d6331d23ea1f68d5b5fc1b22f3d2b6f369ba515edde1561bc559d92637eb251e':raise ValueError('unexpected v6.6 output')
 return result
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('stock',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 if a.output.suffix!='.offline-image':p.error('only .offline-image permitted')
 i=build(a.stock.read_bytes())
 with a.output.open('xb') as f:f.write(i)
 print(len(i),'bytes; SHA-256:',digest(i))
