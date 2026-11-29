"""Precision v5 accuracy-first speed experiment. Not hardware validated."""
import argparse
import hashlib
from pathlib import Path
import precision_v4 as v4
V4_SHA='db7255e75cfbb95639eaded0ae3f1903a90375c9dab1f06e4567c1be1a1586d8'
V5_SHA='6a20c00bfb6dad874876df307bb5aff7fda4091a38ad51643dce4a90d6380677'
OFFSET=0x8998-0x5000
SPEED=bytes.fromhex('124a2423d35c013b012b1dd800281bd0014600da4042642804d8800802280fd202200de064229200904203d864380009193005e0801a80082b308c2800d98c20002900da404270470020704740070020')
def digest(data):return hashlib.sha256(data).hexdigest()
def patch(stock):
    prior=v4.patch(stock)
    if digest(prior)!=V4_SHA:raise ValueError('unexpected v4 baseline')
    image=prior[:OFFSET]+SPEED+prior[OFFSET+len(SPEED):]
    if len(image)!=20500 or digest(image)!=V5_SHA:raise ValueError('unexpected v5 result')
    assert sum(a!=b for a,b in zip(prior,image))==76
    return image
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stock',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    stock=a.stock.read_bytes();image=patch(stock)
    if a.output.exists():
        if a.output.read_bytes()!=image:raise ValueError('existing output differs; refusing overwrite')
    else:
        with a.output.open('xb') as f:f.write(image)
    print(len(image),'bytes; changed from stock:',sum(x!=y for x,y in zip(stock,image)))
    print('SHA256:',digest(image))
if __name__=='__main__':main()
