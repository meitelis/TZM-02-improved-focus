from pathlib import Path
import hashlib, struct
STOCK_SHA='b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e'
EXPECTED='54028664db59a57a1c2bd199a3d76aa31651c5b03d0a488cbf51c9084393da6b'
BASE=0x5000
ADDR=0x54b0-BASE

def patch(stock):
    if len(stock)!=20500 or hashlib.sha256(stock).hexdigest()!=STOCK_SHA:
        raise ValueError('requires exact official v1.3.0')
    if struct.unpack_from('<I',stock,ADDR)[0]!=0x20000ac2:
        raise ValueError('unexpected stock endpoint reference')
    result=bytearray(stock)
    struct.pack_into('<I',result,ADDR,0x2000074e)
    if [i+BASE for i,(a,b) in enumerate(zip(stock,result)) if a!=b]!=[0x54b0,0x54b1] or hashlib.sha256(result).hexdigest()!=EXPECTED:
        raise ValueError('unexpected patched bytes')
    return bytes(result)
