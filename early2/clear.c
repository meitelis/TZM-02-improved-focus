/* User-selected journal maintenance. Runs from the usual lower updater extent. */
#include <stdint.h>
#include "../src/feedback_guard.h"
#define RAM 0x20000000u
#define NVM 0x41004000u
#define SEEN U8(RAM+0x1000)
#define IDLE U8(RAM+0x1001)
#define CURSOR U8(RAM+0x1002)
#define FAILED U8(RAM+0x1003)

static int quiet(void) {
    return !U8(RAM+0x82c) && !ENABLED && !PENDING && !U8(RAM+0x878) &&
           !U8(RAM+0x879) && !U8(RAM+0x87a);
}
static int erased(unsigned addr) {
    for (unsigned i=0;i<256;i+=4)
        if (U32(addr+i)!=0xffffffffu) return 0;
    return 1;
}
void service(void) {
    ((void (*)(void))0x5c75u)();
    if (FAILED || CURSOR>=128) return;
    if (U8(RAM+0x82c)) SEEN=1;
    if (!SEEN || !quiet()) { IDLE=0; return; }
    if (IDLE<8) { IDLE++; return; }
    unsigned addr=0x14000u+256u*CURSOR;
    if (!erased(addr)) {
        if (U32(RAM+0xc0c)!=NVM || (U32(NVM+8)&0x7ffff)!=0x30800 ||
            !(U16(NVM+0x20)&(1u<<(addr>>13))) || !(U8(NVM+0x14)&1) ||
            (U16(NVM+0x18)&0x1c) || !quiet()) return;
        FAILED=1;
        ((void (*)(void*,unsigned,unsigned))0x757du)((void*)NVM,addr,2);
        if (!(U8(NVM+0x14)&1) || (U16(NVM+0x18)&0x1c) || !erased(addr)) return;
        FAILED=0;
        IDLE=0;
    }
    CURSOR++;
}
