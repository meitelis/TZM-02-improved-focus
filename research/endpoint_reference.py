"""Bounded stock endpoint-reference investigation.

Dictionary inputs are extracted from two independently decoded EXPEED 7
images, not claimed to be a complete table or an actual startup sequence.
All replay inputs are synthetic unless explicitly marked captured prefixes.
No hardware I/O; no firmware writes.
"""
import json
import struct
from pathlib import Path
from test_v6_subset import Firmware,RAM,TARGET
from test_recovery import raw
from thumb_subset import UC_HOOK_CODE
from adapter_fields import block

REF=RAM+0xac2
RX=RAM+0x988
BASE=0x5000
SEED=0x9804

def fixture(stock,cal,reference=0,position=2115):
    m=Firmware(stock,initial=position,calibration=cal)
    # This initialization is a fixture input, not an observed device write.
    initial=m.get(REF,2)
    m.put(REF,reference,2)
    events=[]
    stages=[]
    rd,wr=m.cpu._rd,m.cpu._wr
    def read(a,n):
        v=rd(a,n)
        if a<REF+2 and a+n>REF:
            events.append(("R",m.cpu.r[15],a,n,v))
        return v
    def write(a,n,v):
        if a<REF+2 and a+n>REF:
            events.append(("W",m.cpu.r[15],a,n,v&((1<<(8*n))-1)))
        wr(a,n,v)
    m.cpu._rd,m.cpu._wr=read,write
    def stage(c,a,s,d):
        stages.append(tuple(c.r[:3]))
    m.cpu.hook_add(UC_HOOK_CODE,stage,begin=0x5e88,end=0x5e88)
    return m,events,stages,initial

def phase(m,events,stages,frame):
    events.clear();stages.clear()
    # raw() writes the supplied frame directly to RX as a modeled DMA
    # delivery. Refuse stimuli that could directly overwrite the reference.
    assert max(20,len(frame))<=REF-RX
    before=m.get(REF,2)
    error=None
    try:
        raw(m,frame)
    except AssertionError as e:
        error=str(e)
    after=m.get(REF,2)
    reads=[e for e in events if e[0]=="R"]
    writes=[e for e in events if e[0]=="W"]
    overlap=[(tx,rx,n) for tx,rx,n in stages if n and rx<REF+2 and rx+n>REF]
    if before!=after:
        assert writes,(before,after,events)
    return dict(before=before,after=after,reads=reads,writes=writes,
                stages=list(stages),overlap=overlap,error=error)

def literal_candidates(stock):
    # Scan all aligned 16-bit halfwords in the code region for Thumb
    # PC-relative literal loads. This intentionally includes possible
    # data-as-code candidates; it does not recover indirect address flows.
    exact=[]
    near=[]
    for pc in range(BASE,SEED-2,2):
        ins=struct.unpack_from("<H",stock,pc-BASE)[0]
        if ins&0xf800!=0x4800:continue
        ptr=((pc+4)&~3)+(ins&255)*4
        if not BASE<=ptr<=BASE+len(stock)-4:continue
        value=struct.unpack_from("<I",stock,ptr-BASE)[0]
        if value==REF:exact.append((hex(pc),hex(ptr),hex(value)))
        elif RX<=value<=REF+32:near.append((hex(pc),hex(ptr),hex(value)))
    print("ENDPOINT_LITERAL_CANDIDATES",json.dumps(dict(exact=exact,near=near)),flush=True)
    # Previously executed stock instruction at 0x545c must be in code;
    # the exact literal pointer is independently checked here.
    assert any(ptr=="0x54b0" for _,ptr,_ in exact),exact

def inspect(stock,cal,header):
    literal_candidates(stock)
    rows=json.loads(Path(__file__).with_name("endpoint_dictionary.json").read_text())
    assert len(rows)==164
    stats=dict(headers=0,data=0,errors=0,reads=0,writes=0,overlap=0,
               skipped_large_data=0,skipped_nonmatching_stage=0)
    def emit(group,index,op,cls,reference,label,result):
        stats["headers" if label=="header" else "data"]+=1
        stats["errors"]+=result["error"] is not None
        stats["reads"]+=bool(result["reads"])
        stats["writes"]+=bool(result["writes"])
        stats["overlap"]+=bool(result["overlap"])
        if result["error"] or result["reads"] or result["writes"] or result["overlap"]:
            print("ENDPOINT_ACCESS",group,index,hex(op),cls,reference,label,
                  json.dumps(result),flush=True)
    for group,index,op,tx,rx,two_phase in rows:
        assert tx>=2 and tx%2==0 and rx>=2 and rx%2==0
        for cls in (1,2):
            # Two different initial reference values expose reads and
            # writes that a zero-only fixture could conceal.
            for reference in (0,0x1357):
                m,events,stages,initial=fixture(stock,cal,reference)
                h=bytearray(header(op,tx));h[2]=cls;h[-1]=-sum(h[:-1])&255
                result=phase(m,events,stages,h)
                emit(group,index,op,cls,reference,"header",result)
                if result["error"] or not two_phase:continue
                if tx>REF-RX:
                    stats["skipped_large_data"]+=1;continue
                if not any(dst==RX and count==tx for _,dst,count in result["stages"]):
                    stats["skipped_nonmatching_stage"]+=1;continue
                # Only continue on a matching staged receive length, not
                # proof of phase interpretation. The synthetic flags are
                # taken from the captured movement prefix.
                p=bytearray(tx)
                p[0]=0x55
                if tx>=4:p[1:3]=b"\x06\x08"
                p[-1]=-sum(p[:-1])&255
                result=phase(m,events,stages,p)
                emit(group,index,op,cls,reference,"data",result)
    assert stats["headers"]==len(rows)*4
    print("ENDPOINT_ACCESS_SUMMARY",json.dumps(stats),flush=True)

    # Repeated endpoint requests after measured arrival and explicit stop.
    # Compare against a precise command from the retained real prefix.
    # No inferred motor trajectory or optical sharpness.
    for ref,expected,end in ((0,6528,6528),(833,128,128)):
        m,events,stages,initial=fixture(stock,cal,ref)
        p=block("550608100200004d15ff3f6d",18)
        for label in ("first","at_endpoint","after_stop"):
            h=phase(m,events,stages,header(0x37e,18))
            assert not h["error"]
            r=phase(m,events,stages,p)
            assert not r["error"] and m.get(TARGET,2)==expected
            assert m.get(REF,2)==ref and not r["writes"] and r["reads"]
            print("ENDPOINT_REPEAT",ref,label,m.get(TARGET,2),json.dumps(r),flush=True)
            if label=="first":
                m.at(end);m.refresh()
            elif label=="at_endpoint":
                m.call(0x8a94);m.motor_off()
        phase(m,events,stages,header(0x27e,16))
        r=phase(m,events,stages,block("550608ff3f770300",16))
        assert not r["error"] and m.get(TARGET,2)==3548 and not r["writes"]
        assert m.get(REF,2)==ref
        print("ENDPOINT_PRECISE_RECOVERY",ref,m.get(TARGET,2),json.dumps(r),flush=True)
    print("ENDPOINT_REFERENCE_REPLAY_COMPLETE",flush=True)
