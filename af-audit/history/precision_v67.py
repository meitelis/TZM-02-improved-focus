"""Pinned v6.7 offline builder; NOT a flash release."""
from pathlib import Path
import argparse
from pinned_build import apply,digest
from precision_v66 import build as prior
from precision_v67_regions import REGIONS
BASE_SHA='d6331d23ea1f68d5b5fc1b22f3d2b6f369ba515edde1561bc559d92637eb251e'
IMAGE_SHA='c025cec2aee74bb6eb02923e9bff255058c7f8e138a45c44da7c8f028680cb54'
def build(stock):
 base=prior(stock)
 if digest(base)!=BASE_SHA:raise ValueError('unexpected v6.6 base')
 image=apply(base,REGIONS)
 if digest(image)!=IMAGE_SHA:raise ValueError('unexpected v6.7 image')
 return image
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('stock',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 if a.output.suffix!='.offline-image':p.error('only .offline-image permitted')
 with a.output.open('xb') as f:f.write(build(a.stock.read_bytes()))
 print('SHA-256:',IMAGE_SHA)
