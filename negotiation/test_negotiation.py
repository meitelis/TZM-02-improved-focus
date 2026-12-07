"""Verify byte-exact staging, motor-state parity and guarded journal writes."""
import json,struct,sys
from pathlib import Path
from build_negotiation import ROOT,START as CODE_START,LITERALS,CALLS,apply,dock,firmware,clean
from journal_negotiation import START,SIZE,decode
def header(op,n,seq=0):
    b=bytearray([0x55,seq,1])+bytearray(struct.pack("<HH",op,(n-2)//2))
    b.append(-sum(b)&255);return bytes(b)
def run(specimens,reference,manifest):
    backup=specimens/"TZM02-backup-20261126-165713"
    _,images=firmware.images(backup,specimens/"TZM-02-VER-1-3-0.bin")
    spec=json.loads(manifest.read_text())
    candidate=apply(images["stock"],spec)
    assert dock.digest(candidate)==spec["image_sha256"]
    base=clean.apply(images["stock"],json.loads((ROOT/"release/early2-clean.json").read_text()),True)
    allowed=[(a,a+4) for a in (*LITERALS,*CALLS,0x61a8,clean.FOCAL_ADDRESS)]
    allowed.append((CODE_START,CODE_START+len(bytes.fromhex(spec["code"]))))
    for addr,(a,b) in enumerate(zip(images["stock"],candidate),dock.APP):
        assert a==b or any(lo<=addr<hi for lo,hi in allowed),hex(addr)
    sys.path.insert(0,str(reference.resolve()/"trace"))
    from test_marker import Model,STACK,RETURN,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC,UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3
    from test_v6_subset import RAM,TARGET,ENABLED,PENDING,LATCH
    from isolate_retry import state
    from test_recovery import raw,tap,MODE18,EXTEND
    cal=(backup/"calibration.bin").read_bytes()
    class Device(Model):
        def __init__(self,img,pos=2115):
            super().__init__(img,initial=pos,calibration=cal)
            self.cpu.mem_map(START,0xc000)
            self.cpu.mem_write(START,b"\xff"*0xc000)
            # The stock NVM HAL clears STATUS error bits with write-one-to-clear.
            # The generic Thumb RAM model otherwise incorrectly sets them.
            original_write=self.cpu._wr
            def write(addr,n,value):
                if addr==0x41004018 and n==2:
                    value=self.cpu._rd(addr,2)&~(value&0xffff)
                return original_write(addr,n,value)
            self.cpu._wr=write
            self.exact_mode()
        def service(self):
            self.cpu.reg_write(UC_ARM_REG_SP,STACK);self.cpu.reg_write(UC_ARM_REG_LR,RETURN|1)
            self.cpu.emu_start(self.get(0x8904,4),RETURN,count=100000)
            assert self.cpu.reg_read(UC_ARM_REG_PC)==RETURN and self.cpu.reg_read(UC_ARM_REG_SP)==STACK
        def quiet(self,calls=12):
            for addr in (0x82c,0x878,0x879,0x87a):self.put(RAM+addr,0)
            for _ in range(calls):self.service()
        def tick(self):
            phase=self.get(RAM+0x82e,2)
            for delta in (95,100):
                self.put(RAM+0x82e,(phase+delta-1)%2000,2)
                self.call(0x5148);self.call(0x5cf8)
            self.service()
        def peripheral_boundary(self,cpu,address,size,data):
            if address==0x6850 and START<=cpu.reg_read(UC_ARM_REG_R1)<START+SIZE:return
            return super().peripheral_boundary(cpu,address,size,data)
        def nvm(self,cpu,address,size,data):
            dest=cpu.reg_read(UC_ARM_REG_R1);src=cpu.reg_read(UC_ARM_REG_R2)
            assert cpu.reg_read(UC_ARM_REG_R0)==0x41004000
            assert not any(self.get(a) for a in (ENABLED,PENDING,RAM+0x82c,RAM+0x878,RAM+0x879,RAM+0x87a))
            assert START<=dest<START+SIZE
            if address==0x757c:
                assert dest%256==0 and src==2;cpu.mem_write(dest,b"\xff"*256)
            else:
                assert dest%64==0 and cpu.reg_read(UC_ARM_REG_R3)==64
                cpu.mem_write(dest,bytes(cpu.mem_read(src,64)))
            self.ops.append(dest);cpu.reg_write(UC_ARM_REG_R0,0)
            cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
        def journal(self):return bytes(self.cpu.mem_read(START,SIZE))
    a,b=Device(base),Device(candidate)
    ra,rb=tap(a),tap(b)
    def both(action):
        for m in (a,b):action(m)
        assert state(a)==state(b)
        assert ra==rb
    frames=[header(op,n) for op,n in ((0x10,28),(0x74,8),(0x76,12),(0x20,258),(0x15,6))]
    expected=[]
    for frame in frames:
        before=len(rb)
        both(lambda m:raw(m,frame))
        replies=rb[before:]
        assert replies,frame.hex()
        expected.append(replies[0])
    # Startup duplicate suppression. Preserve observed bytes, not invented replies.
    both(lambda m:raw(m,frames[0]))
    assert not b.ops
    for m in (a,b):m.call(0x8a94);m.quiet()
    row,=decode(b.journal())
    assert row["status"]=="negotiation" and not row["omitted"] and len(row["events"])==5,row
    for e,frame,reply in zip(row["events"],frames,expected):
        assert e["rx_snapshot"]==frame.hex(),e
        assert e["staged_length"]==len(reply) and e["staged_prefix"]==reply[:14].hex(),(e,reply.hex())
    assert row["events"][0]["staged_prefix"][18:20]=="80"
    assert b.ops==[START,START,START+64,START+128,START+192]
    assert b.get(RAM+0x1104,2)==1 and b.get(RAM+0x110a)==0, ("first commit failed", b.get(0x41004018,2), bytes(b.cpu.mem_read(RAM+0x1104,9)).hex())
    print("PASS actual stock startup staging parity and persistent prefix/length/flag capture")
    # Keep real captured mode and endpoint request prefixes. These are not a full
    # wire transcript. Clean and logged code must agree on motion and replies.
    # quiet() explicitly closes the model's communication gate; emulate a
    # fresh powered AF session before replaying another receive sequence.
    for m in (a,b):
        m.put(RAM+0x82c,1)
        m.exact_mode()
    both(lambda m:raw(m,MODE18));both(lambda m:raw(m,EXTEND))
    assert b.get(RAM+0x1010,2)>=2,("missing pending motion records",b.get(RAM+0x1010,2),
                                  bytes(b.cpu.mem_read(RAM+0x1104,9)).hex())
    assert a.get(TARGET,2)==b.get(TARGET,2)==6528
    for pos in (2300,2920,3686,4516,5816,6315,6653):
        both(lambda m:m.at(pos));both(lambda m:m.refresh());both(lambda m:m.tick())
    for m in (a,b):m.call(0x8a94);m.quiet()
    rows=decode(b.journal())
    assert len(rows)>=2,("motion journal did not flush",rows,b.ops,
                         b.get(RAM+0x1010,2),bytes(b.cpu.mem_read(RAM+0x1104,9)).hex(),
                         [b.get(RAM+x) for x in (0x82c,0x765,0x767,0x878,0x879,0x87a)])
    motion=rows[-1]
    assert motion["status"]=="negotiation" and any(e["rx_snapshot"].startswith(EXTEND.hex()) for e in motion["events"]),motion
    print("PASS captured low-light endpoint and selected target parity")
    for start,after,coast in ((800,1204,1210),(1600,1196,1190)):
        a,b=Device(base,start),Device(candidate,start);ra,rb=tap(a),tap(b)
        both(lambda m:m.tick());both(lambda m:m.command(1200));both(lambda m:m.tick())
        both(lambda m:m.at(after));both(lambda m:m.refresh())
        assert not b.get(LATCH) and not b.get(ENABLED)
        both(lambda m:m.at(coast));both(lambda m:m.refresh());both(lambda m:m.refresh())
        assert b.get(LATCH)
        both(lambda m:m.send())
        both(lambda m:m.command(400));both(lambda m:m.tick())
    print("PASS bidirectional crossing, coast, stable sample and retarget parity")
    for addr,val,n in ((0x20000c0c,0,4),(0x41004008,0,4),(0x41004020,0xfbff,2),(0x41004014,0,1),(0x41004018,4,2)):
        m=Device(candidate);raw(m,frames[0]);m.call(0x8a94);m.put(addr,val,n);m.quiet()
        assert not m.ops
    m=Device(candidate);m.cpu.mem_write(START,b"\xaa"*256);raw(m,frames[0]);m.call(0x8a94);m.quiet(20)
    assert m.journal()[:256]==b"\xaa"*256 and decode(m.journal())[-1]["row"]==1
    assert all(x>=START+256 for x in m.ops)
    print("PASS geometry, lock, controller, readiness, error and occupied-row guards")
if __name__=="__main__":run(*(Path(x).resolve() for x in sys.argv[1:]))
