"""Read-only full physical flash audit. No erase/program/unlock commands."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import dock

BASE=0x08000000
PARAM_BLOCK=0x41004000
PAGE=64
ROW=256
CAPACITY=0x20000
KNOWN_END=0x14000

def sha(data):
    return hashlib.sha256(data).hexdigest()

def read(dev,address):
    # This is the already hardware-tested read opcode only. Do not call
    # dock.program, preflight, or any erase/unlock routine.
    if address%PAGE or not (0<=address<CAPACITY or
       BASE<=address<BASE+CAPACITY or address==PARAM_BLOCK):
        raise ValueError("read outside audit allowlist")
    packet=dock.read_request(address)
    if packet[:6]!=bytes.fromhex("952768180303"):
        raise ValueError("unexpected read opcode")
    return dock.exchange(dev,packet)

def geometry(dev):
    b=read(dev,PARAM_BLOCK)
    param=struct.unpack_from("<I",b,8)[0]
    lock=struct.unpack_from("<H",b,0x20)[0]
    pages=param&0xffff
    page_size=8<<((param>>16)&7)
    if pages*page_size!=CAPACITY or page_size!=PAGE or pages!=2048:
        raise ValueError(f"unexpected geometry: PARAM={param:#x}; stop")
    return {"param":hex(param),"lock":hex(lock),"pages":pages,
            "page_bytes":page_size,"capacity_bytes":CAPACITY,
            "lock_region_bytes":CAPACITY//16,
            "unlocked_regions":[i for i in range(16) if lock&(1<<i)]}

def scan(dev,base,reverse=False,progress=None):
    out=bytearray(CAPACITY)
    offsets=range(CAPACITY-PAGE,-1,-PAGE) if reverse else range(0,CAPACITY,PAGE)
    for n,off in enumerate(offsets,1):
        out[off:off+PAGE]=read(dev,base+off)
        if progress and n%256==0:progress(n,len(offsets))
    return bytes(out)

def ranges(data):
    """Merge contiguous rows with identical erased/zero/mixed classification."""
    result=[]
    for off in range(0,len(data),ROW):
        row=data[off:off+ROW]
        state="ff" if row==b"\xff"*ROW else "zero" if row==bytes(ROW) else "mixed"
        if result and result[-1]["state"]==state:
            result[-1]["end_exclusive"]=off+ROW
        else:result.append({"start":off,"end_exclusive":off+ROW,"state":state})
    return result

def analyze(data,g):
    sections=[]
    for start,end in ((0,0x5000),(0x5000,0xa040),(0xa040,0xf900),
                      (0xf900,0xff00),(0xff00,0x14000),(0x14000,CAPACITY)):
        b=data[start:end]
        sections.append({"start":hex(start),"end_exclusive":hex(end),
                         "sha256":sha(b),"ff_bytes":b.count(255),
                         "zero_bytes":b.count(0),"size":len(b)})
    candidates=[]
    for r in ranges(data):
        start=max(r["start"],KNOWN_END)
        end=r["end_exclusive"]
        if r["state"]!="ff" or start>=end:continue
        for i in range(start//8192,(end-1)//8192+1):
            a=max(start,i*8192);b=min(end,(i+1)*8192)
            if i in g["unlocked_regions"]:
                candidates.append({"start":hex(a),"end_exclusive":hex(b),
                                   "bytes":b-a,"lock_region":i})
    # Identical halves or all-FF above boundary may indicate address masking
    # or a bootloader sentinel rather than independently addressed cells.
    mirrors=[hex(off) for off in range(0x10000,CAPACITY,8192)
             if data[off:off+8192]==data[off-0x10000:off-0x10000+8192]]
    return {"geometry":g,"sha256":sha(data),"sections":sections,
            "row_ranges":[{**r,"start":hex(r["start"]),"end_exclusive":hex(r["end_exclusive"])} for r in ranges(data)],
            "erased_unlocked_candidate_regions":candidates,
            "matching_lower_half_regions":mirrors,
            "upper_all_ff":data[KNOWN_END:]==b"\xff"*(CAPACITY-KNOWN_END),
            "warning":"Erased readback and lock bits are not proof of unused or safely writable flash; address decoding, ownership, HAL and rollback still require verification."}

def audit(dev,prefix,stock,progress=print):
    g=geometry(dev)
    # Check both address conventions against actual backup before reading high.
    for off in (0,0x4000,0x4100,0x5000):
        expected=(prefix+stock)[off:off+PAGE]
        if read(dev,BASE+off)!=expected or read(dev,off)!=expected:
            raise ValueError(f"backup/address probe mismatch at {off:#x}; stop")
    # Two independent ordered traversals via the two read address conventions.
    progress("Pass 1: virtual address, ascending")
    a=scan(dev,BASE,progress=lambda n,t:progress(f"  {n}/{t} pages"))
    progress("Pass 2: physical address, descending")
    b=scan(dev,0,True,progress=lambda n,t:progress(f"  {n}/{t} pages"))
    if a!=b:raise ValueError("full readbacks disagree; no result accepted")
    if a[:len(prefix)]!=prefix:raise ValueError("protected prefix changed")
    if geometry(dev)!=g:raise ValueError("NVM geometry/lock changed during audit")
    return a,analyze(a,g)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    from install import DEFAULT_BACKUP,DEFAULT_STOCK
    p.add_argument("--backup",type=Path,default=DEFAULT_BACKUP)
    p.add_argument("--stock",type=Path,default=DEFAULT_STOCK)
    p.add_argument("--output",type=Path,required=True,help="new output directory")
    a=p.parse_args()
    if a.output.exists():p.error("output already exists")
    prefix,stock=dock.inputs(a.backup,a.stock)
    import usb.util
    dev=dock.cold_dock()
    try:
        data,report=audit(dev,prefix,stock)
    finally:
        usb.util.dispose_resources(dev)
    a.output.mkdir()
    with (a.output/"flash-128k.bin").open("xb") as f:f.write(data)
    with (a.output/"flash-map.json").open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2);f.write("\n")
    print("PASS matching 131072-byte reads, protected prefix and geometry")
    print("SHA-256:",report["sha256"])
    print("Candidate erased/unlocked regions:",report["erased_unlocked_candidate_regions"])
    print("Saved:",a.output)
    print("No programming, erase or unlock commands sent.")
if __name__=="__main__":main()
