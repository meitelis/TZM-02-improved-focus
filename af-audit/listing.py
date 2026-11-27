"""Decode changed routines. Known literal pools are emitted as words."""
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from pathlib import Path
import struct,sys
from candidate import build
from stock_af_recovery import patch

def listing(title,image,ranges):
    decoder=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
    for start,pool,end in ranges:
        print(f"\n{title} {start:#06x}")
        data=image[start-0x5000:pool-0x5000]
        instructions=list(decoder.disasm(data,start))
        assert sum(i.size for i in instructions)==len(data)
        for i in instructions:
            print(f"{i.address:04x}  {i.bytes.hex():8}  {i.mnemonic:6} {i.op_str}")
        for addr in range(pool,end,4):
            word=struct.unpack_from("<I",image,addr-0x5000)[0]
            print(f"{addr:04x}            .word  0x{word:08x}")

if __name__=="__main__":
    stock=Path(sys.argv[1]).read_bytes()
    listing("stock",stock,[(0x5148,0x51ac,0x51c4),(0x5450,0x54ac,0x54c8),
                           (0x5c74,0x5cdc,0x5cf8),(0x8930,0x8984,0x8998),
                           (0x8a08,0x8a44,0x8a48),(0x8a48,0x8a90,0x8a94)])
    listing("277",patch(stock),[(0x5148,0x51a8,0x51bc),(0x5450,0x54b8,0x54c8),
                                (0x8a48,0x8a88,0x8a90)])
    listing("local feedback",build(stock),[(0x5c74,0x5cf4,0x5cf8),(0x8a48,0x8a8c,0x8a94)])
