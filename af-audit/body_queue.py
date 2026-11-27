"""Read-only camera container and CPU checks. Supply the three retail images and Firmware.cs."""
import argparse
import binascii
from hashlib import sha256
from pathlib import Path
import re
import struct

import numpy as np
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_ARCH_ARM64, CS_MODE_ARM
from unicorn import Uc, UC_ARCH_ARM64, UC_ARCH_ARM, UC_MODE_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn import arm_const as arm, arm64_const as a64

INPUTS = {
    "Z6II": "5a9640b4c07abe1ecbf5a52655cbec6b893bba045bb2a1a1d21055b9f8f9d06d",
    "Z9": "0ae5254917442c8f0375e7d97ffad99a01c9efc349c2398a5d08026a1e55d139",
    "Z8": "d662dd9dd5da937cb418162c238065e918dcefafd47b47537c3f934d39e83037",
}


def tables(path):
    data=path.read_bytes()
    assert sha256(data).hexdigest()=="cc28549885b3f330316d1211d28205375727075d1d634406c789cca714f466f5"
    source=data.decode("utf-8-sig")
    result=[]
    for i in (1,2,3):
        group=re.search(rf"Xor_Ord{i}\s*=\s*\{{([^}}]+)\}}",source)[1]
        row=[int(x,16)&255 for x in re.findall(r"0x[\da-fA-F]+",group)]
        assert len(row)==256
        result.append(np.array(row,dtype=np.uint8))
    return result


def main_module(path, model, rows):
    blob=path.read_bytes()
    assert sha256(blob).hexdigest()==INPUTS[model]
    body=np.frombuffer(blob,np.uint8,offset=32).copy()
    assert bytes(body[:32])==b" "*32
    for start in range(32,len(body),1<<20):
        block=body[start:start+(1<<20)]
        idx=np.arange(start,start+len(block),dtype=np.uint32)
        for n,row in enumerate(rows):
            block^=row[(idx>>(8*n))&255]
    data=memoryview(body)
    n,end=struct.unpack_from(">II",data,32)
    assert end==48+32*n and not any(data[40:48])
    out=None
    for i in range(n):
        label,o,k,pad=struct.unpack_from(">16sII8s",data,48+32*i)
        assert o==end and not any(pad) and k>=2 and o+k<=len(data)-16
        end=o+k
        m=data[o:end]
        crc=binascii.crc_hqx(m[:-2],0)
        assert crc==int.from_bytes(m[-2:],"big")
        print(model,label.rstrip(b"\0").decode(),f"offset={o:#x} length={k} CRC={crc:04x}")
        if label.startswith(b"eg") and b"_sla_" not in label:
            out=bytes(m[:-2])
    assert end==len(data)-16 and not any(data[-14:])
    crc=binascii.crc_hqx(data[:-16],0)
    assert crc==int.from_bytes(data[-16:-14],"big") and out is not None
    print(model,f"package CRC={crc:04x}")
    for label in (b"LensProtocolServ",b"LensCommandServi",b"LensDriveInfoSer"):
        p=out.index(label+b"\0")
        print(model,hex(p),label.decode(),f"preceding halfword={struct.unpack_from('<H',out,p-2)[0]:#x}")
    return out


def replay(module,model):
    """Run the configuration and FIFO leaves; only mapping selected pages is required."""
    wide=model!="Z6II"
    cpu=Uc(UC_ARCH_ARM64,UC_MODE_ARM) if wide else Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM) if wide else Cs(CS_ARCH_ARM,CS_MODE_THUMB)
    base=0x40160000 if wide else 0x10020000
    sp,lr,pc,args=((a64.UC_ARM64_REG_SP,a64.UC_ARM64_REG_LR,a64.UC_ARM64_REG_PC,
                    [a64.UC_ARM64_REG_X0,a64.UC_ARM64_REG_X1,a64.UC_ARM64_REG_X2])
                   if wide else (arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC,
                                 [arm.UC_ARM_REG_R0,arm.UC_ARM_REG_R1,arm.UC_ARM_REG_R2]))
    pages=set()
    def map_region(address,n):
        for p in range(address&~4095,(address+n+4095)&~4095,4096):
            if p not in pages:
                cpu.mem_map(p,4096)
                pages.add(p)
    def code(o,n):
        map_region(base+o,n)
        cpu.mem_write(base+o,module[o:o+n])
    def enter(start,end,limit=1000):
        cpu.emu_start((base+start)|int(not wide),end,count=limit)
        assert cpu.reg_read(pc)==end
    stack=0x70001000
    map_region(stack-4096,8192)
    cpu.reg_write(sp,stack)
    nameoff=module.index(b"AfLensQue\0")
    if wide:
        start,setup,tableva=(0xc910c8,0xc8ec68,0xa02a03ba0) if model=="Z9" else (0xc8f6b8,0xc8d258,0xa029ea270)
        code(start,0x50)
        enter(start,base+setup)
        obj,desc,name=[cpu.reg_read(r) for r in args]
        assert name==tableva-16
        width=cpu.mem_read(desc+8,1)[0]
        slots=int.from_bytes(cpu.mem_read(desc+12,4),"little")
        data=int.from_bytes(cpu.mem_read(desc,8),"little")
        assert data+width*slots==obj and (width,slots)==(160,8)
        # Execute the located jump-table consumer for each in-range index.
        targets=struct.unpack_from("<4Q",module,nameoff+16)
        dispatch=targets[0]-base-40
        code(dispatch,44)
        map_region(name,48)
        cpu.mem_write(name,module[nameoff:nameoff+48])
        for index,target in enumerate(targets,1):
            cpu.reg_write(args[0],index)
            enter(dispatch,target)
        cpu.reg_write(args[0],obj)
        cpu.reg_write(args[1],desc)
        cpu.reg_write(args[2],name)
        init_end=setup+0x28
        push,pop=setup+0x12c,setup+0x178  # unguarded leaves inside the queue lock
    else:
        start,setup=0x2c9d6a,0x355ad8
        code(start,0x20)
        code(nameoff-32,48)
        enter(start,base+setup)
        obj,desc,name=[cpu.reg_read(r) for r in args]
        assert name==base+nameoff
        data,width,slots=struct.unpack("<IB3xI",cpu.mem_read(desc,12))
        assert (width,slots)==(116,8) and data==obj+0x18
        init_end=0x355af2
        push,pop=0x355b82,0x355bae
    map_region(obj,32)
    map_region(data,width*slots)
    code(setup,0x240)
    enter(setup,base+init_end)
    # Both routines call the same generic copy primitive. Emulate precisely
    # that transfer; no task scheduling, lens messages, or sensor inputs.
    def asm_at(o,n):
        return list(md.disasm(module[o:o+n],base+o))
    copy_sites=[i for i in asm_at(push,pop-push) if i.mnemonic in ("bl","blx")]
    assert len(copy_sites)==1
    copy_target=int(copy_sites[0].op_str.lstrip("#"),16)
    map_region(copy_target,4)
    def copy_bytes(uc,addr,size,_):
        dst,src,n=[uc.reg_read(r) for r in args]
        assert n==width
        uc.mem_write(dst,bytes(uc.mem_read(src,n)))
        uc.reg_write(pc,uc.reg_read(lr))
    cpu.hook_add(UC_HOOK_CODE,copy_bytes,begin=copy_target,end=copy_target)
    stop=stack+0x800
    payload=stack+0x100
    def leaf(offset):
        cpu.reg_write(args[0],obj)
        cpu.reg_write(args[1],payload)
        cpu.reg_write(lr,stop|int(not wide))
        enter(offset,stop)
        return cpu.reg_read(args[0])
    def enqueue(k):
        cpu.mem_write(payload,bytes([k])*width)
        leaf(push)
    def dequeue(k):
        assert leaf(pop)==1 and bytes(cpu.mem_read(payload,width))==bytes([k])*width
    for k in range(9):
        enqueue(k)
    for k in range(3):
        dequeue(k)
    for k in range(9,12):
        enqueue(k)
    for k in [3,4,5,6,7,9,10,11]:
        dequeue(k)
    assert leaf(pop)==0
    print(model,f"PASS AfLensQue object {obj:#x}, {slots} slots of {width} bytes; full, empty, FIFO and wrap")
    if not wide:
        # The event handler at 0x2c9bd0 can call this queue maintenance
        # routine. Run its complete snapshot/dequeue/filter/requeue loop.
        code(0x2c9e98,0x68)
        def lock_boundary(uc,addr,size,_):
            uc.reg_write(pc,uc.reg_read(lr))
        for off in (0x33d1ba,0x33d1c0):
            map_region(base+off,4)
            cpu.hook_add(UC_HOOK_CODE,lock_boundary,begin=base+off,end=base+off)
        dropped=[]
        for first in range(0,256,8):
            for value in range(first,first+8):
                enqueue(value)
            leaf(0x2c9e98)
            survivors=[]
            while leaf(pop):
                record=bytes(cpu.mem_read(payload,width))
                assert record==bytes([record[0]])*width
                survivors.append(record[0])
            assert survivors==sorted(survivors)
            dropped.extend(sorted(set(range(first,first+8))-set(survivors)))
        assert dropped==[3,5,6,7,8,9,11,13]
        print("Z6II PASS queue maintenance across all 256 leading byte values; removed",dropped)


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization")
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("table_source","z6ii","z9","z8"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    rows=tables(a.table_source)
    for model,path in zip(INPUTS,(a.z6ii,a.z9,a.z8),strict=True):
        replay(main_module(path,model,rows),model)
