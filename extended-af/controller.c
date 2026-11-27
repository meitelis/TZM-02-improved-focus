/* Offline experimental controller. Only the original motor driver output
 * helpers are called. No added persistent or initialized RAM. */
#include <stdint.h>
#define U8(x) (*(volatile uint8_t*)(uintptr_t)(x))
#define U16(x) (*(volatile uint16_t*)(uintptr_t)(x))
#define I16(x) (*(volatile int16_t*)(uintptr_t)(x))
#define I32(x) (*(volatile int32_t*)(uintptr_t)(x))
#define DIR U8(0x20000764)
#define PENDING U8(0x20000765)
#define ENABLE U8(0x20000767)
#define AGE U16(0x20000768)
#define STABLE U16(0x2000076a)
#define LATCH U8(0x2000076c)
#define POS I32(0x20000754)
#define TARGET I16(0x2000075c)
#define VEL I16(0x20000758)
#define OLD I16(0x2000096c)
#define PWM I32(0x20000970)
/* Fine-phase scratch reuses stock PID state after coarse phase has ended. */
#define FRICTION I32(0x20000780)
#define LAST I32(0x20000784)
#define PID_OLD I32(0x20000788)
#define ACC I32(0x200007a8)
static inline int abs_i(int x){return x<0?-x:x;}
extern int sensor(unsigned);
extern void shutdown_stock(void);
extern void pos_a(unsigned),pos_b(unsigned),neg_a(unsigned),neg_b(unsigned);
extern void save_stock(void);
extern void stock_driver(void);
static void halt(unsigned pending,unsigned arrived){
    unsigned mask;
    __asm__ volatile("mrs %0, primask\n cpsid i":"=r"(mask)::"memory");
    shutdown_stock();PWM=0;LAST=0;ACC=0;PID_OLD=0;
    PENDING=pending;LATCH=arrived;
    __asm__ volatile("msr primask, %0"::"r"(mask):"memory");
}
static void finish(unsigned arrived){STABLE=0;halt(0,arrived);}
/* The original caller expects the raw converted value even for invalid data. */
__attribute__((used)) int feedback(void){
    int raw=sensor(1),ref=U16(0x20000750);U16(0x20000748)=raw;
    int delta=(int16_t)(raw-ref);
    if(ref>8191){if(delta<0)delta+=16383;}
    else if(delta>10000)delta=16383-delta;
    if((unsigned)delta>10000){if(PENDING || ENABLE){AGE=0;finish(0);}LATCH=0;return delta;}
    POS=delta;U16(0x2000074e)=delta>>2;return delta;
}
__attribute__((used)) unsigned arrival(void){return LATCH;}
__attribute__((used)) void target(int requested){
    int t=(int16_t)((unsigned)requested<<2);
    int lo=U16(0x20000742)*4,hi=U16(0x20000740)*4;
    if(lo>hi || hi>10000){if(PENDING || ENABLE)finish(0);return;}
    if(t<lo)t=lo;else if(t>hi)t=hi;
    if(PENDING){
        if(t==TARGET)return;
        if(VEL!=0)AGE=0;
        TARGET=t;STABLE &= 0xff00;LATCH=0;return;
    }
    int d=feedback();
    if((unsigned)d>10000)return;
    /* Do not re-energize a stalled duplicate without fresh movement. */
    if(AGE>=70 && TARGET==t && PID_OLD==d)return;
    if(LATCH && TARGET==t && abs_i(t-d)<=4)return;
    TARGET=t;OLD=d;VEL=0;AGE=0;STABLE=0;FRICTION=0;LAST=0;PID_OLD=0;ACC=0;
    LATCH=0;PENDING=1;ENABLE=0;DIR=t>d?1:t<d?2:3;
}
static void drive(int p){
    if(p>1280)p=1280;else if(p< -1280)p= -1280;
    if(!p){halt(1,0);return;}
    PWM=p;LAST=p;ENABLE=1;
    if(p>0){pos_a(p);pos_b(p);}else{neg_a(-p);neg_b(-p);}
}
__attribute__((used)) void service(void){
    if(U8(0x20000830)){
        U8(0x20000830)=0;
        if(PENDING){
            int d=feedback();
            if((unsigned)d<=10000 && PENDING){
                int v=d-OLD;VEL=v;U16(0x2000084a)=d;
                unsigned state=STABLE, still=(state>>8)&127;
                if(v==0){if(still<127)still++;}else still=0;
                STABLE=(state&0x80ff)|(still<<8);
                if(AGE>=70 || still>=50){AGE=70;finish(0);PID_OLD=d;goto save;}
                AGE++;
                int e=TARGET-d; DIR=e>0?1:e<0?2:3;
                int endpoint=(TARGET==(int)U16(0x20000742)*4 || TARGET==(int)U16(0x20000740)*4);
                if(!(STABLE&0x8000) && abs_i(e)>1800 && abs_i(e)>8*abs_i(v)){
                    ENABLE=1;stock_driver();goto save;
                }
                if(!(STABLE&0x8000)){FRICTION=0;LAST=0;PID_OLD=0;ACC=0;STABLE=(STABLE&0x7f00)|0x8000;}
                OLD=d;
                if(abs_i(e)<=4){
                    halt(1,0);
                    if(abs_i(v)<=1 && (abs_i(e)<4 || v==0)){STABLE++;if((STABLE&255)>=2)finish(1);}else STABLE &=0xff00;
                }else{
                    STABLE &=0xff00;
                    int f=FRICTION, last=LAST;
                    if(v==0 && last && ((last>0)==(e>0))){f+=(endpoint && abs_i(e)<64)?16:8;if(f>200)f=200;FRICTION=f;}
                    int u=e-2*v;
                    if(abs_i(v)>32 && ((v>0)==(e>0)) && abs_i(e)<=6*abs_i(v))u=0;
                    if(u>0)u+=f;else if(u<0)u-=f;
                    if(abs_i(v)<=1 && ((u<0 && e>0)||(u>0&&e<0)))u=0;
                    int cap=endpoint? 96+(abs_i(e)>>3)+f : 128+(abs_i(e)>>2)+f;
                    if(u>cap)u=cap;else if(u< -cap)u= -cap;
                    drive(u);
                }
            }
        }else{
            /* Track passive motion, preserve the stock idle state. */
            int d=POS;VEL=d-OLD;OLD=d;U16(0x2000084a)=d;
        }
    }
 save:
    if(U8(0x20000938)){U8(0x20000938)=0;save_stock();}
}
