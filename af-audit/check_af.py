"""Differential CPU tests. No device I/O. Usage: python check_af.py STOCK BACKUP."""
import argparse
from hashlib import sha256
from pathlib import Path
from random import Random
from unicorn import UC_HOOK_CODE

from candidate import build
from fixture import Firmware, RAM, ENABLED, SAMPLE, TARGET, AGE, LATCH, REFERENCE
from stock_af_recovery import patch

GATE, PHASE, DUE = RAM + 0x82C, RAM + 0x82E, RAM + 0x830
SCALED, RAW = RAM + 0x74E, RAM + 0x748


def check_backup(root, stock, image):
    prefix = (root / "boot-config.bin").read_bytes()
    application = (root / "application.bin").read_bytes()
    full = (root / "flash-prefix.bin").read_bytes()
    cal = (root / "calibration.bin").read_bytes()
    if not (len(prefix) == 0x5000 and len(application) == 20544 and
            full == prefix + application and application[:len(stock)] == stock and
            len(cal) == 64 and cal == prefix[0x4100:0x4140]):
        raise ValueError("Backup pieces or official stock mismatch")
    suffix = application[len(stock):]
    simulated = prefix + image + suffix
    assert simulated[:0x5000] == prefix and simulated[-44:] == suffix
    assert simulated[:0x5000] + stock + simulated[-44:] == full
    print("Backup composition and rollback PASS", sha256(full).hexdigest())
    return cal


def close_gate(m):
    for _ in range(50):
        m.packet(0x5101)
    assert m.get(GATE)
    m.packet(0x5101)
    assert not m.get(GATE)


def full_interval(m):
    for _ in range(100):
        m.call(0x5148)
        m.call(0x5CF8)
        m.call(0x5C74)


def public_state(m):
    # All modeled globals including the transmit buffer. Excludes the stack.
    return (bytes(m.cpu.mem_read(RAM, 0xE24)), m.motor_output(),
            m.frames, m.saves, m.samples)


def normal_paths(stock, image, cal):
    cycles = 0
    for start in (128, 800, 3200, 6528):
        for target in (128, 800, 3200, 6528):
            a,b = [Firmware(im, initial=start, calibration=cal) for im in (stock,image)]
            for m in (a,b):
                m.exact_mode()
                m.command(target)
            for k in range(12):
                for m in (a,b):
                    m.at(round(start + (target-start)*min(k,8)/8))
                    m.tick()
                assert public_state(a) == public_state(b), (start,target,k)
                cycles += 1
    # Full scheduler cadence in addition to the abbreviated historical tick.
    for m in (a,b):
        m.command(2400)
    for _ in range(4):
        for m in (a,b):
            full_interval(m)
        assert public_state(a) == public_state(b)
    print(f"PASS {cycles} normal cycles plus 400 individual scheduler phases")


def closed_gate(stock, combined, image, cal):
    for start,end in ((128,6528),(6528,128)):
        for name,im in (("stock",stock),("277",combined),("local",image)):
            m = Firmware(im, initial=start, calibration=cal)
            m.exact_mode()
            close_gate(m)
            before=m.samples
            idle_before_command=not m.get(ENABLED)
            m.command(end)
            for k in range(1,33):
                m.at(start+(end-start)*k/32)
                full_interval(m)
            observed = (m.get(SAMPLE,4),m.motor_output(),m.get(ENABLED),m.samples-before)
            print("Closed gate",name,start,"to",end,"position/PWM/enabled/reads",observed)
            if name == "stock":
                assert observed[0] == start and observed[1]*(end-start)>0 and observed[3]==0
                for _ in range(19):
                    full_interval(m)
            else:
                assert observed[0] == end
                if name == "local":
                    assert observed[3] == 32 + int(idle_before_command)
            m.motor_off()
            idle_reads=m.samples
            for _ in range(4):
                full_interval(m)
            assert not m.frames and m.samples==idle_reads and m.get(TARGET,2)==end
            m.motor_off()
    for start,end,ref in ((6528,128,0),(128,6528,1632)):
        for selector in (1,3,6):
            m=Firmware(combined,initial=start,calibration=cal)
            m.packet(0x7e01,selector=selector)
            m.put(RAM+0xac2,ref,2)
            close_gate(m)
            m.command(800)
            assert m.get(TARGET,2)==end
            m.at(start + (4 if start==128 else -4))
            full_interval(m)
            assert m.get(ENABLED) and m.motor_output()*(end-start)>0
            m.command(800)
            assert m.get(TARGET,2)==start
    print("Reproduced 277-byte target reversal on duplicate input in all six cases")


def invalid_samples(stock, combined, image, cal):
    rng=Random(130)
    m=Firmware(stock)
    cases=[(0,0),(0,16383),(16383,0),(8191,8191),(8192,8192)]
    cases += [(ref,raw) for ref in (0,1,6000,8191,8192,16382,16383)
              for raw in (0,1,8190,8191,8192,9999,10000,10001,16382,16383)]
    cases += [(rng.randrange(16384),rng.randrange(16384)) for _ in range(3000)]
    for ref,raw in cases:
        m.put(REFERENCE,ref,2)
        m.raw=raw<<2
        d=raw-ref
        if ref>8191 and d<0:
            d+=16383
        elif ref<=8191 and d>10000:
            d=16383-d
        value=m.call(0x8930)
        assert value==d&0xffffffff
        assert m.get(SAMPLE,4)==(d if 0<=d<=10000 else 0)
        assert (value==m.get(SAMPLE,4))==(0<=d<=10000)
    for target in (128,6528):
        for name,im in (("277",combined),("local",image)):
            m=Firmware(im,initial=800,calibration=cal)
            m.exact_mode()
            close_gate(m)
            m.command(target)
            m.tick()
            assert m.get(SAMPLE,4)==800
            ref=m.get(REFERENCE,2)
            m.raw=((ref+12000)%16383)<<2 if ref>8191 else max(0,ref-1)<<2
            assert m.raw>>2 != ref
            m.tick()
            if name=="local":
                assert m.get(SAMPLE,4)==800 and m.get(SCALED,2)==200
                assert m.get(RAW,2)==m.raw>>2 and m.get(LATCH)==1
                m.motor_off()
                m.at(800)
                m.command(target)
                m.tick()
                assert m.get(ENABLED) and m.get(SAMPLE,4)==800
            else:
                assert m.get(SAMPLE,4)==0
            assert not m.frames
    # An actual converted zero must still follow stock control in the new path.
    for ref,raw in ((0,0),(0,16383),(16383,0)):
        m=Firmware(image,initial=800)
        m.exact_mode()
        close_gate(m)
        m.command(6528)
        m.put(REFERENCE,ref,2)
        m.raw=raw<<2
        m.tick()
        assert m.get(SAMPLE,4)==0 and m.get(ENABLED)
    print(f"PASS {len(cases)} stock return/cache comparisons and closed-gate fault cases")


def stop_and_settle(stock,combined,image,cal):
    for im in (stock,combined,image):
        for arrived in (True,False):
            m=Firmware(im,initial=800,calibration=cal)
            m.exact_mode()
            m.command(1600)
            if arrived:
                m.at(1620)
                m.tick()
                m.at(1500)
                m.tick()
            else:
                for _ in range(50):
                    m.tick()
                assert m.get(ENABLED) and m.get(AGE,2)==50
                m.tick()
            m.motor_off()
            assert m.get(LATCH)==1
            report=m.send()
            assert int.from_bytes(report[2:4],"little")==m.get(SAMPLE,4)//4
            assert m.get(SAMPLE,4)!=m.get(TARGET,2)
    print("Reproduced common stop latch after timeout and crossing followed by drift")


def gate_reopens(stock,image,cal):
    from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_PC,UC_ARM_REG_LR
    for im in (stock,image):
        m=Firmware(im,initial=800,calibration=cal)
        m.exact_mode()
        close_gate(m)
        def timer(cpu,addr,size,_):
            cpu.reg_write(UC_ARM_REG_R0,0)
            cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
        for addr in (0x71bc,0x712c,0x7174):
            m.cpu.hook_add(UC_HOOK_CODE,timer,begin=addr,end=addr)
        m.packet(0x1601)
        assert not m.get(GATE) and m.get(RAM+0xb98,4)==0x5121
        m.call(0x6038)
        assert m.get(GATE)
        full_interval(m)
        assert len(m.frames)==10 and all(len(f)==42 and sum(f)%256==0 for f in m.frames)
    print("PASS stock gate-reopen callback and ten reports per 100 subsequent phases")


def request_edges(stock,combined,image,cal):
    for im in (stock,combined,image):
        m=Firmware(im,initial=800,calibration=cal)
        m.exact_mode()
        close_gate(m)
        for _ in range(65):
            m.command(1600)
            m.tick()
            assert m.get(ENABLED) and m.get(AGE,2)==1
        for _ in range(50):
            m.tick()
        m.motor_off()
    # The gate-closing sequence can itself start stock target 256. Wait for
    # the actual shutdown before testing displacement from a verified idle.
    for im in (stock,image,combined):
        m=Firmware(im,initial=800,calibration=cal)
        m.exact_mode()
        close_gate(m)
        for _ in range(54):
            m.tick()
        m.motor_off()
        m.at(1600)
        m.command(1200)
        direction=m.get(RAM+0x764)
        assert direction==(1 if im==stock else 2)
        m.tick()
        print("Displaced idle start",sha256(im).hexdigest()[:8],"direction",direction,
              "sample",m.get(SAMPLE,4),"enabled",m.get(ENABLED))
        if im==image:
            assert m.get(SAMPLE,4)==1600 and m.get(TARGET,2)==1200
            assert m.get(ENABLED)
    # The explicit save command still captures the same payload on an
    # ordinary idle path. All device writes are boundary observations.
    a,b=[Firmware(im,initial=800,calibration=cal) for im in (stock,image)]
    for m in (a,b):
        m.put(RAM+0x938,1)
        m.call(0x5c74)
        assert len(m.saves)==1 and m.saves[0][0]==0x4100
        m.call(0x5c74)
        assert len(m.saves)==1
    assert a.saves==b.saves
    print("Reproduced factory age reset on 65 repeated incoming requests; explicit idle-save payload matched")


def gate_command_effects(stock,image,cal):
    from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0
    for im in (stock,image):
        for pos in (128,252,256,259,260,800,6528):
            m=Firmware(im,initial=pos,calibration=cal)
            m.exact_mode()
            calls=[]
            def observe(cpu,addr,size,_):
                calls.append((n,cpu.reg_read(UC_ARM_REG_LR),cpu.reg_read(UC_ARM_REG_R0)))
            m.cpu.hook_add(UC_HOOK_CODE,observe,begin=0x8a48,end=0x8a48)
            for n in range(1,54):
                m.packet(0x5101)
            assert calls==([(2,0x5bdd,64)] if pos//4>64 else []), (pos,calls)
    print("PASS second synthetic 0x5101 packet can start stock target 256 above scaled position 64")


def idle_invalid(image,cal):
    m=Firmware(image,initial=800,calibration=cal)
    m.exact_mode()
    close_gate(m)
    for _ in range(54):
        m.tick()
    m.motor_off()
    ref=m.get(REFERENCE,2)
    m.raw=((ref+12000)%16383)<<2 if ref>8191 else max(0,ref-1)<<2
    before=(m.get(TARGET,2),m.get(SAMPLE,4),m.get(SCALED,2),m.get(LATCH),m.samples)
    m.command(1600)
    m.motor_off()
    assert (m.get(TARGET,2),m.get(SAMPLE,4),m.get(SCALED,2),m.get(LATCH),m.samples)==(*before[:4],before[4]+1)
    m.at(800)
    for _ in range(4):
        m.tick()
    m.motor_off()
    m.command(1600)
    m.tick()
    assert m.get(TARGET,2)==1600 and m.get(ENABLED) and not m.frames
    print("PASS invalid idle request held; fresh valid request accepted")


def stock_target_policy(stock,image,cal):
    for selector in (1,3,6):
        for start in (128,6528):
            for ref in (0,832,833,1632):
                a,b=[Firmware(im,initial=start,calibration=cal) for im in (stock,image)]
                for m in (a,b):
                    m.packet(0x7e01,selector=selector)
                    close_gate(m)
                    m.put(RAM+0xac2,ref,2)
                    m.command(800)
                assert a.get(TARGET,2)==b.get(TARGET,2)==(6528 if ref<=832 else 128)
    # Direction and target numbering on all signed 16-bit setter inputs,
    # selected arbitrary request-state bytes, and calibrated endpoint limits.
    a,b=[Firmware(im,initial=800,calibration=cal) for im in (stock,image)]
    for value in range(65536):
        for m in (a,b):
            m.call(0x8a48,value)
        assert bytes(a.cpu.mem_read(RAM+0x75c,17))==bytes(b.cpu.mem_read(RAM+0x75c,17))
    print("PASS 24 fallback choices and 65,536 open-gate setter inputs on the new experiment")


def exact_inputs(stock,combined,cal):
    a,b=[Firmware(im,initial=800,calibration=cal) for im in (stock,combined)]
    for m in (a,b):
        m.exact_mode()
    for value in range(65536):
        for m in (a,b):
            m.put(RAM+0x98d,value,2)
            m.call(0x5450)
        assert a.get(TARGET,2)==b.get(TARGET,2)
    for m in (a,b):
        close_gate(m)
    # Run active retarget with seeded PID history and snapshot all PID words.
    rng=Random(71)
    for _ in range(64):
        words=rng.randbytes(12)
        acc=rng.randbytes(4)
        target=rng.randrange(-32768,32768)*4
        for m in (a,b):
            m.cpu.mem_write(RAM+0x780,words)
            m.cpu.mem_write(RAM+0x7a8,acc)
            m.command(target)
            assert bytes(m.cpu.mem_read(RAM+0x780,12))==words
            assert bytes(m.cpu.mem_read(RAM+0x7a8,4))==acc
        assert a.get(TARGET,2)==b.get(TARGET,2)
    print("PASS 65,536 exact selector inputs and 64 active-retarget history checks on final 277")


def main(stock_path,backup):
    if not __debug__:
        raise SystemExit("Run without Python optimization so assertions execute")
    stock=stock_path.read_bytes()
    combined=patch(stock)
    image=build(stock)
    for fn in (patch,build):
        try:
            fn(stock[:-1]+bytes([stock[-1]^1]))
        except ValueError:
            pass
        else:
            raise AssertionError("Altered stock accepted")
    assert sum(a!=b for a,b in zip(stock,image,strict=True))==198
    cal=check_backup(backup,stock,image)
    normal_paths(stock,image,cal)
    closed_gate(stock,combined,image,cal)
    invalid_samples(stock,combined,image,cal)
    stop_and_settle(stock,combined,image,cal)
    gate_reopens(stock,image,cal)
    request_edges(stock,combined,image,cal)
    gate_command_effects(stock,image,cal)
    idle_invalid(image,cal)
    stock_target_policy(stock,image,cal)
    exact_inputs(stock,combined,cal)
    print("Offline experiment SHA-256",sha256(image).hexdigest())


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock",type=Path)
    parser.add_argument("backup",type=Path)
    args=parser.parse_args()
    main(args.stock,args.backup)
