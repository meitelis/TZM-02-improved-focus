"""Trace stock transport staging and bounds, not actual electrical transfers."""
import json
from test_v6_subset import Firmware,RAM
from test_recovery import raw
from thumb_subset import UC_HOOK_CODE
from adapter_fields import block

REF=RAM+0xac2
def inspect(stock,cal,header):
    # Thumb routine entry points verified in stock v1.3.0.
    # Descriptor table: 16-byte records, count +2, src +4, dst +8.
    def fixture():
        m=Firmware(stock,initial=2115,calibration=cal)
        calls=[]
        for addr in (0x5e88,0x5f34,0x73fc,0x740c,0x741c):
            def capture(c,a,s,d):calls.append((a,*c.r[:3]))
            m.cpu.hook_add(UC_HOOK_CODE,capture,begin=addr,end=addr)
        return m,calls
    for op,n,prefix in ((0x27e,16,"550608ff3f770300"),(0x37e,18,"550608100200004d15ff3f6d")):
        m,calls=fixture()
        for phase,frame in (("header",header(op,n)),("data",bytes(block(prefix,n)))):
            calls.clear()
            raw(m,frame)
            stages=[(tx,rx,count) for a,tx,rx,count in calls if a==0x5e88]
            assert stages
            for tx,rx,count in stages:
                assert 0<count<=316
                # These are observed buffer arguments, not a reconstruction
                # of the preceding receive descriptor on the physical bus.
                print("TRANSPORT_STAGE",hex(op),phase,hex(tx),hex(rx),count,
                      "reference_overlap",rx<REF+2 and rx+count>REF,flush=True)
            print("TRANSPORT_CALLS",hex(op),phase,json.dumps(calls),flush=True)
        calls.clear()
        m.refresh()
        report=m.send()
        assert len(report)==42
        assert any(a==0x5f34 and n==42 for a,ptr,n,_ in calls)
        assert not any(a==0x5e88 for a,*_ in calls)
        print("PERIODIC_PATH",hex(op),json.dumps(calls),"frame",report.hex(),flush=True)
    # Execute the real staging helper with a deliberately initialized
    # descriptor fixture. 8-bit beats, receive destination increment,
    # transmit source increment. These flags are test inputs, not evidence
    # of the stock hardware initialization state.
    m,calls=fixture()
    desc=RAM+0xca0
    rx=RAM+0x988;tx=RAM+0xac4
    for n in (6,8,16,18,42,314,316):
        m.put(desc,0x400,2)
        m.put(desc+16,0x800,2)
        m.call(0x73fc,1,rx)
        m.call(0x741c,1,n)
        m.call(0x740c,0,tx)
        m.call(0x741c,0,n)
        assert m.get(desc+2,2)==n and m.get(desc+18,2)==n
        assert m.get(desc+4,4)==tx+n
        assert m.get(desc+24,4)==rx+n
        print("DESCRIPTOR_FIXTURE",n,hex(rx+n),hex(tx+n),"reference_overlap",
              rx<REF+2 and rx+n>REF,flush=True)
    print("TRANSPORT_PATH_PASS",flush=True)
