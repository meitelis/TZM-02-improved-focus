"""Experimental Stock Plus v2. Read-only unless explicit --install or --restore."""
import contextlib
import io
from pathlib import Path
import sys
import install_stock_plus as v1

NAME = 'stock-plus v2'
HOOK = 0x549e
EXT = 0xf9c0
PAYLOAD = bytes.fromhex('f0b581b007460d4ce07f00280ed10c4b187800280ad0e568e6880a4b98470a49884203d9e560e68001b0f0bd384601b0f0bc08bc9e46054b1847c046480700202c08002041f9000010270000498a0000')
BRANCH = bytes.fromhex('0af08ffa')

def images(backup, stock):
    prefix, app, known = v1.images(backup, stock)
    original = known['stock-plus v1']
    if v1.digest(original) != 'a98fc191658371fc80f5d17047e40a9da1ec6610393b10988d633e4fa22f218c':
        raise ValueError('unexpected v1 baseline')
    if v1.digest(PAYLOAD) != '03b6b88a9cafe0bf5da96ade304e6204cdde4386debcfb08f3c6c43da48200ed':
        raise ValueError('payload mismatch')
    if v1.relocated.bl_target(BRANCH, HOOK) != EXT:
        raise ValueError('branch mismatch')
    h,e=HOOK-v1.r.APP,EXT-v1.r.APP
    if original[h:h+4]!=bytes.fromhex('074b9847') or original[e:e+len(PAYLOAD)]!=b'\xff'*len(PAYLOAD):
        raise ValueError('unexpected original instruction or extension')
    out=bytearray(original)
    out[h:h+4]=BRANCH
    out[e:e+len(PAYLOAD)]=PAYLOAD
    known[NAME]=bytes(out)
    return prefix,app,known

def self_test(backup, stock_path, prefix, app, known):
    from isolate_retry import Firmware, RAM, SAMPLE, REFERENCE, state
    from test_v6_subset import TARGET, PENDING, ENABLED, LATCH
    from thumb_subset import UC_HOOK_CODE
    from test_relocated_install import Dock, reject
    cal=(backup/'calibration.bin').read_bytes()
    prior,candidate=known['stock-plus v1'],known[NAME]
    def fresh(image):
        m=Firmware(image,initial=800,calibration=cal)
        m.exact_mode()
        for _ in range(3):m.tick()
        m.motor_off()
        return m
    def normalized(m):
        s=state(m)
        return s[:4]+s[5:]
    # Actual encoder moves across the requested target while cache remains
    # at old position. Stock incorrectly selects its old direction.
    for initial,actual,target in ((800,1600,1200),(1600,800,1200)):
        a,b,c=[fresh(i) for i in (prior,candidate,prior)]
        for m in (a,b,c):
            m.at(initial);m.refresh()
            for _ in range(3):m.tick()
            m.motor_off()
            m.at(actual)
        c.refresh()
        a.command(target)
        b.command(target)
        c.command(target)
        assert b.get(SAMPLE,4)==actual
        assert a.get(RAM+0x764)!=b.get(RAM+0x764)==c.get(RAM+0x764)
        assert b.get(TARGET,2)==c.get(TARGET,2)==target
        for m in (a,b,c):m.refresh()
        assert a.get(LATCH)==1 and b.get(LATCH)==c.get(LATCH)==0
        for m in (a,b,c):m.tick()
        assert b.get(ENABLED)==c.get(ENABLED)==1 and not a.get(ENABLED)
        assert normalized(b)==normalized(c)
        print('PASS stale idle position',initial,'actual',actual,'target',target,'correct direction',b.get(RAM+0x764),'premature stop avoided',flush=True)
    # Valid, ordinary focus request and active retargets: identical state
    # apart from the one deliberate extra encoder read when starting idle.
    a,b=[fresh(i) for i in (prior,candidate)]
    for m in (a,b):m.command(1200)
    assert normalized(a)==normalized(b) and b.samples==a.samples+1
    for target in (1000,1200,400,804,1000):
        for m in (a,b):m.command(target);m.tick()
        assert normalized(a)==normalized(b) and b.samples==a.samples+1
    print('PASS normal idle start and active retargets preserve existing behaviour',flush=True)
    # Non-exact requests, closed report gate and actual parking command.
    for selector in (0,3,6):
        a,b=[fresh(i) for i in (prior,candidate)]
        for m in (a,b):m.packet(0x7e01,selector=selector);m.command(1200)
        assert state(a)==state(b)
    a,b=[fresh(i) for i in (prior,candidate)]
    for m in (a,b):m.put(RAM+0x82c,0);m.command(1200)
    assert state(a)==state(b)
    a,b=[fresh(i) for i in (prior,candidate)]
    for _ in range(52):
        for m in (a,b):m.packet(0x5101)
        assert state(a)==state(b)
    print('PASS alternate modes, closed gate and 52 parking handshake commands unchanged',flush=True)
    # A bad encoder result must not initiate an idle focus movement.
    b=fresh(candidate)
    b.put(REFERENCE,10000,2);b.at(800);b.refresh()
    old=(b.get(TARGET,2),b.get(SAMPLE,4),b.get(RAM+0x74e,2))
    b.raw=8190<<2;b.sensor_index=15
    n=b.samples;b.command(1200)
    assert b.samples==n+2 and not b.get(ENABLED)
    assert (b.get(TARGET,2),b.get(SAMPLE,4),b.get(RAM+0x74e,2))==old
    b.at(800);b.command(1200);assert b.get(ENABLED) and b.get(TARGET,2)==1200
    print('PASS persistent invalid idle sample blocks movement; valid retry accepted',flush=True)
    # Verify a transient invalid sample is recovered without publishing zero.
    b=fresh(candidate)
    b.put(REFERENCE,10000,2);b.at(800);b.refresh()
    reads=iter((8190,11600));calls=[]
    def feed(cpu,addr,size,data):
        value=next(reads);calls.append(value);b.raw=value<<2;b.sensor_index=15
    b.cpu.hook_add(UC_HOOK_CODE,feed,begin=0x8d18,end=0x8d18)
    b.command(1200)
    assert calls==[8190,11600] and b.get(SAMPLE,4)==1600 and b.get(RAM+0x764)==2 and b.get(ENABLED)
    print('PASS transient invalid idle sample retried and correct direction selected',flush=True)
    # Full byte-exact programming and rollback against every supported image.
    original=known['stock']
    for name,initial in known.items():
        d=Dock(prefix,initial)
        with contextlib.redirect_stdout(io.StringIO()):
            for source,target in ((initial,candidate),(candidate,original)):
                n=d.writes
                assert v1.detect(d,known)[1]==source
                v1.transport.preflight(d,prefix,source,original)
                assert d.writes==n
                if source!=target:
                    v1.transport.program(d,prefix,target)
                    assert d.writes-n==701
                    d.writing=False;d.pointer=0
                v1.transport.verify(d,prefix,target)
            assert bytes(d.flash)==prefix+original
            for addr in (0x403f,0x4100,HOOK,0x5cc8,0x5db4,0xa480,EXT,0x13fff):
                d.flash[addr]^=1;n=d.writes
                reject(lambda:v1.transport.preflight(d,prefix,v1.detect(d,known)[1],original))
                assert d.writes==n;d.flash[addr]^=1
        print('PASS',name,'->',NAME,'-> stock; 8 corruption refusals',flush=True)
    print('PASS candidate SHA256:',v1.digest(candidate),flush=True)

if __name__=='__main__':
    v1.main(images,self_test,NAME,'INSTALL STOCK PLUS V2')
