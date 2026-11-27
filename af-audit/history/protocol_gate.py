"""Reproduce stock report gate and real callback dispatch, with timer HAL mocked."""
from pathlib import Path
import sys
from pinned_build import v62
from precision_v66 import build
from test_v6_subset import Firmware,RAM,PENDING,AGE,TARGET,LATCH
from thumb_subset import UC_HOOK_CODE

def verify(image):
 m=Firmware(image,initial=800);m.exact_mode();seen=[]
 def timer(cpu,address,size,data):
  seen.append((address,cpu.reg_read(0),cpu.reg_read(1)));cpu.reg_write(0,0);cpu.reg_write(15,cpu.reg_read(14))
 for addr in (0x71bc,0x712c,0x7174):m.cpu.hook_add(UC_HOOK_CODE,timer,begin=addr,end=addr)
 m.put(RAM+0x849,50);m.packet(0x5101);assert not m.get(RAM+0x82c)
 m.command(1200);assert m.get(TARGET,2)==1200 and m.get(PENDING) and not m.get(RAM+0x82c)
 for _ in range(100):m.call(0x5148)
 m.call(0x5cf8);m.call(0x5c74);assert len(m.frames)==0 and m.get(AGE,2)==1
 m.packet(0x1601);assert m.get(RAM+0xb98,4)==0x5121 and not m.get(RAM+0x82c)
 assert any(a==0x71bc and duration==2000 for a,_,duration in seen)
 m.call(0x6038);assert m.get(RAM+0x82c)
 for _ in range(100):m.call(0x5148);m.call(0x5cf8)
 assert len(m.frames)==10 and all(len(f)==42 and sum(f)%256==0 for f in m.frames)
 print('PASS: closed reporting gate permits new motor command but suppresses 42-byte feedback; 0x1601 registers actual callback; modeled timer expiry reenables original cadence')
if __name__=='__main__':
 s=Path(sys.argv[1]).read_bytes()
 for image in (s,v62(s),build(s)):verify(image)
