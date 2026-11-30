"""Join actual stock query results to verified body parsers.

No new diagnostic firmware; no fabricated optical field semantics. Retained
capture prefixes and synthetic checksum-valid headers are labeled separately.
"""
import json
import struct
from pathlib import Path

# Includes the real 0076 and 0016 headers and immediately adjacent
# primary AF-related query entries, not arbitrary synthetic movement data.
QUERIES=((0x70,14),(0x74,8),(0x76,12),(0x57e,4),(0x10,28),(0x12,66),
         (0x20,258),(0x120,24),(0x220,6),(0x16,4))
CAPTURE76=bytes.fromhex("5516017600050019")
assert sum(CAPTURE76)%256==0

def adapter(stock,cal,header):
    from test_v6_subset import Firmware,RAM
    from test_recovery import raw,tap
    from thumb_subset import UC_HOOK_CODE
    def trial(frame,profile,pos):
        m=Firmware(stock,initial=pos,calibration=cal)
        m.call(0x51c4,profile)
        replies=tap(m)
        before=m.get(RAM+0x831)
        error=None
        try:raw(m,frame)
        except AssertionError as e:error=str(e)
        return dict(staged=[x.hex() for x in replies],error=error,
                    mode_before=before,mode_after=m.get(RAM+0x831))
    results={}
    for op,n in QUERIES:
        # Keep distinct fixture inputs and compare at real captured position.
        base=header(op,n)
        for profile in (0,56,96,120):
            for pos in (128,2115,6528):
                r=trial(base,profile,pos)
                if profile==0 and pos==2115:results[op]=r
                print("AF_QUERY_ADAPTER",hex(op),profile,pos,json.dumps(r),flush=True)
    # Exact retained header, not a reconstruction of its following block.
    for profile in (0,56,96,120):
        r=trial(CAPTURE76,profile,2115)
        assert [x[2:] for x in r["staged"]]==[x[2:] for x in trial(header(0x76,12),profile,2115)["staged"]]
        print("AF_QUERY_CAPTURE76",profile,json.dumps(r),flush=True)
    # Check the data and sizes of the captured short profile queries.
    # Their transport origin remains unproven, so never label them 0076.
    for prefix in ("55022c00ff7e00f9","55020800ffa200fe","55020400ffa6005e"):
        for profile in range(0,121,8):
            r=trial(bytes.fromhex(prefix),profile,2115)
            print("AF_PROFILE_FRAME",prefix,profile,json.dumps(r),flush=True)
    print("AF_QUERY_BASELINES",json.dumps(results),flush=True)

def body(data,model,getter,delta,table,field,call,write,cpu,kind,bank,src,refs):
    from body_xrefs import BASE,instructions,dump
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    off=table-delta-BASE
    records={}
    for i in range(90):
        op,tx,rx=struct.unpack_from("<3H",data,off+i*48)
        parser=struct.unpack_from("<Q",data,off+i*48+32)[0]
        if op in dict(QUERIES):
            assert tx==dict(QUERIES)[op]
            records[op]=(rx,parser)
    assert set(records)==set(dict(QUERIES))
    # Resolve exact object IDs from the local parser call setup; explicitly
    # skip calls without adjacent immediate IDs, not guess dynamic objects.
    candidates={}
    for op in (0x70,0x74,0x76,0x57e,0x20,0x120):
        n,p=records[op]
        win=instructions(md,data,p,p+(0x800 if op==0x20 else 0x200))
        ids=[]
        for i,k in enumerate(win):
            if k.mnemonic=="bl" and k.op_str=="#"+hex(getter) and i:
                prev=win[i-1]
                if prev.mnemonic=="mov" and prev.op_str.startswith("w0, #"):
                    ids.append(int(prev.op_str.split("#")[1],0))
            if k.mnemonic=="ret":break
        candidates[op]=sorted(set(ids))
        print("AF_QUERY_BODY_OBJECTS",model,hex(op),n,hex(p),candidates[op],flush=True)
        dump(md,data,p,win[i].address+4,model+" AF query parser "+hex(op))
    # Run exact parser instructions on deterministic full-length synthetic
    # frames. Record byte-for-byte inactive-object changes and leave
    # active bank untouched. Zero frames are candidate stock data only
    # where actual adapter lengths/checksums are known to agree.
    for lens_kind in (1,2):
        write(kind,struct.pack("<I",lens_kind))
        for op,ids in candidates.items():
            n,p=records[op]
            if not ids:continue
            write(bank,struct.pack("<II",0,0))
            objects={i:call(getter,i) for i in ids}
            objects={i:a for i,a in objects.items() if a}
            if not objects:
                print("AF_QUERY_SKIP",model,lens_kind,hex(op),"null objects",flush=True);continue
            # 0x20/120 target object 12/13; require enough storage for
            # bounded parser windows and avoid clobbering neighboring objects.
            extent=0x100 if op in (0x20,0x120) else 0x20
            if any(abs(a-b)<extent for a in objects.values() for b in objects.values() if a!=b):
                print("AF_QUERY_SKIP",model,lens_kind,hex(op),"overlapping windows",flush=True);continue
            active={i:call(getter+0x39c,i) for i in objects}
            assert all(active[i]!=a for i,a in objects.items())
            before={i:bytes(cpu.mem_read(a,extent)) for i,a in active.items() if a}
            for a in objects.values():write(a,b"\xff"*extent)
            frame=bytearray([0x55])+bytearray((j%253)+1 for j in range(n-2))+bytearray(1)
            frame[-1]=-sum(frame[:-1])&255
            write(src,frame);call(p,src)
            changes={}
            for i,a in objects.items():
                after=bytes(cpu.mem_read(a,extent))
                changes[i]=[(j,x) for j,x in enumerate(after) if x!=255]
            assert all(bytes(cpu.mem_read(active[i],extent))==v for i,v in before.items())
            print("AF_QUERY_BODY_REPLAY",model,lens_kind,hex(op),json.dumps(changes),flush=True)
            # Field records for objects targeted in this transaction;
            # inspect directly adjacent field-getter call sites.
            rows=[]
            for j in range(900):
                mode,b1,o1,b2,o2,_,fn,arg,_=struct.unpack_from("<6IQ2I",data,field-delta-BASE+j*40)
                if mode<=2 and BASE<=fn<BASE+len(data) and fn%4==0 and (b1 in objects or b2 in objects):
                    rows.append(dict(id=j,mode=mode,b1=b1,o1=o1,b2=b2,o2=o2,decoder=hex(fn),arg=arg))
            ids_set={r["id"] for r in rows}
            print("AF_QUERY_FIELD_ROWS",model,lens_kind,hex(op),json.dumps(rows),flush=True)
            # No semantic inference from call presence alone.
            for site in refs(getter+0x14ec):
                win=instructions(md,data,site-4,site+4)
                if len(win)!=2 or win[1].mnemonic not in ("bl","b"):continue
                a=win[0]
                if a.mnemonic!="mov" or not a.op_str.startswith("w0, #"):continue
                id=int(a.op_str.split("#")[1],0)
                if id in ids_set:
                    print("AF_QUERY_FIELD_CONSUMER",model,hex(op),id,hex(site),flush=True)
                    dump(md,data,site-12,site+40,model+" query field "+str(id))
    write(kind,struct.pack("<I",1))
    write(bank,struct.pack("<II",0,0))
    print("AF_QUERY_BODY_COMPLETE",model,flush=True)
