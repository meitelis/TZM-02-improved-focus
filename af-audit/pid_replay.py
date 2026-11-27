"""Timeout reversal with controlled RAM interventions, only inside the emulator."""
from pathlib import Path
import sys
from check_af import Firmware, RAM, ENABLED, SAMPLE
from candidate import build
from stock_af_recovery import patch


def replay(image,cal,old_target,new_target,clear):
    m=Firmware(image,initial=800,calibration=cal)
    m.exact_mode()
    for _ in range(3):
        m.tick()
    m.command(old_target)
    for _ in range(51):
        m.tick()
    m.motor_off()
    for _ in range(3):
        m.tick()
    before=m.get(RAM+0x7a8,4,signed=True)
    if clear=="accumulator":
        m.put(RAM+0x7a8,0,4)
    elif clear=="errors":
        m.cpu.mem_write(RAM+0x780,bytes(12))
    m.command(new_target)
    outputs=[]
    for _ in range(6):
        m.tick()
        outputs.append(m.motor_output())
    return before,outputs


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization")
    s=Path(sys.argv[1]).read_bytes()
    cal=Path(sys.argv[2]).read_bytes()
    for old,new in ((128,6528),(6528,128),(400,1200),(1200,400)):
        traces={}
        for name,im,clear in (("stock",s,None),("stock",s,"accumulator"),("stock",s,"errors"),
                              ("local",build(s),None),("277",patch(s),None)):
            acc,out=replay(im,cal,old,new,clear)
            if name=="stock" and clear is None:
                assert all(v*(new-800)<0 for v in out)
            elif name=="local":
                assert acc==0 and out==traces[("stock","accumulator")]
                assert all(v*(new-800)>0 for v in out)
            elif name=="277":
                assert all(v*(new-800)>0 for v in out)
            traces[name,clear]=out
            print(old,new,name,clear or "no intervention","accumulator",acc,"first six PWM",out)
