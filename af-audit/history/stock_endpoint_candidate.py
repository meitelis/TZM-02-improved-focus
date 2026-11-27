"""Offline-only candidate; use live position for stock endpoint selection."""
from pathlib import Path
import hashlib, struct, argparse
STOCK_SHA='b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e'
BASE=0x5000
ADDR=0x54b0-BASE

def patch(stock):
    if len(stock)!=20500 or hashlib.sha256(stock).hexdigest()!=STOCK_SHA:
        raise ValueError('requires exact official v1.3.0')
    if struct.unpack_from('<I',stock,ADDR)[0]!=0x20000ac2:
        raise ValueError('unexpected stock endpoint reference')
    result=bytearray(stock)
    struct.pack_into('<I',result,ADDR,0x2000074e)
    assert [i+BASE for i,(a,b) in enumerate(zip(stock,result)) if a!=b]==[0x54b0,0x54b1]
    return bytes(result)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stock',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();result=patch(a.stock.read_bytes());a.output.write_bytes(result)
    print('OFFLINE ONLY; two changed bytes; SHA256:',hashlib.sha256(result).hexdigest())
