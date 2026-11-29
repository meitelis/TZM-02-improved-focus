/* Diagnostic only: preserve the proven stock HAL and capture a suspicious stop. */
#include <stdint.h>
#define U8(a) (*(volatile uint8_t *)(a))
#define U16(a) (*(volatile uint16_t *)(a))
#define U32(a) (*(volatile uint32_t *)(a))
#define BASE 0x20001000u
#define FLASH 0xfc00u
#define SIZE 768u
#define CAP 23u
#define MOTION 0x20000748u
#define RX 0x20000988u
#define MODE 0x20000831u
#define GATE 0x2000082cu
#define DESC 0x20000bfcu
struct record {uint16_t sequence,phase; uint32_t rx[3]; uint16_t before_pos,before_target,reference,after_pos,after_target; uint8_t before_mode,before_state,after_mode,after_state; uint16_t reserved;};
struct capture {uint32_t magic,count,head,hash,attempted,moves; uint32_t stop_position,stop_state; struct record r[CAP];};
_Static_assert(sizeof(struct record)==32,"record size");
_Static_assert(sizeof(struct capture)==SIZE,"capture size");
#define T ((volatile struct capture *)BASE)
static inline uint8_t status(void) {
    return (U8(MOTION+28)&3u) | ((U8(MOTION+31)&1u)<<2) | ((U8(MOTION+36)&1u)<<3) | ((U8(GATE)&1u)<<4);
}
__attribute__((used,section(".text.rx"))) void trace_rx(void) {
    uint16_t op=U16(RX+2);
    if(T->attempted || op==0x5101 || op==0 || op==0x7001 || op==1){((void(*)(void))0x55e5)();return;}
    volatile struct record *r=&T->r[T->head];
    r->sequence=(uint16_t)T->count;
    r->phase=U16(GATE+2);
    r->rx[0]=U32(RX);r->rx[1]=U32(RX+4);r->rx[2]=U32(RX+8);
    r->before_pos=(uint16_t)U32(MOTION+12);r->before_target=U16(MOTION+20);
    r->reference=U16(0x20000ac2u);r->before_mode=U8(MODE);r->before_state=status();
    ((void(*)(void))0x55e5)();
    r->after_pos=(uint16_t)U32(MOTION+12);r->after_target=U16(MOTION+20);
    r->after_mode=U8(MODE);r->after_state=status();
    if(U8(MOTION+31) || U8(MOTION+29)) T->moves=1;
    T->count++;
    uint32_t n=T->head+1;
    T->head=n==CAP?0:n;
}
__attribute__((used,section(".text.service"))) void trace_service(void){
    ((void(*)(void))0x5c75)();
    if(T->attempted || !T->moves || !T->count || U8(MOTION+31) || U8(MOTION+29))return;
    uint32_t pos=U32(MOTION+12), target=U16(MOTION+20);
    /* Endpoint target or measured near-endpoint position, not an optical AF verdict. */
    if(target!=6528 && pos<6400)return;
    if(!U8(MODE))return;
    T->attempted=1;
    if(U32(DESC+16)!=0x41004000u || (U32(0x41004008u)&0x7ffffu)!=0x30800u || !(U16(0x41004020u)&0x80u))return;
    for(unsigned i=0;i<SIZE;i+=4) if(U32(FLASH+i)!=0xffffffffu)return;
    T->stop_position=pos;
    T->stop_state=(uint32_t)status() | ((uint32_t)U8(MODE)<<8) | (target<<16);
    T->magic=0x344d5a54u;
    uint32_t h=2166136261u;
    for(unsigned i=0;i<SIZE/4;i++){if(i==3)continue;h=(h^U32(BASE+4*i))*16777619u;}
    T->hash=h;
    int (*write)(void*,uint32_t,const void*,uint32_t)=(void*)0x6851;
    write((void*)DESC,FLASH,(void*)BASE,SIZE);
}
