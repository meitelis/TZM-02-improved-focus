"""Run with test_v6_subset.py and thumb_subset.py fixture from local v6.7 archive on PYTHONPATH."""
from pathlib import Path
from hashlib import sha256
import sys
from test_v6_subset import Firmware,RAM,SAMPLE,TARGET,ENABLED
from stock_active_gate import build
stock=Path(sys.argv[1]).read_bytes()
gate=build(stock,False);both=build(stock)
for g in (0,1):
 for en in (0,1):
  a,b=Firmware(stock),Firmware(gate)
  for m in (a,b): m.put(RAM+0x82c,g);m.put(ENABLED,en)
  n=0
  for count in range(2000):
   for m in (a,b):
    m.put(RAM+0x82e,count,2)
    for flag in (0x830,0x879,0x87a):m.put(RAM+flag,0)
    m.call(0x5148)
   assert a.get(RAM+0x82e,2)==b.get(RAM+0x82e,2)==(count+1)%2000
   for flag in (0x830,0x87a):assert a.get(RAM+flag)==b.get(RAM+flag)
   expect=int(bool(g or en) and (count+1)%2000%10==5)
   assert b.get(RAM+0x879)==expect
   if g or not en: assert a.get(RAM+0x879)==expect
   n+=expect
  print('gate',g,'drive',en,'2000 phases pass; refreshes',n)
for init in (128,800,3200,6528):
 for target in (128,800,3200,6528):
  a,b=Firmware(stock,initial=init),Firmware(both,initial=init)
  for m in (a,b):m.exact_mode();m.command(target)
  for k in range(12):
   pos=round(init+(target-init)*min(k,8)/8)
   for m in (a,b):m.at(pos);m.tick()
   assert a.cpu.mem_read(RAM+0x740,0x30)==b.cpu.mem_read(RAM+0x740,0x30)
   assert a.motor_output()==b.motor_output() and a.frames==b.frames
print('PASS: 192 stock-identical ordinary control/report cycles')
for img in (stock,both):
 m=Firmware(img,initial=128);m.packet(0x7e01,selector=6)
 for _ in range(51):m.packet(0x5101)
 assert not m.get(RAM+0x82c)
 m.command(800)
 for k in range(1,33):m.at(128+200*k);m.tick()
 for _ in range(3):m.tick()
 assert not m.frames
 print('stock' if img==stock else 'candidate','position',m.get(SAMPLE,4),'motor',m.motor_output())
 if img==both:assert m.get(SAMPLE,4)==6528 and m.motor_output()==0
 else:assert m.get(SAMPLE,4)==128 and m.motor_output()==1280
 m.command(800);assert m.get(TARGET,2)==(6528 if img==stock else 128)
 m.tick();assert (m.motor_output()>0 if img==stock else m.motor_output()<0)
 print('renewed target',m.get(TARGET,2),'motor',m.motor_output())
print('candidate hash',sha256(both).hexdigest(),'changed bytes',sum(a!=b for a,b in zip(stock,both)))
