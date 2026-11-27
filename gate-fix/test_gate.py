"""Instruction-level stock comparison; no optical or concurrent interrupt model."""
from pathlib import Path
import random,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'af-audit'/'history'))
from test_v6_subset import Firmware,RAM,SAMPLE,PENDING,LATCH,PORT,PWM
from gate_build import build
stock,app,extra,cal=map(lambda p:Path(p).read_bytes(),sys.argv[1:])
assert stock==app[:len(stock)]
new=build(app,extra)
def instance(image,pos=3200):
 m=Firmware(image,initial=pos,calibration=cal);m.exact_mode();return m

def state(m):
 return (bytes(m.cpu.mem_read(RAM,0xe24)), bytes(m.cpu.mem_read(PORT,0x100)),bytes(m.cpu.mem_read(PWM,0x100)),m.motor_output(),m.samples,m.frames,m.saves)
def phase(m,p):
 m.put(RAM+0x82e,p-1,2);m.call(0x5148);m.call(0x5cf8)
 if p%100==0:m.call(0x5c74)
def cycle(m,position):
 m.at(position)
 for p in (5,10,15,20,25,30,35,40,45,50,55,60,65,70,75,80,85,90,95,100):phase(m,p)
def compare_open():
 a,b=instance(stock),instance(new);rng=random.Random(479);peak=0
 for j in range(160):
  p=4*rng.randint(32,1632) if j%8==0 else p
  t=min(6528,max(128,p+4*rng.choice((-300,-20,-4,-1,0,1,4,20,300))))
  if j%7==0:t=p
  for m in (a,b):
   m.command(t);cycle(m,p)
  assert state(a)==state(b),f'open-state divergence at {j}'
  peak=max(peak,abs(a.motor_output()));p+=4*rng.choice((-2,-1,0,1,2));p=max(128,min(6528,p))
 print('PASS 160 rapid command streams, 3200 ISR phases, byte-exact RAM/peripheral/reports and PWM; peak',peak,flush=True)

def close(m):
 m.put(RAM+0x849,50);m.packet(0x5101);assert m.get(RAM+0x82c)==0

def compare_closed():
 for start,target,positions in ((128,6528,[128,600,2000,4000,6528]),(6528,128,[6528,6000,4000,2000,128])):
  old,fix,ref=instance(stock,start),instance(new,start),instance(stock,start)
  for m in (old,fix):close(m)
  for m in (old,fix,ref):m.command(target)
  for p in positions:
   for m in (old,fix,ref):cycle(m,p)
   assert fix.get(SAMPLE,4)==p
   assert fix.motor_output()==ref.motor_output()
   assert bytes(fix.cpu.mem_read(RAM+0x748,44))==bytes(ref.cpu.mem_read(RAM+0x748,44))
  assert old.get(SAMPLE,4)==start and old.get(PENDING) and old.motor_output()!=0
  assert not fix.get(PENDING) and fix.get(LATCH) and fix.motor_output()==0
  assert not old.frames and not fix.frames and len(ref.frames)==50
  print('PASS gate closed',start,'->',target,'stock stale',old.get(SAMPLE,4),'PWM',old.motor_output(),'fixed',fix.get(SAMPLE,4),'PWM',fix.motor_output(),flush=True)
  count=fix.samples
  for _ in range(3):cycle(fix,target)
  assert fix.samples==count and not fix.frames
 print('PASS idle closed gate performs no extra sampling or packets',flush=True)
if __name__=='__main__':compare_closed();compare_open()
