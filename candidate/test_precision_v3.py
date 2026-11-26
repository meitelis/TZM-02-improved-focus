"""Execute the actual patched Thumb machine code in a limited instruction interpreter.
External sensor, motor, shutdown and save routines are modeled, not hardware emulated.
"""
import random
import sys
from pathlib import Path
from precision_v3 import patch, REGIONS, BASE
MASK=0xffffffff
RAM=0x20000000
STOP=0xdeadbeee

def signed(x,n):return x-(1<<n) if x&(1<<(n-1)) else x

class CPU:
    def __init__(self,img):
        self.img=img;self.mem=bytearray(0x3000);self.r=[0]*16
        self.n=self.z=self.c=self.v=False;self.sensor=0;self.reads=0;self.drives=0;self.stops=0;self.saves=0;self.power=False
    def get(self,a,n):
        if RAM<=a and a+n<=RAM+len(self.mem):b=self.mem[a-RAM:a-RAM+n]
        elif BASE<=a and a+n<=BASE+len(self.img):b=self.img[a-BASE:a-BASE+n]
        else:raise AssertionError(('read',hex(a)))
        return int.from_bytes(b,'little')
    def put(self,a,n,v):
        assert RAM<=a and a+n<=RAM+len(self.mem),(hex(a),n)
        self.mem[a-RAM:a-RAM+n]=(v&((1<<(8*n))-1)).to_bytes(n,'little')
    def nz(self,x):
        x&=MASK;self.n=bool(x>>31);self.z=x==0;return x
    def sub(self,x,y):
        v=self.nz(x-y);self.c=x>=y;self.v=bool((x^y)&(x^v)&0x80000000);return v
    def add(self,x,y):
        v=self.nz(x+y);self.c=x+y>MASK;self.v=bool(~(x^y)&(x^v)&0x80000000);return v
    def external(self,pc):
        if pc==0x8d18:
            assert self.r[0]==1;self.reads+=1;self.r[0]=self.sensor
        elif pc==0x8a94:
            self.stops+=1;self.power=False
            self.put(RAM+0x767,1,0);self.put(RAM+0x765,1,0);self.put(RAM+0x76c,1,1)
        elif pc==0x8c30:
            pos=self.get(RAM+0x754,2);prev=self.get(RAM+0x96c,2)
            self.put(RAM+0x758,2,pos-prev);self.put(RAM+0x96c,2,pos)
            if self.get(RAM+0x767,1):self.drives+=1;self.power=True
        elif pc==0x5c34:self.saves+=1
        else:return False
        self.r[1:4]=[0xdead,0xbeef,0x1234]
        return True
    def run(self,pc):
        r=self.r;r[13]=RAM+0x2f00;r[14]=STOP|1
        saved=r[4:8].copy()
        for _ in range(400):
            if pc==STOP:
                assert r[13]==RAM+0x2f00 and r[4:8]==saved
                return r[0]
            if self.external(pc):
                assert r[13]%8==0;pc=r[14]&~1;continue
            h=self.get(pc,2);nxt=pc+2
            if h&0xf800==0xf000:
                k=self.get(pc+2,2);assert k&0xd000==0xd000
                s=(h>>10)&1;j1=(k>>13)&1;j2=(k>>11)&1
                disp=(s<<24)|((~(j1^s)&1)<<23)|((~(j2^s)&1)<<22)|((h&1023)<<12)|((k&2047)<<1)
                r[14]=(pc+4)|1;nxt=pc+4+signed(disp,25)
            elif h&0xfe00==0xb400:
                regs=[i for i in range(8) if h>>i&1]+([14] if h&256 else [])
                r[13]-=4*len(regs)
                for i,j in enumerate(regs):self.put(r[13]+4*i,4,r[j])
            elif h&0xfe00==0xbc00:
                regs=[i for i in range(8) if h>>i&1]+([15] if h&256 else [])
                for i,j in enumerate(regs):r[j]=self.get(r[13]+4*i,4)
                r[13]+=4*len(regs)
                if h&256:nxt=r[15]&~1
            elif h&0xf800==0x4800:r[(h>>8)&7]=self.get(((pc+4)&~3)+4*(h&255),4)
            elif h&0xf800==0x2000:r[(h>>8)&7]=self.nz(h&255)
            elif h&0xf800==0x2800:self.sub(r[(h>>8)&7],h&255)
            elif h&0xf800==0x3000:
                d=(h>>8)&7;r[d]=self.add(r[d],h&255)
            elif h&0xfe00==0x1a00:r[h&7]=self.sub(r[(h>>3)&7],r[(h>>6)&7])
            elif h&0xfe00==0x1800:r[h&7]=self.add(r[(h>>3)&7],r[(h>>6)&7])
            elif h&0xffc0==0x4280:self.sub(r[h&7],r[(h>>3)&7])
            elif h&0xff00==0x4600:r[(h&7)|((h>>4)&8)]=r[(h>>3)&15]
            elif h&0xffc0==0xb200:r[h&7]=signed(r[(h>>3)&7]&65535,16)&MASK
            elif h&0xf800 in (0x0800,0x1000):
                count=((h>>6)&31) or 32;v=r[(h>>3)&7];self.c=bool(v>>(count-1)&1)
                r[h&7]=self.nz((signed(v,32) if h&0xf800==0x1000 else v)>>count)
            elif h&0xf000==0x5000:
                op=(h>>9)&7;a=r[(h>>3)&7]+r[(h>>6)&7];d=h&7
                if op==2:self.put(a,1,r[d])
                elif op==6:r[d]=self.get(a,1)
                else:raise AssertionError(('register op',hex(h)))
            elif h&0xf800 in (0x6000,0x6800,0x7000,0x7800,0x8000,0x8800):
                op=h&0xf800;n={0x6000:4,0x6800:4,0x7000:1,0x7800:1,0x8000:2,0x8800:2}[op];a=r[(h>>3)&7]+n*((h>>6)&31);d=h&7
                if op in (0x6000,0x7000,0x8000):self.put(a,n,r[d])
                else:r[d]=self.get(a,n)
            elif h&0xf000==0xd000:
                cond=(h>>8)&15;take={0:self.z,1:not self.z,2:self.c,8:self.c and not self.z,9:not self.c or self.z,10:self.n==self.v,13:self.z or self.n!=self.v}[cond]
                if take:nxt=pc+4+2*signed(h&255,8)
            elif h&0xf800==0xe000:nxt=pc+4+2*signed(h&2047,11)
            else:raise AssertionError(('unsupported',hex(h),hex(pc)))
            pc=nxt
        raise AssertionError('instruction limit')
    def begin(self,target):
        self.put(RAM+0x750,2,100);self.put(RAM+0x75c,2,target);self.put(RAM+0x767,1,1);self.put(RAM+0x765,1,1);self.put(RAM+0x76c,1,0);self.put(RAM+0x768,2,0)
    def service(self,pos,raw=False):
        self.sensor=pos if raw else pos+100;self.put(RAM+0x830,1,1);self.run(0x5c74)
    def active(self):return self.get(RAM+0x767,1)
    def latch(self):return self.get(RAM+0x76c,1)

def tests(stock):
    img=patch(stock);assert len(img)==len(stock)
    assert all(x==y or any(a<=i+BASE<a+len(p) for a,p in REGIONS.items()) for i,(x,y) in enumerate(zip(stock,img)))
    m=CPU(img);m.begin(128);m.service(80);assert m.drives==1 and m.power and m.get(RAM+0x764,1)==1
    m.service(129);assert m.stops==1 and not m.power and m.active() and not m.latch()
    m.service(129);assert m.stops==2 and not m.active() and m.latch() and m.reads==3
    m=CPU(img);m.begin(128);m.service(140);assert m.get(RAM+0x764,1)==2
    m.service(127);assert not m.power and m.active();m.service(135);assert m.power and m.get(RAM+0x764,1)==2
    m.service(128);assert not m.power and m.active();m.service(128);assert m.latch() and not m.active()
    m=CPU(img);m.begin(128);m.service(128);assert m.active() and not m.power and not m.latch();m.service(128);assert m.latch()
    m=CPU(img);m.begin(128);m.service(80);m.service(99,raw=True);assert not m.active() and not m.power and not m.latch() and m.get(RAM+0x754,4)==80
    m=CPU(img);m.begin(128);m.service(140);m.sensor=99;assert m.run(0x8930)==0 and not m.active() and not m.latch() and not m.power
    m=CPU(img);m.begin(128)
    for _ in range(50):m.service(80)
    assert m.active() and m.drives==50;m.service(80);assert not m.active() and not m.latch() and not m.power and m.drives==50
    m.service(128);assert not m.latch() and m.drives==50
    m.begin(128);m.service(128);assert m.active();m.service(128);assert m.latch()
    m.put(RAM+0x938,1,1);m.run(0x5c74);assert m.saves==1 and not m.get(RAM+0x938,1)
    rng=random.Random(13);n=20000
    m=CPU(img)
    for _ in range(n):
        ref=rng.randrange(16384);raw=rng.randrange(16384);m.sensor=raw;m.put(RAM+0x750,2,ref);m.put(RAM+0x754,4,777);m.put(RAM+0x74e,2,194)
        d=raw-ref
        if ref>8191 and d<0:d+=16383
        elif ref<=8191 and d>10000:d=16383-d
        valid=0<=d<=10000
        assert m.run(0x8930)==int(valid)
        assert m.get(RAM+0x754,4)==(d if valid else 777)
        assert m.get(RAM+0x74e,2)==(d//4 if valid else 194)
    print('PASS: 20,000 decoded-feedback cases; actual patched Thumb service branches, fresh acquisition, pause, reversal, timeout, invalid feedback, restart, save and region isolation')
if __name__=='__main__':tests(Path(sys.argv[1]).read_bytes())
