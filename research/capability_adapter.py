"""Inventory stock identification replies and metadata dependencies.

Staging only; no physical startup or SPI is emulated. Unsupported execution
paths are reported as such, never silently replaced by successful responses.
"""
import json
from test_v6_subset import Firmware,RAM
from test_recovery import raw,tap
from thumb_subset import UC_HOOK_CODE

def inspect(stock,cal,header):
    # The body dictionary and Z6 III research identify startup 10/11/12.
    # Include adjacent query commands, including the 258-byte 20 record.
    requests=[(0x10,28),(0x11,74),(0x12,66),(0x13,14),(0x15,6),(0x16,4),
              (0x1f,4),(0x20,258),(0x120,24),(0x220,6),(0x25,6),(0x26,6)]
    def query(op,n,profile=None,limits=None):
        m=Firmware(stock,initial=2115,calibration=cal)
        if profile is not None:m.call(0x51c4,profile)
        if limits is not None:
            m.put(RAM+0x740,limits[1],2);m.put(RAM+0x742,limits[0],2)
        replies=tap(m)
        try:
            raw(m,header(op,n))
        except AssertionError as e:
            return dict(error=str(e),staged=[x.hex() for x in replies])
        return dict(staged=[x.hex() for x in replies])
    expected={0x10:"5505000003300101008000000000feffffff0024831d4900000000e9",
              0x11:"554d6f756e7420416461707465722046545a00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000004e494b4f4e00000024"}
    for op,n in requests:
        r=query(op,n)
        print("IDENT_REPLY",hex(op),n,json.dumps(r),flush=True)
        if op in expected:assert r==dict(staged=[expected[op]])
        for profile in (0,8,56,120):
            alt=query(op,n,profile)
            if alt!=r:print("IDENT_PROFILE",hex(op),profile,json.dumps(alt),flush=True)
        if op in (0x10,0x11,0x12,0x20):
            for limits in ((32,1400),(64,1632)):
                alt=query(op,n,limits=limits)
                if alt!=r:print("IDENT_LIMIT",hex(op),limits,json.dumps(alt),flush=True)
    # Locate profile-dependent bytes in the original .data seed.
    m=Firmware(stock,initial=2115,calibration=cal)
    for profile in range(0,121,8):
        m.call(0x51c4,profile)
        print("PROFILE_BYTES",profile,bytes(m.cpu.mem_read(RAM,0x50)).hex(),flush=True)
    # Query the short command prefixes from the real capture (not assumed
    # to be full header transactions). Vary profile in identical fixtures.
    for prefix in ("55022c00ff7e00f9","55020400ffa6005e","55020800ffa200fe","550300a8"):
        for profile in (0,56,96,120):
            m=Firmware(stock,initial=2115,calibration=cal)
            m.call(0x51c4,profile)
            replies=tap(m)
            try:
                raw(m,bytes.fromhex(prefix))
                print("PROFILE_QUERY",prefix,profile,[x.hex() for x in replies],flush=True)
            except AssertionError as e:
                print("PROFILE_QUERY_UNMODELED",prefix,profile,str(e),flush=True)
    # Reproduce the 0x20-family length discrepancy without conflating
    # body dictionary lengths, header length words or actual bus clocks.
    for command in (0x20,0x120,0x220):
        for length in (6,24,258):
            for cls in (1,2):
                m=Firmware(stock,initial=2115,calibration=cal)
                # The historical Thumb subset may use a single hook per
                # address. Do not install tap() and overwrite its hooks.
                calls=[]
                staged=[]
                pending=[]
                def capture(c,a,s,d):
                    args=tuple(c.r[:3])
                    calls.append((a,*args))
                    if a==0x5e88:
                        pending.append(args[2])
                    elif a==0x740c and args[0]==0 and pending:
                        n=pending.pop(0)
                        frame=bytes(c.mem_read(args[1],n))
                        assert len(frame)==n and sum(frame)%256==0
                        staged.append(frame)
                for addr in (0x5e88,0x73fc,0x740c,0x741c):
                    m.cpu.hook_add(UC_HOOK_CODE,capture,begin=addr,end=addr)
                h=bytearray(header(command,length))
                h[2]=cls
                h[-1]=-sum(h[:-1])&255
                error=None
                try:raw(m,h)
                except AssertionError as e:error=str(e)
                counts=[x[3] for x in calls if x[0]==0x5e88]
                actual=[len(x) for x in staged]
                assert not pending and counts==actual==[258 if cls==1 else 8],(command,length,cls,counts,actual)
                print("IDENT_LENGTH_MATRIX",hex(command),length,cls,
                      "staging_counts",counts,"reply_lengths",actual,
                      "error",error,"calls",json.dumps(calls),flush=True)
    print("IDENT_INVENTORY_COMPLETE",flush=True)
