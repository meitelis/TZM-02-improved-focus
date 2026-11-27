"""Compiled-byte tests for v6.7; local Thumb subset, mocked peripherals."""
from pathlib import Path
import sys, random
from precision_v67 import build, IMAGE_SHA
from precision_v67_regions import REGIONS
from precision_v66 import build as prior
from precision_v5 import patch as v5
from test_v6_subset import Firmware, RAM, PORT, PWM, PENDING, ENABLED, AGE, LATCH, TARGET, commands, speed_map
from protocol_gate import verify
from thumb_subset import signed

USED, LEASE, REQUEST, INTEGRAL = (RAM+0x788,RAM+0x78a,RAM+0x784,RAM+0x7a8)
TICK=RAM+0x82e

class FullTickFirmware(Firmware):
 def tick(self):
  for _ in range(100): self.call(0x5148)
  self.call(0x5cf8);self.call(0x5c74)

def same_scheduler(stock,image):
 a=Firmware(stock);b=Firmware(image)
 for gate in (0,1):
  for start in range(2000):
   for m in (a,b):
    m.put(TICK,start,2);m.put(RAM+0x82c,gate);m.put(RAM+0x830,0);m.put(RAM+0x879,0);m.put(RAM+0x87a,0);m.call(0x5148)
   assert all(a.get(addr,n)==b.get(addr,n) for addr,n in ((TICK,2),(RAM+0x82c,1),(RAM+0x830,1),(RAM+0x879,1),(RAM+0x87a,1))), (gate,start)
 print('PASS: 4,000 scheduler phases preserve stock service/report flags and wrap')

def predicted_speed(image):
 m=Firmware(image);rng=random.Random(67)
 for e,d in [(e,d) for e in range(-10000,10001,13) for d in (-1000,-100,-10,-1,0,1,10,100,1000)]+[(rng.randrange(-10000,10001),rng.randrange(-10000,10001)) for _ in range(1000)]:
  n=abs(e);sign=-1 if e<0 else 1
  base=min(50,n//4) if n<=400 else min(100,50+(n-400)//2) if n<=600 else min(200,100+(n-600))
  expected=sign*min(base,max(0,n-2*max(0,d*sign))//5)
  assert signed(m.call(0x8c78,sign*base,e,d))==expected,(e,d)
 print('PASS: predictive velocity cap with both directions and measured overspeed')

def pi(image):
 m=Firmware(image);ptr=RAM+0x774
 for target_sign in (-1,0):
  for initial in (-10240,-1000,0,1000,10240):
   for e in range(-300,301):
    m.put(INTEGRAL,initial,4)
    expected_i=max(-10240,min(10240,(0 if (initial<0)!=(target_sign<0) else initial)+2*e))
    u=expected_i+6*e;sign=-1 if u<0 else 1;mag=min(1280,abs(u)//8)
    request=(mag*100+128)//256 if mag<256 else 0
    expected=sign*(256 if request else 0) if mag<256 else sign*mag
    assert signed(m.call(0x8d60,ptr,e,0,target_sign))==expected,(initial,e,target_sign,expected)
    assert m.get(INTEGRAL,4,signed=True)==expected_i and m.get(REQUEST,4)==request
 print('PASS: 6,010 PI cases incl. saturation, sign changes and zero-duration output')

def gate_lease(image):
 # Exercise exact leases across wrap without any foreground motor/service polling.
 for start in (0,98,1970,1999):
  for req in (0,1,2,17,99,100):
   for pwm in (-1280,-256,256,1280):
    m=Firmware(image);m.put(PENDING,1);m.put(ENABLED,1);m.put(TICK,start,2);m.put(REQUEST,req,4)
    m.call(0x8af0,pwm);d=req or 100
    assert m.get(USED,2)==d and m.get(LEASE,2)==d and m.motor_output()==pwm
    assert m.get(PORT+0x34)==0x44 and m.get(PORT+0x39)==0x55
    for t in range(d):
     assert m.motor_output()==pwm and m.get(LEASE,2)==d-t
     m.call(0x5148)
    assert not m.get(LEASE,2) and m.motor_output()==0 and m.get(PENDING) and m.get(ENABLED)
    for _ in range(3):m.call(0x5148)
    assert m.motor_output()==0 and m.get(USED,2)==d
 # Test budget exhaustion/partial leases: no charge refunds after early interruption.
 m=Firmware(image);m.put(PENDING,1);m.put(ENABLED,1);m.put(USED,4997,2);m.put(REQUEST,99,4);m.call(0x8af0,256)
 assert m.get(USED,2)==5000 and m.get(LEASE,2)==3 and m.motor_output()==256
 for _ in range(3):m.call(0x5148)
 assert m.motor_output()==0
 m.call(0x8af0,1280);assert m.get(USED,2)==5000 and m.motor_output()==0
 # Pending retarget does not renew, terminal abort followed by fresh command does.
 m.exact_mode();m.command(1200);assert m.get(USED,2)==5000
 m.call(0x8a08,0);m.command(800);assert m.get(USED,2)==0 and not m.get(LEASE,2)
 print('PASS: exact pulse and full-drive timer cutoff, wrap, partial budget, no rearm after exhaustion, retarget/reset')

def integration(image):
 m=FullTickFirmware(image,initial=800);m.exact_mode();m.command(1200)
 last=0
 for n in range(91):
  m.command(400 if n%2 else 1200)
  m.tick(); used=m.get(USED,2)
  assert last<=used<=5000 and m.get(AGE,2)<=90;last=used
  if m.motor_output():assert 0<m.get(LEASE,2)<=100
  if n<90:assert m.get(PENDING)
 assert not m.get(PENDING) and not m.get(LATCH) and not m.motor_output() and not m.get(LEASE,2)
 m.command(1200);m.tick();assert m.get(PENDING) and m.get(USED,2)<=100
 m.invalid();m.refresh();m.motor_off();assert not m.get(PENDING) and not m.get(LEASE,2) and not m.get(LATCH)
 # Test settling and resume across a persistent budget.
 m=FullTickFirmware(image,initial=800);m.exact_mode();m.command(1200);m.tick();used=m.get(USED,2);assert used>0
 m.at(1200);m.tick();assert not m.motor_output() and m.get(USED,2)==used
 m.at(1190);m.tick();assert m.get(PENDING) and m.get(USED,2)>=used
 m.at(1200)
 for pos in (1200,1201,1199,1200):m.at(pos);m.tick()
 assert m.get(LATCH) and not m.get(PENDING) and m.motor_output()==0 and not m.get(LEASE,2)
 print('PASS: full timer/service integration, retarget budget, bounded operation, invalid feedback and settling')

def preservation(stock,image):
 base=prior(stock)
 ranges=sorted((a,a+len(bytes.fromhex(c))) for a,b,c in REGIONS.values())
 assert all(a[1]<=b[0] for a,b in zip(ranges,ranges[1:]))
 assert len(image)==len(stock)==20500
 assert all(a==b or any(s<=i+0x5000<e for s,e in ranges) for i,(a,b) in enumerate(zip(base,image)))
 assert all(image[a-0x5000:b-0x5000]==stock[a-0x5000:b-0x5000] for a,b in ((0x51c4,0x5c34),(0x934c,0xa014)))
 print('PASS: lens-profile code/data, command dispatcher and image bounds preserved')

if __name__=='__main__':
 stock=Path(sys.argv[1]).read_bytes();image=build(stock);preservation(stock,image)
 same_scheduler(stock,image);predicted_speed(image);pi(image);gate_lease(image);integration(image)
 commands(stock,v5(stock),image);print('PASS: original command paths and endpoint constraints')
 speed_map(stock,image);print('PASS: original speed envelope')
 verify(image);print('SHA-256:',IMAGE_SHA)
