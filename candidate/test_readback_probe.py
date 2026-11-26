import argparse
import struct
from pathlib import Path
from readback_probe import (APP, END, BLOCK, VIRTUAL_BASE, READ_HEADER, read_request,
                            read_block, probe, backup)

class Mock:
    def __init__(self, flash, numbered=False):
        self.flash=flash; self.numbered=numbered; self.address=None; self.requests=[]
    def write(self, request):
        assert len(request)==65 and request[:7]==b'\0'+READ_HEADER
        assert request[11:]==bytes(54)
        self.address=struct.unpack_from('<I',request,7)[0]-VIRTUAL_BASE
        assert 0<=self.address<END and self.address%BLOCK==0
        self.requests.append(self.address)
        return len(request)
    def read(self, length, timeout):
        assert length==65 and timeout==2000
        data=self.flash[self.address:self.address+BLOCK]
        return (b'\0'+data if self.numbered else data)

def tests(stock):
    image=bytes([0xa5])*APP+stock+bytes(END-APP-len(stock))
    assert read_request(APP).hex() == '0095276818030300500008'+'00'*54
    for numbered in (False,True):
        dev=Mock(image,numbered)
        probe(dev,stock)
        assert dev.requests==[APP,APP+BLOCK,0x6100]*2
        dev=Mock(image,numbered)
        assert backup(dev,stock)==image
        assert dev.requests==[APP,APP+BLOCK,0x6100]*2+list(range(0,END,BLOCK))*2
    corrupt=bytearray(image); corrupt[APP]^=1
    dev=Mock(bytes(corrupt))
    try: backup(dev,stock)
    except ValueError: pass
    else: raise AssertionError('mismatched stock accepted')
    assert dev.requests==[APP]
    for offset in (-64,1,END):
        try: read_request(offset)
        except ValueError: pass
        else: raise AssertionError('invalid address accepted')
    dev=Mock(b'')
    try: read_block(dev,APP)
    except OSError: pass
    else: raise AssertionError('short response accepted')
    print('PASS: exact read request, both report formats, known-stock gate, repeatable backup and failure paths')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stock',type=Path);tests(p.parse_args().stock.read_bytes())
