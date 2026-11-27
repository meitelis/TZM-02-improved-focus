"""Generate an offline TZM-02 Precision v4 candidate, not an approved flash image."""
import argparse
import hashlib
from pathlib import Path
BASE=0x5000
STOCK_SHA='b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e'
REGIONS={
0x5c74: bytes.fromhex('70b51d4d2879002833d0002028711b4ca189ea8b8a1a2282e983607f002826d002f04cfe002824d0208c32281cd2144ee168a28a521a0432082a0ad8e07f002802d1b28d91420ed0b185022002f0a2fe05e0d20f01321c23e25402f0b5fe208c0130208405e0012002f094fe01e002f0a5ff02f09dfec0462c0800204807002040090020'),
0x8930: bytes.fromhex('10b5012000f0f0f9124c2081218a401a00b2114a914204d9002807da104a801804e00e4a904201dd0d4a101a0b4a904204d860618010e081012010bd2521605c002804d000f08ef800202c216054002010bdc04640070020ff1f000010270000ff3f0000'),
0x8a08: bytes.fromhex('20b5054600f042f8012d06d0002024216054022d01d10120607720bd044b1878002803d000201870fdf700f970bdc046380900200120e077f6e0'),
0x5d82: bytes.fromhex('c046c0460d4bc046c046'),
}
PRESERVED=((0x51c4,0x55e4),(0x55e4,0x5c34),(0x5cf8,0x5d82),(0x5d8c,0x6018),(0x8998,0x8a08),(0x8a48,0x8cb4),(0x934c,0x9530),(0x9804,0xa014))

def patch(stock):
    if len(stock)!=20500 or hashlib.sha256(stock).hexdigest()!=STOCK_SHA:
        raise ValueError('not the pinned original v1.3.0')
    image=bytearray(stock)
    for va, code in REGIONS.items():
        off=va-BASE; image[off:off+len(code)]=code
    assert len(image)==len(stock)
    for start,end in PRESERVED:
        assert image[start-BASE:end-BASE]==stock[start-BASE:end-BASE]
    return bytes(image)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stock',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    if a.output.suffix!='.offline-image':p.error('only .offline-image output is permitted')
    stock=a.stock.read_bytes();image=patch(stock)
    with a.output.open('xb') as f:f.write(image)
    print(len(image),'bytes; changed:',sum(x!=y for x,y in zip(stock,image)))
    print('SHA256:',hashlib.sha256(image).hexdigest())
if __name__=='__main__':main()
