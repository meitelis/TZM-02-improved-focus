"""Run the actual Thumb code with prescribed transient invalid readings."""
from pathlib import Path
import sys,random
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'af-audit'/'history'))
from test_v6_subset import Firmware,RAM,SAMPLE,REFERENCE,TARGET,PENDING,LATCH,PORT,PWM
from thumb_subset import UC_HOOK_CODE
from protocol_build import build
stock,app,extra,cal=map(lambda p:Path(p).read_bytes(),sys.argv[1:])
assert stock==app[:len(stock)]
fixed=build(app,extra)

def inject(m,values):
 values=iter(values);calls=[]
 def feed(cpu,addr,size,data):
  raw=next(values);calls.append(raw);m.raw=raw<<2;m.sensor_index=15
 m.cpu.hook_add(UC_HOOK_CODE,feed,begin=0x8d18,end=0x8d18)
 return calls

def inst(image):
 m=Firmware(image,initial=800,calibration=cal);m.exact_mode();return m

def get(m):return (m.get(SAMPLE,4),m.get(RAM+0x74e,2))

def check_transient():
 for direction in (400,1200):
  a,b,c=inst(stock),inst(fixed),inst(stock)
  for m in (a,b,c):
   m.put(REFERENCE,10000,2);m.at(800);m.refresh();m.command(direction)
  ra=inject(a,[8190]);rb=inject(b,[8190,10800]);rc=inject(c,[10800])
  for m in (a,b,c):m.refresh()
  assert (len(ra),len(rb),len(rc))==(1,2,1)
  fa,fb,fc=[m.send() for m in (a,b,c)]
  assert get(a)==(0,0) and get(b)==get(c)==(800,200)
  assert fb==fc and fa[2:4]==b'\0\0' and fb[2:4]==b'\xc8\0'
  for m in (a,b,c):m.put(RAM+0x830,1);m.call(0x5c74)
  assert b.motor_output()==c.motor_output() and bytes(b.cpu.mem_read(RAM,0xe24))==bytes(c.cpu.mem_read(RAM,0xe24))
  print('PASS transient invalid-to-valid',direction,'stock report',fa[2:4].hex(),'fixed',fb[2:4].hex(),'PWM',b.motor_output(),flush=True)
 a,b=inst(stock),inst(fixed)
 for m in (a,b):m.put(REFERENCE,10000,2)
 ra=inject(a,[8190]);rb=inject(b,[8190,8190]);a.refresh();b.refresh();assert get(a)==get(b)==(0,0) and len(ra)==1 and len(rb)==2
 assert a.send()==b.send();print('PASS two invalid samples retain original fallback, exactly one retry',flush=True)

def check_valid():
 a,b=inst(stock),inst(fixed);rng=random.Random(4792);n=0
 for _ in range(3000):
  ref,raw=rng.randrange(16384),rng.randrange(16384);d=raw-ref
  if ref>8191 and d<0:d+=16383
  elif ref<=8191 and d>10000:d=16383-d
  if not 0<=d<=10000:continue
  outputs=[]
  for m in (a,b):
   m.put(REFERENCE,ref,2);m.raw=raw<<2;m.sensor_index=15;count=m.samples;ret=m.call(0x8930 if m is a else 0xf940);assert m.samples-count==1;outputs.append((ret,get(m),m.get(RAM+0x748,2)))
  assert outputs[0]==outputs[1];n+=1
 print('PASS',n,'valid conversion pairs exactly equal, no extra sensor reads',flush=True)
if __name__=='__main__':check_transient();check_valid()
