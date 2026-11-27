"""Stock v1.3.0 research images; no installer. Hardware behavior unverified."""
from hashlib import sha256
from pathlib import Path
import argparse

STOCK='b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e'
EXPECTED='477d6d726f379d2d33b92b8fa844a0f6e319e97f332d8f5240e23de959cf9046'
FEEDBACK=bytes.fromhex('10b5012000f0f0f90f4c2081218a401a00b20e4a914204d9002807da0d4a801804e00b4a904201dd0a4a101a084a904203d860618110e18110bd2721625c002a01d000f08ff810bd40070020ff1f000010270000ff3f0000')
BASE=0x5000
def build(stock,gate=False,endpoint=False,feedback=False):
    if len(stock)!=20500 or sha256(stock).hexdigest()!=STOCK:
        raise ValueError('requires exact pinned official stock v1.3.0')
    out=bytearray(stock)
    if gate:
        if out[0x178:0x17a]!=b'\x12\xd0':raise ValueError('unexpected stock gate branch')
        out[0x178]=9
    if endpoint:
        if out[0x4b0:0x4b4]!=b'\xc2\x0a\x00\x20':raise ValueError('unexpected stock reference')
        out[0x4b0:0x4b2]=b'\x4e\x07'
    if feedback:
        out[0x3930:0x3930+len(FEEDBACK)]=FEEDBACK
    result=bytes(out)
    if gate and endpoint and feedback and sha256(result).hexdigest()!=EXPECTED:
        raise ValueError('unexpected combined image')
    # Preserve motor driver, speed curve, completion routine, all command and packet encoding, profile and initialization data.
    for a,b in ((0x51c4,0x5450),(0x54b4,0x8930),(0x8998,0xa014)):
        if stock[a-BASE:b-BASE]!=result[a-BASE:b-BASE]:
            raise ValueError('unexpected protected region change')
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stock',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--gate',action='store_true');p.add_argument('--endpoint',action='store_true');p.add_argument('--feedback',action='store_true')
    a=p.parse_args()
    if a.output.suffix!='.offline-image' or not (a.gate or a.endpoint or a.feedback):
        p.error('research images only; select one or more independent hypotheses')
    result=build(a.stock.read_bytes(),a.gate,a.endpoint,a.feedback)
    with a.output.open('xb') as f:f.write(result)
    print('OFFLINE ONLY:',sha256(result).hexdigest())
