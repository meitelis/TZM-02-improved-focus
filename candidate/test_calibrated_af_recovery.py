"""Offline regression using the user's own backup and original image.
The instruction harness (test_v6_subset.py and thumb_subset.py with its local
dependencies) is in the earlier v6.7 offline archive; put it on PYTHONPATH.
This test executes stock and the new candidate, not v6.7.
"""
from pathlib import Path
import sys
from test_v6_subset import Firmware,RAM,SAMPLE,TARGET,ENABLED
from stock_af_recovery import patch
s=Path(sys.argv[1]).read_bytes();c=patch(s)
cal=Path(sys.argv[2]).read_bytes()
assert len(cal)==64
for t,t2 in [(128,6528),(6528,128),(400,1200),(1200,400)]:
 for im in (s,c):
  m=Firmware(im,initial=800,calibration=cal);m.exact_mode()
  for _ in range(3):m.tick()
  m.command(t)
  for _ in range(51):m.tick()
  assert not m.get(ENABLED) and m.motor_output()==0
  for _ in range(3):m.tick()
  m.command(t2);out=[]
  for _ in range(6):m.tick();out.append(m.motor_output())
  sign=1 if t2>800 else -1
  assert all(v*sign*(1 if im==c else -1)>0 for v in out)
print('PASS: 4 timeout reversal scenarios using backed-up calibration')
for init in (128,800,3200,6528):
 for target in (128,800,3200,6528):
  a,b=Firmware(s,initial=init,calibration=cal),Firmware(c,initial=init,calibration=cal)
  for m in (a,b):
   m.exact_mode()
   for _ in range(3):m.tick()
   m.command(target)
  for k in range(12):
   pos=round(init+(target-init)*min(k,8)/8)
   for m in (a,b):m.at(pos);m.tick()
   assert a.cpu.mem_read(RAM+0x740,0x30)==b.cpu.mem_read(RAM+0x740,0x30)
   assert a.motor_output()==b.motor_output() and a.frames==b.frames
print('PASS: 192 stock-identical normal motor and report cycles using backed-up calibration')
for sel in (1,3,6):
 for start,end,ref in ((128,6528,0),(6528,128,1632)):
  m=Firmware(c,initial=start,calibration=cal);m.packet(0x7e01,selector=sel);m.put(RAM+0xac2,ref,2)
  for _ in range(51):m.packet(0x5101)
  assert not m.get(RAM+0x82c)
  m.command(800);assert m.get(TARGET,2)==end
  for k in range(1,33):m.at(round(start+(end-start)*k/32));m.tick()
  for _ in range(3):m.tick()
  assert m.get(SAMPLE,4)==end and not m.get(ENABLED) and m.motor_output()==0 and not m.frames
  m.command(800);assert m.get(TARGET,2)==start
  m.tick();assert m.motor_output()*(start-end)>0
print('PASS: 6 bidirectional gated search-reversal cases using backed-up calibration')
