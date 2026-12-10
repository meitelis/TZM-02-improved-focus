"""Instruction-level tests for a locally built or pinned combined payload."""
import argparse
import json
from pathlib import Path
import sys
from build_candidate import apply, dock, firmware
from journal import decode, SIZE, START

def qualify(specimens, reference, manifest):
    _, images = firmware.images(specimens/"TZM02-backup-20261126-165713", specimens/"TZM-02-VER-1-3-0.bin")
    calibration = (specimens/"TZM02-backup-20261126-165713"/"calibration.bin").read_bytes()
    spec = json.loads(manifest.read_text())
    candidate = apply(images, spec)
    assert dock.digest(candidate) == spec["image_sha256"]
    sys.path.insert(0, str(reference.resolve()/"trace"))
    from test_marker import Model, STACK, RETURN, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3
    from test_v6_subset import RAM, ENABLED, PENDING, TARGET, LATCH, REFERENCE, AGE
    from test_recovery import raw, tap, MODE18, EXTEND
    class Device(Model):
        def __init__(self, image=candidate, position=800):
            super().__init__(image, initial=position, calibration=calibration)
            self.cpu.mem_map(START, 0xc000)
            self.cpu.mem_write(START, b"\xff"*0xc000)
            self.exact_mode()
        def service(self):
            self.cpu.reg_write(UC_ARM_REG_SP, STACK)
            self.cpu.reg_write(UC_ARM_REG_LR, RETURN|1)
            self.cpu.emu_start(self.get(0x8904,4), RETURN, count=100000)
            assert self.cpu.reg_read(UC_ARM_REG_PC)==RETURN and self.cpu.reg_read(UC_ARM_REG_SP)==STACK
        def tick(self):
            phase=self.get(RAM+0x82e,2)
            for delta in (95,100):
                self.put(RAM+0x82e,(phase+delta-1)%2000,2)
                self.call(0x5148)
                self.call(0x5cf8)
            self.service()
        def quiet(self, calls=12):
            for address in (0x82c,0x878,0x879,0x87a):
                self.put(RAM+address,0)
            for _ in range(calls):
                self.service()
        def peripheral_boundary(self,cpu,address,size,data):
            if address==0x6850 and START<=cpu.reg_read(UC_ARM_REG_R1)<START+SIZE:
                return
            return super().peripheral_boundary(cpu,address,size,data)
        def nvm(self,cpu,address,size,data):
            dest=cpu.reg_read(UC_ARM_REG_R1)
            src=cpu.reg_read(UC_ARM_REG_R2)
            assert cpu.reg_read(UC_ARM_REG_R0)==0x41004000
            assert not any(self.get(a) for a in (ENABLED,PENDING,RAM+0x82c,RAM+0x878,RAM+0x879,RAM+0x87a))
            assert START<=dest<START+SIZE
            if address==0x757c:
                assert dest%256==0 and src==2
                cpu.mem_write(dest,b"\xff"*256)
            else:
                assert dest%64==0 and cpu.reg_read(UC_ARM_REG_R3)==64
                cpu.mem_write(dest,bytes(cpu.mem_read(src,64)))
            self.ops.append(dest)
            cpu.reg_write(UC_ARM_REG_R0,0)
            cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
        def journal(self):
            return bytes(self.cpu.mem_read(START,SIZE))

    for start,after,coast in ((800,1204,1210),(1600,1196,1190)):
        a,b = Device(images["early-arrival"],start),Device(position=start)
        for m in (a,b):
            m.tick()
            m.command(1200)
            m.tick()
        assert a.motor_output()==b.motor_output()
        for m in (a,b):
            m.at(after)
            m.refresh()
            m.motor_off()
        assert a.send()==b.send()
        assert not b.get(LATCH)
        b.at(coast)
        b.refresh()
        assert not b.get(LATCH)
        b.refresh()
        assert b.get(LATCH)
        b.quiet()
        row, = decode(b.journal())
        assert [e["kind"] for e in row["events"]]==["request","crossing","stable_sample"],row
        assert [e["measured"] for e in row["events"]]==[start,after,coast]
        assert all(e["target"]==1200 for e in row["events"])
        assert b.ops==[START,START,START+64,START+128,START+192]
    print("PASS both crossings, immediate motor-off, residual movement, stable latch and decoded journal")

    for target,reverse in ((1200,400),(400,1200)):
        m=Device()
        m.tick()
        m.command(target)
        for _ in range(40):
            m.tick()
        m.command(reverse)
        assert not m.get(RAM+0x7a8,4)
        m.tick()
        assert m.motor_output()*(reverse-800)>0
        m.put(REFERENCE,10000,2)
        m.invalid()
        m.refresh()
        m.motor_off()
        assert not m.get(LATCH)
        m.command(target)
        assert not m.get(ENABLED)
        m.at(0)
        m.refresh()
        m.command(400)
        m.tick()
        assert m.get(ENABLED) and m.motor_output()>0
        m=Device()
        for _ in range(3):
            m.tick()
        m.command(target)
        for _ in range(51):
            m.command(target)
            m.tick()
        m.motor_off()
        assert m.get(AGE,2)==50
        m.quiet()
        row,=decode(m.journal())
        assert row["omitted"]>0 and row["events"][-1]["kind"]=="timeout",row
        m.put(RAM+0x82c,1)
        m.command(reverse)
        m.tick()
        assert m.get(ENABLED)
    print("PASS active reversal, invalid feedback shutdown, valid zero, stalled duplicate timeout and restart")

    m=Device(position=2115)
    a=Device(images["early-arrival"],2115)
    replies=[tap(x) for x in (a,m)]
    for x in (a,m):
        raw(x,MODE18)
        raw(x,EXTEND)
    assert m.get(TARGET,2)==a.get(TARGET,2)==6528 and replies[0]==replies[1]
    m.call(0x8a94)
    m.quiet()
    e=decode(m.journal())[0]["events"][0]
    assert e["rx_buffer_prefix"]==EXTEND[:8].hex()
    assert e["staged_prefix"] in [r[:8].hex() for r in replies[1]] and e["staged_length"]
    print("PASS captured Z9 search request, staged reply, endpoint and measured position")

    m=Device()
    m.command(1200)
    m.at(1204)
    m.refresh()
    m.motor_off()
    m.command(400)
    m.tick()
    assert m.get(ENABLED) and m.motor_output()<0
    m.put(RAM+0x748,8190,2)
    m.put(REFERENCE,10000,2)
    m.put(RAM+0x754,0,4)
    m.put(RAM+0x830,1)
    m.service()
    m.motor_off()
    assert not m.get(PENDING) and not m.get(LATCH) and not m.get(RAM+0x7a8,4)
    parked=[Device(im) for im in (images["early-arrival"],candidate)]
    for model in parked:
        model.put(RAM+0x834,1)
    for _ in range(52):
        for model in parked:
            model.packet(0x5101)
        assert parked[0].motor_output()==parked[1].motor_output()
        assert parked[0].get(TARGET,2)==parked[1].get(TARGET,2)
    print("PASS retarget during settling, due-service invalid cache and parking sequence")

    m=Device()
    m.put(RAM+0x82c,0)
    m.call(spec["entries"]["request"] & ~1,300)
    m.call(0x8a94)
    m.quiet(20)
    assert not m.ops
    for addr,val,n in ((0x20000c0c,0,4),(0x41004008,0,4),(0x41004020,0xfbff,2),
                       (0x41004014,0,1),(0x41004018,4,2)):
        m=Device()
        m.command(1200)
        m.call(0x8a94)
        m.put(addr,val,n)
        m.quiet()
        assert not m.ops
    for occupied in (1,32,64,96,127,128):
        m=Device()
        prefix=b"\xaa"*(256*occupied)
        m.cpu.mem_write(START,prefix)
        m.command(1200)
        m.quiet()
        assert not m.ops
        m.call(0x8a94)
        m.quiet(145)
        assert m.journal().startswith(prefix)
        assert len(m.ops)==(0 if occupied==128 else 5)
        if occupied<128:
            assert decode(m.journal())[-1]["row"]==occupied
    print("PASS protected bounds, occupied/torn rows, all lock regions, final row, full journal and NVM guards")

    clear_spec=json.loads((manifest.parent/"early2-clear.json").read_text())
    clear_image=apply(images,clear_spec,maintenance=True)
    assert dock.digest(clear_image)==clear_spec["image_sha256"]
    m=Device(clear_image)
    original=bytes(m.cpu.mem_read(0x4000,0x1c000))
    for row in (0,31,32,63,64,95,96,127):
        m.cpu.mem_write(START+row*256,b"\xaa"*256)
    m.service()
    m.put(0x41004020,0xfbff,2)
    m.quiet(20)
    assert not m.ops
    m.put(0x41004020,0xffff,2)
    m.quiet(250)
    assert bytes(m.cpu.mem_read(0x4000,0x1c000))==original
    assert m.ops==[START+r*256 for r in (0,31,32,63,64,95,96,127)]
    print("PASS maintenance erases only occupied rows across all four regions")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("specimens","reference","manifest"):
        p.add_argument(name,type=Path)
    if not __debug__:
        p.error("assertions required")
    qualify(**vars(p.parse_args()))
