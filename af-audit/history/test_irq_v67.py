"""Exercise the stock TC5 vector/dispatcher and v6.7 motor lease, modeled registers only."""
from pathlib import Path
import sys
from precision_v67 import build
from test_v6_subset import Firmware,RAM,PENDING,ENABLED,PORT,PWM,RETURN
from test_v67_subset import USED,LEASE,REQUEST
TC5=0x42003400

def setup(m):
 # Stock TC5 binding: descriptor callback at +4, timer register pointer +16.
 m.put(RAM+0x928,RAM+0xc80,4)
 m.put(RAM+0xc80,0x5149,4)
 m.put(RAM+0xc8c,TC5,4)

def irq(m):
 m.put(TC5+0xe,1)
 m.call(0x8780)

def verify(image):
 for direction in (-256,256):
  for report_gate in (0,1):
   m=Firmware(image);setup(m);m.put(RAM+0x82c,report_gate)
   m.put(PENDING,1);m.put(ENABLED,1);m.put(REQUEST,3,4)
   m.call(0x8af0,direction)
   assert m.motor_output()==direction and m.get(LEASE,2)==3
   for left in (2,1,0):
    irq(m)
    assert m.get(LEASE,2)==left
    assert m.motor_output()==(direction if left else 0)
   for _ in range(10):irq(m)
   assert m.motor_output()==0 and m.get(USED,2)==3
 print('PASS: actual TC5 interrupt vector cuts modeled motor output with foreground absent, gate open or closed, both directions')
 # Inject actual vector at each PWM helper entry, preserving foreground CPU
 # context as an exception frame would. Output must already be disconnected.
 for direction in (-256,256):
  m=Firmware(image);setup(m);m.put(PENDING,1);m.put(ENABLED,1);m.put(REQUEST,10,4)
  m.call(0x8af0,-direction);assert m.motor_output()==-direction
  seen=[]
  def interrupt(cpu,address,size,data):
   assert not cpu.primask and m.motor_output()==0
   saved=cpu.r[:]; flags=(cpu.n,cpu.z,cpu.c,cpu.v,cpu.primask)
   cpu.r[13]-=32;cpu.r[14]=RETURN|1
   m.put(TC5+0xe,1);cpu.emu_start(0x8781,RETURN)
   cpu.r[:]=saved;cpu.n,cpu.z,cpu.c,cpu.v,cpu.primask=flags
   assert m.motor_output()==0
   seen.append(address)
  for addr in (0x8dc8,0x8df0):m.cpu.hook_add(1,interrupt,begin=addr,end=addr)
  m.call(0x8af0,direction)
  assert seen==[0x8dc8,0x8df0] and m.motor_output()==direction and m.get(LEASE,2)==10
  for _ in range(10):irq(m)
  assert m.motor_output()==0 and m.get(USED,2)==20
 print('PASS: injected TC5 preemption at both PWM helper entries, outputs disconnected during updates, new lease bounded')
if __name__=='__main__':verify(build(Path(sys.argv[1]).read_bytes()))
