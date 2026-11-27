"""Research candidate: sample while motor active, do not send extra Nikon packets.
No installer; physical camera behavior not verified.
"""
from pathlib import Path
from hashlib import sha256
import argparse
STOCK='b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e'
EXPECTED='24cf0aca2f84dccb1d7e6c33108cd3abfc54c7afc7f396021b434311ba8111ea'
SCHEDULE=bytes.fromhex('70b5174d6c88174a944201d0013400e00024a4b26c802000642103f0fdfe89b2002901d101222a712b78002b04d10e4b1b78002b13d009e020000a2103f0ecfe89b2002902d10122084b1a70601f0a2103f0ccff002902d10122054b1a7070bd2c080020cf070000670700207a08002079080020')
def build(stock,endpoint=True):
    if len(stock)!=20500 or sha256(stock).hexdigest()!=STOCK:
        raise ValueError('requires exact official stock v1.3.0')
    out=bytearray(stock)
    if len(SCHEDULE)!=116 or sha256(SCHEDULE).hexdigest()!='0128531c9289d8a9f617e7e201c11010a51cd76aea16b127f28b78856850c9b7':
        raise ValueError('unexpected scheduler machine code')
    out[0x148:0x148+len(SCHEDULE)]=SCHEDULE
    if endpoint:
        if out[0x4b0:0x4b4]!=bytes.fromhex('c20a0020'):
            raise ValueError('unexpected endpoint reference')
        out[0x4b0:0x4b2]=bytes.fromhex('4e07')
    result=bytes(out)
    if endpoint and (sha256(result).hexdigest()!=EXPECTED or sum(a!=b for a,b in zip(stock,result))!=98):
        raise ValueError('unexpected candidate')
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stock',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--scheduler-only',action='store_true');a=p.parse_args()
    if a.output.suffix!='.offline-image':p.error('offline research image only')
    data=build(a.stock.read_bytes(),not a.scheduler_only)
    with a.output.open('xb') as f:f.write(data)
    print('OFFLINE ONLY',sha256(data).hexdigest())
