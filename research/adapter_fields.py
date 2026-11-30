"""Watch actual stock Thumb reads/writes of endpoint reference and report.

The strict interpreter executes the stock CPU instructions but not DMA or
electrical signaling. All full-length frames with missing suffixes are
synthetic; captured prefixes are labelled as such.
"""
import json
from test_v6_subset import Firmware,RAM,SAMPLE,TARGET,PENDING,ENABLED,LATCH
from test_recovery import raw,tap

REF=RAM+0xac2
def fixture(stock,cal,position=2115):
    m=Firmware(stock,initial=position,calibration=cal)
    replies=tap(m)
    events=[]
    rd,wr=m.cpu._rd,m.cpu._wr
    def read(a,n):
        v=rd(a,n)
        if a<REF+2 and a+n>REF:events.append(("R",hex(m.cpu.r[15]),hex(a),n,v))
        return v
    def write(a,n,v):
        if a<REF+2 and a+n>REF:events.append(("W",hex(m.cpu.r[15]),hex(a),n,v&((1<<(8*n))-1)))
        wr(a,n,v)
    m.cpu._rd,m.cpu._wr=read,write
    return m,replies,events

def block(prefix,n):
    p=bytearray(bytes.fromhex(prefix).ljust(n,b"\0"))
    p[-1]=-sum(p[:-1])&255
    return p

def investigate(stock,cal,header):
    # Actual wire flag positions proven by Nikon builder replay.
    for op,n,prefix in ((0x27e,16,"550608ff3f770300"),(0x37e,18,"550608100200004d15ff3f6d")):
        changes=[None]+[(1,i) for i in range(4)]+[(2,i) for i in (0,2,3,4,5)]
        for change in changes:
            m,replies,events=fixture(stock,cal)
            p=block(prefix,n)
            if change:p[change[0]]^=1<<change[1]
            p[-1]=-sum(p[:-1])&255
            raw(m,header(op,n))
            before=m.get(REF,2)
            events.clear();replies.clear()
            try:
                raw(m,bytes(p))
            except AssertionError as e:
                print("FLAG_UNMODELED",hex(op),change,str(e),flush=True)
                if change is None:raise
                continue
            result=dict(op=hex(op),change=change,flags=p[1:3].hex(),target=m.get(TARGET,2),
                        pending=m.get(PENDING),ref_before=before,ref_after=m.get(REF,2),
                        accesses=events,reply=[x.hex() for x in replies])
            print("FLAG_TRACE",json.dumps(result),flush=True)
            if change is None:
                assert result["target"]==(3548 if op==0x27e else 6528)
                assert result["ref_before"]==result["ref_after"]==0
                assert not any(e[0]=="W" for e in events)
                if op==0x37e:assert any(e[0]=="R" for e in events)
    # Model measured motor positions and the actual report path, including
    # crossing/stop, without inferring the camera received these frames.
    m,replies,events=fixture(stock,cal)
    raw(m,header(0x37e,18))
    raw(m,bytes(block("550608100200004d15ff3f6d",18)))
    reports=[]
    for pos in (2115,4000,6528,6653,6836):
        m.at(pos);m.refresh()
        frame=m.send()
        assert len(frame)==42 and int.from_bytes(frame[2:4],"little")==pos//4
        reports.append(dict(pos=pos,quarter=pos//4,target=m.get(TARGET,2),
                            pending=m.get(PENDING),enabled=m.get(ENABLED),latch=m.get(LATCH),
                            payload=frame[2:41].hex(),ref=m.get(REF,2)))
    print("REPORT_TRAJECTORY",json.dumps(reports),flush=True)
    # Same position, same periodic payload despite explicit motor shutdown.
    before=m.send()
    m.call(0x8a94)
    after=m.send()
    assert before[2:41]==after[2:41]
    print("REPORT_STOP_PARITY",before.hex(),after.hex(),"ref_accesses",json.dumps(events),flush=True)
