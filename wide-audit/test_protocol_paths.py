"""Read-only instruction traces of the exact stock v1.3.0; no USB or camera I/O."""
from pathlib import Path
import sys
from hashlib import sha256
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'af-audit'/'history'))
from test_v6_subset import Firmware,RAM,SAMPLE,TARGET,PENDING,ENABLED,LATCH
from thumb_subset import UC_HOOK_CODE

def run(stock,cal):
 assert sha256(stock).hexdigest()=='b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e'
 assert len(cal)==64
 def fixture(position=800):
  m=Firmware(stock,initial=position,calibration=cal);replies=[];length=[0]
  def tap(c,a,s,d):length[0]=c.r[2]
  def tx(c,a,s,d):
   if c.r[0]==0 and length[0]:
    f=bytes(c.mem_read(c.r[1],length[0]));assert sum(f)%256==0;replies.append(f);length[0]=0
  m.cpu.hook_add(UC_HOOK_CODE,tap,begin=0x5e88,end=0x5e88)
  m.cpu.hook_add(UC_HOOK_CODE,tx,begin=0x740c,end=0x740c)
  return m,replies
 for selector,state in ((2,16),(3,18),(6,14),(0,4)):
  for ref in (0,832,833,1632):
   m,r=fixture();m.packet(0x7e01,selector=selector);assert m.get(RAM+0x831)==state and len(r[-1])==state
   r.clear();m.put(RAM+0xac2,ref,2);m.command(1200)
   target=1200 if selector==2 else (6528 if ref<=832 else 128)
   assert m.get(TARGET,2)==target and r==[bytes.fromhex('55000b0000a0')]
   m.at(1200);m.refresh();r.clear();m.command(1200);assert r==[bytes.fromhex('55000b0000a0')]
   assert m.get(TARGET,2)==target
   f=m.send();assert f[2:4]==b'\x2c\x01' and f[4:41]==bytes(37)
 print('PASS 16 selector/reference combinations, identical 6-byte replies; 42-byte measured-position frames',flush=True)
 m,r=fixture();m.exact_mode();m.refresh();m.command(1200);m.at(1200);m.refresh();a=m.send();m.tick();b=m.send()
 assert a[2:41]==b[2:41] and not m.get(PENDING) and m.get(LATCH)
 print('PASS periodic payload identical at same position before and after motor stop',flush=True)
 m,r=fixture();m.exact_mode();m.refresh();m.put(RAM+0x834,1)
 for i in range(1,53):
  r.clear();m.packet(0x5101)
  assert r==[bytes.fromhex('5581002a' if i<=50 else '550100aa')]
  assert m.get(RAM+0x82c)==int(i<=50)
  if i==1:assert m.get(RAM+0x938)==1
  if i==2:assert m.get(TARGET,2)==256 and m.get(PENDING)
 assert m.get(RAM+0x849)==50
 print('PASS 0x5101 sequence: save request, near-minimum target, gate closure on 51st command',flush=True)
 for code in range(0,121,8):
  m,r=fixture();m.exact_mode();before=bytes(m.cpu.mem_read(RAM,0xe24));m.call(0x51c4,code);after=bytes(m.cpu.mem_read(RAM,0xe24));changed={i for i in range(len(before)) if before[i]!=after[i]}
  assert changed and changed<={0x15,0x19,0x1a,0x22,0x26,0x28,0x2f,0x3e}
  m.command(1200);assert m.get(TARGET,2)==1200 and m.send()[4:41]==bytes(37)
 print('PASS 16 profile selectors alter metadata but not exact target conversion',flush=True)
if __name__=='__main__':
 if not __debug__:raise SystemExit('do not use -O')
 run(*(Path(p).read_bytes() for p in sys.argv[1:]))
