"""Compare real instruction execution with pinned logging-enabled Early 2.0."""
import json,sys,random
from pathlib import Path
from build_clean import ROOT,START,FOCAL_ADDRESS,apply,dock,firmware,LITERALS,CALLS
def qualify(specimens,reference,manifest):
    backup=specimens/"TZM02-backup-20261126-165713"
    stock=specimens/"TZM-02-VER-1-3-0.bin"
    _,images=firmware.images(backup,stock)
    spec=json.loads(manifest.read_text())
    clean=apply(images["stock"],spec)
    custom=apply(images["stock"],spec,True)
    assert dock.digest(clean)==spec["image_sha256"]
    assert dock.digest(custom)==spec["custom_sha256"]
    assert clean[:FOCAL_ADDRESS-dock.APP]==custom[:FOCAL_ADDRESS-dock.APP]
    assert clean[FOCAL_ADDRESS-dock.APP+4:]==custom[FOCAL_ADDRESS-dock.APP+4:]
    sys.path.insert(0,str(ROOT/"early2"))
    from build_candidate import apply as old_apply
    old_spec=json.loads((ROOT/"release/early2.json").read_text())
    old=old_apply(images,old_spec)
    assert dock.digest(old)==old_spec["image_sha256"]
    # No logger hooks or remnants in the new image. Only the exact declared
    # replacement ranges may differ from verified factory bytes.
    allowed=[(a,a+4) for a in (*LITERALS,*CALLS,0x61a8)]
    allowed.append((START,START+len(bytes.fromhex(spec["code"]))))
    for i,(a,b) in enumerate(zip(images["stock"],clean),dock.APP):
        assert a==b or any(lo<=i<hi for lo,hi in allowed),hex(i)
    for addr in (0x5da8,0x55d4,0x58c4,0x5bf4):
        assert clean[addr-dock.APP:addr-dock.APP+4]==images["stock"][addr-dock.APP:addr-dock.APP+4]
    assert clean[dock.ROW_END-dock.APP:]==images["stock"][dock.ROW_END-dock.APP:]
    sys.path.insert(0,str(reference.resolve()/"trace"))
    from test_marker import Model,STACK,RETURN,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC
    from test_v6_subset import RAM,TARGET,REFERENCE,ENABLED,LATCH,PENDING
    from isolate_retry import state
    from test_recovery import raw,tap,MODE18,EXTEND
    cal=(backup/"calibration.bin").read_bytes()
    class Device(Model):
        def __init__(self,img,pos=800):
            super().__init__(img,initial=pos,calibration=cal)
            self.cpu.mem_map(0x14000,0xc000)
            self.cpu.mem_write(0x14000,b"\xff"*0xc000)
            self.exact_mode()
        def service(self):
            self.cpu.reg_write(UC_ARM_REG_SP,STACK);self.cpu.reg_write(UC_ARM_REG_LR,RETURN|1)
            self.cpu.emu_start(self.get(0x8904,4),RETURN,count=100000)
            assert self.cpu.reg_read(UC_ARM_REG_PC)==RETURN and self.cpu.reg_read(UC_ARM_REG_SP)==STACK
        def tick(self):
            phase=self.get(RAM+0x82e,2)
            for delta in (95,100):
                self.put(RAM+0x82e,(phase+delta-1)%2000,2)
                self.call(0x5148);self.call(0x5cf8)
            self.service()
    comparisons=0;counts=[]
    def pair(pos=800):
        a,b=Device(old,pos),Device(clean,pos)
        replies=[tap(x) for x in (a,b)]
        def step(action,label=""):
            nonlocal comparisons
            before=[x.cpu.instructions for x in (a,b)]
            for m in (a,b):action(m)
            assert state(a)==state(b),("state divergence",comparisons,label)
            assert replies[0]==replies[1],("wire divergence",comparisons,label)
            assert not b.ops and b.cpu.mem_read(0x14000,0x8000)==b"\xff"*0x8000
            counts.append(tuple(x.cpu.instructions-n for x,n in zip((a,b),before)))
            comparisons+=1
        return a,b,step
    for start,after,coast in ((800,1204,1210),(1600,1196,1190)):
        a,b,step=pair(start)
        step(lambda m:m.tick(),"warm")
        step(lambda m:m.command(1200),"command")
        step(lambda m:m.tick(),"drive")
        step(lambda m:m.at(after),"cross position")
        step(lambda m:m.refresh(),"cross shutdown")
        assert not b.get(LATCH) and not b.get(ENABLED)
        step(lambda m:m.at(coast),"coast")
        step(lambda m:m.refresh(),"not settled")
        assert not b.get(LATCH)
        step(lambda m:m.refresh(),"settled")
        assert b.get(LATCH)
        step(lambda m:m.send(),"report")
    for first,reverse in ((1200,400),(400,1200)):
        a,b,step=pair()
        step(lambda m:m.tick())
        step(lambda m:m.command(first))
        for _ in range(40):step(lambda m:m.tick(),"active")
        step(lambda m:m.command(reverse),"reversal")
        step(lambda m:m.tick())
        step(lambda m:m.put(REFERENCE,10000,2))
        step(lambda m:m.invalid())
        step(lambda m:m.refresh(),"invalid")
        step(lambda m:m.command(first),"reject invalid")
        step(lambda m:m.at(0),"valid zero")
        step(lambda m:m.refresh())
        step(lambda m:m.command(400),"recover")
        step(lambda m:m.tick())
        a,b,step=pair()
        step(lambda m:m.tick())
        step(lambda m:m.command(first))
        for _ in range(51):
            step(lambda m:m.command(first),"stall retry")
            step(lambda m:m.tick(),"stall service")
        assert not b.get(ENABLED) and not b.get(PENDING)
        step(lambda m:m.command(reverse),"restart")
        step(lambda m:m.tick())
    a,b,step=pair(2115)
    step(lambda m:raw(m,MODE18),"captured mode")
    step(lambda m:raw(m,EXTEND),"captured search")
    assert b.get(TARGET,2)==6528
    for pos in (2300,2920,3686,4516,5816,6315,6653):
        step(lambda m:m.at(pos))
        step(lambda m:m.refresh())
        step(lambda m:m.tick())
    step(lambda m:m.put(RAM+0x834,1),"save-needed")
    # Old logger can flush in quiet; NVM is excluded from motor parity,
    # and old logger uses a different memory region from calibration.
    for _ in range(52):step(lambda m:m.packet(0x5101),"parking")
    # Bounded deterministic mixed-command coverage.
    a,b,step=pair()
    rng=random.Random(9217)
    for _ in range(120):
        target=rng.choice((128,400,804,1200,3200,6528))
        pos=rng.choice((128,400,800,804,1196,1204,3200,6528))
        step(lambda m:m.command(target))
        step(lambda m:m.at(pos))
        step(lambda m:m.refresh())
        step(lambda m:m.tick())
    # Compare profile routine in all selectors, both alternate mode seeds.
    # Only the four stock focal-code bytes may differ for selector 24.
    focal_offsets={0x15,0x19,0x1a,0x2f}
    for alternate in (0,1):
        for profile in range(256):
            a,b,c=(Device(img) for img in (images["stock"],clean,custom))
            for m in (a,b,c):
                m.put(RAM+0x773,alternate)
                m.call(0x51c4,profile)
            x,y,z=(bytes(m.cpu.mem_read(RAM,0x80)) for m in (a,b,c))
            assert x==y,(alternate,profile)
            if profile==24:
                assert all(z[i]==85 and x[i]==94 for i in focal_offsets)
                assert all(x[i]==z[i] for i in range(len(x)) if i not in focal_offsets)
            else:assert x==z,(alternate,profile)
    a=Device(images["stock"])
    assert a.call(0x5fd8,570)==a.call(0x5fd8,580)==85
    print("PASS all 512 profile/alternate pairs; 570 and 580 encode 85; only four focal fields change")
    before=sum(x for x,_ in counts);after=sum(y for _,y in counts)
    print("CLEAN_PARITY",comparisons,"comparisons; modeled instruction totals",before,after)
    print("CLEAN_CODE_BYTES",len(bytes.fromhex(old_spec["code"]))+len(firmware.RETRY)+len(firmware.TIMEOUT)+len(firmware.IDLE),len(bytes.fromhex(spec["code"])))
if __name__=="__main__":qualify(*(Path(x).resolve() for x in sys.argv[1:]))
