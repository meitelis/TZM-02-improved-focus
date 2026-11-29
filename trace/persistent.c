/* Cortex-M0+ Stock Plus V2 diagnostic experiment. No changes to motor law. */
#include <stdint.h>
#define U8(a) (*(volatile uint8_t *)(a))
#define U16(a) (*(volatile uint16_t *)(a))
#define U32(a) (*(volatile uint32_t *)(a))
#define BASE 0x20001000u
#define FLASH 0xfc00u
#define SIZE 768u
#define CAP 23u
#define MAGIC 0x324d5a54u
#define MOTION 0x20000748u
#define RX 0x20000988u
#define MODE 0x20000831u
#define GATE 0x2000082cu
#define DESC 0x20000bfcu
#define NVM_PARAM 0x41004008u
#define NVM_LOCK 0x41004020u
struct record {
    uint16_t sequence,phase;
    uint32_t rx[3];
    uint16_t before_pos,before_target,reference,after_pos,after_target;
    uint8_t before_mode,before_state,after_mode,after_state;
    uint16_t reserved;
};
struct capture {
    uint32_t magic,count,head,hash,attempted,moves;
    uint32_t reserved[2];
    struct record r[CAP];
};
_Static_assert(sizeof(struct record)==32,"record size");
_Static_assert(sizeof(struct capture)==SIZE,"capture size");
#define T ((volatile struct capture *)BASE)
static inline uint8_t status(void) {
    return (U8(MOTION+28)&3u) | ((U8(MOTION+31)&1u)<<2) | ((U8(MOTION+36)&1u)<<3) | ((U8(GATE)&1u)<<4);
}
__attribute__((used,section(".text.rx"))) void trace_rx(void) {
    uint16_t op=U16(RX+2);
    /* The repeated parking handshake is excluded so it cannot overwrite AF history. */
    if (op==0x5101 || T->attempted) {
        ((void(*)(void))0x55e5)();
        return;
    }
    volatile struct record *r=&T->r[T->head];
    r->sequence=(uint16_t)T->count;
    r->phase=U16(GATE+2);
    r->rx[0]=U32(RX);r->rx[1]=U32(RX+4);r->rx[2]=U32(RX+8);
    r->before_pos=(uint16_t)U32(MOTION+12);r->before_target=U16(MOTION+20);
    r->reference=U16(0x20000ac2u);r->before_mode=U8(MODE);r->before_state=status();
    ((void(*)(void))0x55e5)();
    r->after_pos=(uint16_t)U32(MOTION+12);r->after_target=U16(MOTION+20);
    r->after_mode=U8(MODE);r->after_state=status();
    if (op==0xc || ((op&0xfffeu)==8 && U8(RX+1)==6)) T->moves=1;
    T->count++;
    uint32_t n=T->head+1;
    T->head=n==CAP?0:n;
}
static uint32_t hash_capture(void) {
    uint32_t h=2166136261u;
    for (unsigned i=0;i<SIZE/4;i++) {
        if(i==3) continue;
        h=(h^U32(BASE+4*i))*16777619u;
    }
    return h;
}
__attribute__((used,section(".text.service"))) void trace_service(void) {
    ((void(*)(void))0x5c75)();
    if (T->attempted || !T->moves || U8(GATE) || U8(MOTION+31) || U8(MOTION+29)) return;
    T->attempted=1;
    /* 64-byte pages, address range within reported flash, and no existing data. */
    uint32_t param=U32(NVM_PARAM), pages=param&0xffffu;
    if (((param>>16)&7)!=3 || (pages!=2048 && pages!=4096)) return;
    /* Avoid changing protection: the flash interval must already be unlocked. */
    unsigned region=pages==2048?7:3;
    if (!(U16(NVM_LOCK)&(1u<<region))) return;
    for(unsigned i=0;i<SIZE;i+=4) if (U32(FLASH+i)!=0xffffffffu) return;
    T->magic=MAGIC;
    T->hash=hash_capture();
    int (*write)(void*,uint32_t,const void*,uint32_t)=(void*)0x6851;
    if(write((void*)DESC,FLASH+256,(void*)(BASE+256),512)!=0) return;
    /* Header row written last: incomplete capture will fail the hash. */
    write((void*)DESC,FLASH,(void*)BASE,256);
}
