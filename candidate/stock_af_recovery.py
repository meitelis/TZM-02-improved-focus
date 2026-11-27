"""Stock v1.3.0 search recovery experiment. No physical AF validation."""
from hashlib import sha256
from pathlib import Path
import argparse
STOCK = 'b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e'
EXPECTED = '62dc1da9800c48700fe495cf805100602364dfefeaf54ea5b06e6f8b7e760537'
REGIONS = {
    0x5148: bytes.fromhex('70b5174d6c88174a944201d0013400e00024a4b26c802000642103f0fdfe89b2002901d101222a712b78002b04d10e4b1b78002b13d009e020000a2103f0ecfe89b2002902d10122084b1a70601f0a2103f0ccff002902d10122054b1a7070bd2c080020cf070000670700207a08002079080020'),
    0x5450: bytes.fromhex('10b5194c2078002801d103f069fa6379164c102b13d0164b1b8862882088991ac31a994204dce389834219d3100017e0e389934201d8002b12d1100010e00d4b5a7998790002104300b203f035fa00b26388984200da18002388984200dd180000b203f0c9fa10bd2c08002040070020c20a002088090020'),
    0x8a48: bytes.fromhex('0f4b800000b2988359692433da78002a06d10022da611a625a625a64094a118000225a601a72884202dc03db032202e0012200e002221a7001225a70da707047400700206c090020'),
}

def patch(stock):
    if len(stock) != 20500 or sha256(stock).hexdigest() != STOCK:
        raise ValueError('requires exact official stock v1.3.0')
    result=bytearray(stock)
    for va,code in REGIONS.items():
        start=va-0x5000
        result[start:start+len(code)]=code
    result=bytes(result)
    if len(result)!=len(stock) or sha256(result).hexdigest()!=EXPECTED or sum(a!=b for a,b in zip(stock,result))!=277:
        raise ValueError('unexpected candidate image')
    for a,b in ((0x8998,0x8a48),(0x8a94,0x8e18),(0x5c74,0x6018),(0x9804,0xa014)):
        if result[a-0x5000:b-0x5000]!=stock[a-0x5000:b-0x5000]:
            raise ValueError('protected region changed')
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stock',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    if a.output.suffix!='.offline-image':p.error('offline research image only')
    result=patch(a.stock.read_bytes())
    if a.output.exists():
        if a.output.read_bytes()!=result:raise ValueError('existing output differs')
    else:
        with a.output.open('xb') as f:f.write(result)
    print('PASS: pinned stock-based recovery candidate',sha256(result).hexdigest())
