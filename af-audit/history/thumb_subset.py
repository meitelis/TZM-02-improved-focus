"""Strict little-endian Thumb-1 test interpreter for this offline fixture.
Not a general ARM emulator. Unmapped access, unsupported instructions and
unmodeled system effects fail closed. No interrupt/hardware timing emulation.
"""
from struct import unpack_from, pack_into
MASK=0xffffffff
UC_ARCH_ARM=UC_MODE_MCLASS=UC_MODE_THUMB=0
UC_HOOK_CODE=1; UC_HOOK_MEM_READ=2
UC_ARM_REG_R0=0;UC_ARM_REG_R1=1;UC_ARM_REG_R2=2;UC_ARM_REG_R3=3
UC_ARM_REG_SP=13;UC_ARM_REG_LR=14;UC_ARM_REG_PC=15

def signed(v,n=32):return v-(1<<n) if v&(1<<(n-1)) else v
class Uc:
 def __init__(self,*_):
  self.r=[0]*16;self.n=self.z=self.c=self.v=False;self.mem={};self.codehooks={};self.readhooks={};self.instructions=0;self.primask=0
 def mem_map(self,a,n):
  assert a%4096==0 and n%4096==0
  for off in range(0,n,4096):
   assert a+off not in self.mem;self.mem[a+off]=bytearray(4096)
 def _page(self,a):
  try:return self.mem[a&~4095],a&4095
  except KeyError:raise AssertionError(f'unmapped address {a:08x}, PC {self.r[15]:08x}') from None
 def mem_write(self,a,buf):
  while buf:
   m,i=self._page(a);n=min(len(buf),4096-i);m[i:i+n]=buf[:n];a+=n;buf=buf[n:]
 def mem_read(self,a,n):
  out=bytearray()
  while n:
   m,i=self._page(a);q=min(n,4096-i);out+=m[i:i+q];a+=q;n-=q
  return out
 def hook_add(self,t,cb,begin,end):
  assert begin==end
  (self.codehooks if t==UC_HOOK_CODE else self.readhooks)[begin]=cb
 def reg_read(self,i):return self.r[i]
 def reg_write(self,i,v):self.r[i]=v&MASK
 def _rd(self,a,n):
  if a in self.readhooks:self.readhooks[a](self,0,a,n,0,None)
  m,i=self._page(a)
  if i+n>4096:return int.from_bytes(self.mem_read(a,n),'little')
  if n==1:return m[i]
  return unpack_from('<H' if n==2 else '<I',m,i)[0]
 def _wr(self,a,n,v):
  m,i=self._page(a);v&=(1<<(n*8))-1
  if i+n>4096:self.mem_write(a,v.to_bytes(n,'little'));return
  if n==1:m[i]=v
  else:pack_into('<H' if n==2 else '<I',m,i,v)
 def nz(self,x):
  x&=MASK;self.n=bool(x&0x80000000);self.z=x==0;return x
 def add(self,x,y,c=0):
  a=x+y+c;r=self.nz(a);self.c=a>MASK;self.v=bool(~(x^y)&(x^r)&0x80000000);return r
 def sub(self,x,y,c=0):
  r=self.nz(x-y-c);self.c=x>=y+c;self.v=bool((x^y)&(x^r)&0x80000000);return r
 def shift(self,v,k,n,immediate=False):
  if k==0: # LSL
   if n:self.c=bool(v>>(32-n)&1) if n<=32 else False;v=(v<<n)&MASK if n<32 else 0
  elif k==1: # LSR
   if immediate and not n:n=32
   if n:self.c=bool(v>>(n-1)&1) if n<=32 else False;v=v>>n if n<32 else 0
  elif k==2: # ASR
   if immediate and not n:n=32
   if n:self.c=bool(v>>(min(n,32)-1)&1);v=signed(v)>>min(n,32)
  else: # ROR
   if n:
    n=n%32
    if n:v=(v>>n)|(v<<(32-n)&MASK)
    self.c=bool(v>>31)
  return self.nz(v)
 def cond(self,k):
  n,z,c,v=self.n,self.z,self.c,self.v
  return (z,not z,c,not c,n,not n,v,not v,c and not z,not c or z,n==v,n!=v,not z and n==v,z or n!=v)[k]
 def emu_start(self,entry,end,count=12000):
  r=self.r;pc=entry&~1
  for _ in range(count):
   r[15]=pc
   if pc==end:return
   if pc in self.codehooks:
    self.codehooks[pc](self,pc,2,None)
    if r[15]!=pc:pc=r[15]&~1;continue
   h=self._rd(pc,2);nx=pc+2;op=h&0xf800;d=h&7;s=(h>>3)&7;t=(h>>6)&7
   self.instructions+=1
   if h==0xf3ef and self._rd(pc+2,2)&0xf0ff==0x8010:
    r[self._rd(pc+2,2)>>8&15]=self.primask;nx=pc+4
   elif h&0xfff0==0xf380 and self._rd(pc+2,2)==0x8810:
    self.primask=r[h&15]&1;nx=pc+4
   elif h==0xf3bf and self._rd(pc+2,2)==0x8f5f:nx=pc+4 # DMB; single-threaded model
   elif h in (0xb662,0xb672):self.primask=int(h==0xb672)
   elif h&0xf800==0xf000: # BL only; reject other 32-bit opcodes
    k=self._rd(pc+2,2)
    if k&0xd000!=0xd000:raise AssertionError(f'unsupported 32-bit {h:04x} {k:04x} at {pc:08x}')
    sign=(h>>10)&1;j1=(k>>13)&1;j2=(k>>11)&1
    imm=sign<<24|(~(j1^sign)&1)<<23|(~(j2^sign)&1)<<22|(h&1023)<<12|(k&2047)<<1
    r[14]=(pc+4)|1;nx=pc+4+signed(imm,25)
   elif h&0xf800 in (0x0000,0x0800,0x1000):r[d]=self.shift(r[s],h>>11&3,h>>6&31,True)
   elif h&0xf800==0x1800:
    b=t if h&0x400 else r[t];r[d]=self.sub(r[s],b) if h&0x200 else self.add(r[s],b)
   elif op in (0x2000,0x2800,0x3000,0x3800):
    d=h>>8&7;i=h&255
    if op==0x2000:r[d]=self.nz(i)
    elif op==0x2800:self.sub(r[d],i)
    elif op==0x3000:r[d]=self.add(r[d],i)
    else:r[d]=self.sub(r[d],i)
   elif h&0xfc00==0x4000:
    k=h>>6&15;a,b=r[d],r[s]
    if k==0:r[d]=self.nz(a&b)
    elif k==1:r[d]=self.nz(a^b)
    elif k in (2,3,4,7):r[d]=self.shift(a,{2:0,3:1,4:2,7:3}[k],b&255)
    elif k==5:r[d]=self.add(a,b,int(self.c))
    elif k==6:r[d]=self.sub(a,b,int(not self.c))
    elif k==8:self.nz(a&b)
    elif k==9:r[d]=self.sub(0,b)
    elif k==10:self.sub(a,b)
    elif k==11:self.add(a,b)
    elif k==12:r[d]=self.nz(a|b)
    elif k==13:r[d]=self.nz(a*b)
    elif k==14:r[d]=self.nz(a&~b)
    elif k==15:r[d]=self.nz(~b)
   elif h&0xfc00==0x4400:
    k=h>>8&3;d=(h&7)|((h>>4)&8);s=h>>3&15;a=pc+4 if d==15 else r[d];b=pc+4 if s==15 else r[s]
    if k==0:
     q=(a+b)&MASK
     if d==15:nx=q&~1
     else:r[d]=q
    elif k==1:self.sub(a,b)
    elif k==2:
     if d==15:nx=b&~1
     else:r[d]=b
    else:
     if h&0x80:r[14]=(pc+2)|1
     if not b&1:raise AssertionError(f'non-Thumb BX {b:x} at {pc:x}')
     nx=b&~1
   elif op==0x4800:r[h>>8&7]=self._rd(((pc+4)&~3)+(h&255)*4,4)
   elif h&0xf000==0x5000:
    k=h>>9&7;a=(r[s]+r[t])&MASK;size=(4,2,1,1,4,2,1,2)[k]
    if k<3:self._wr(a,size,r[d])
    else:
     q=self._rd(a,size);r[d]=signed(q,size*8)&MASK if k in (3,7) else q
   elif op in (0x6000,0x6800,0x7000,0x7800,0x8000,0x8800):
    n={0x6000:4,0x6800:4,0x7000:1,0x7800:1,0x8000:2,0x8800:2}[op];a=(r[s]+n*(h>>6&31))&MASK
    if h&0x800:r[d]=self._rd(a,n)
    else:self._wr(a,n,r[d])
   elif h&0xf000==0x9000:
    a=r[13]+4*(h&255);d=h>>8&7
    if h&0x800:r[d]=self._rd(a,4)
    else:self._wr(a,4,r[d])
   elif h&0xf000==0xa000:r[h>>8&7]=((r[13] if h&0x800 else (pc+4)&~3)+4*(h&255))&MASK
   elif h&0xff00==0xb000:r[13]=(r[13]+(-1 if h&0x80 else 1)*4*(h&127))&MASK
   elif h&0xff00==0xb200:
    k=h>>6&3;n=16 if k%2==0 else 8;v=r[s]&((1<<n)-1);r[d]=(signed(v,n) if k<2 else v)&MASK
   elif h&0xfe00 in (0xb400,0xbc00):
    pop=h&0x800;regs=[j for j in range(8) if h>>j&1]
    if h&256:regs.append(15 if pop else 14)
    if not pop:r[13]-=4*len(regs)
    a=r[13]
    for i,j in enumerate(regs):
     if pop:
      q=self._rd(a+4*i,4)
      if j==15:
       if not q&1:raise AssertionError('non-thumb return')
       nx=q&~1
      else:r[j]=q
     else:self._wr(a+4*i,4,r[j])
    if pop:r[13]+=4*len(regs)
   elif h&0xff00==0xba00:
    k=h>>6&3;v=r[s]
    if k==0:r[d]=int.from_bytes(v.to_bytes(4,"little"),"big")
    elif k==1:r[d]=((v&0x00ff00ff)<<8)|((v&0xff00ff00)>>8)
    elif k==3:r[d]=signed(int.from_bytes((v&65535).to_bytes(2,"little"),"big"),16)&MASK
    else:raise AssertionError("reserved REV")
   elif h==0xbf00:pass
   elif h&0xf000==0xc000:
    base=h>>8&7;a=r[base];regs=[j for j in range(8) if h>>j&1]
    for i,j in enumerate(regs):
     if h&0x800:r[j]=self._rd(a+4*i,4)
     else:self._wr(a+4*i,4,r[j])
    if not(h&0x800 and base in regs):r[base]=a+4*len(regs)
   elif h&0xf000==0xd000 and h>>8&15<14:
    if self.cond(h>>8&15):nx=pc+4+2*signed(h&255,8)
   elif op==0xe000:nx=pc+4+2*signed(h&2047,11)
   else:raise AssertionError(f'unsupported Thumb {h:04x} at {pc:08x}')
   pc=nx&MASK
  raise AssertionError(f'instruction limit at {pc:08x} from {entry:08x}')
