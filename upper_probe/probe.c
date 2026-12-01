/* Fixed-address upper row test. Not an AF correction. Two separately built
 * variants: write once, or erase once. No USB protocol changes. */
#include <stdint.h>
#ifndef PROBE_CLEAR
#error PROBE_CLEAR must be defined
#endif
#define U8(a) (*(volatile uint8_t *)(a))
#define U16(a) (*(volatile uint16_t *)(a))
#define U32(a) (*(volatile uint32_t *)(a))
#define RAM 0x20000000u
#define NVM 0x41004000u
#define ROW 0x14000u
#define BUF (RAM+0x1000)
#define SEEN U8(BUF+256)
#define IDLE U8(BUF+257)
#define DONE U8(BUF+258)
_Static_assert(ROW%256u==0 && ROW>=0x14000u && ROW+256u<=0x20000u,"fixed isolated row");
static unsigned erased(void){
 for(unsigned i=0;i<256;i+=4)if(U32(ROW+i)!=0xffffffffu)return 0;
 return 1;
}
static unsigned quiet(void){
 return !U8(RAM+0x82c) && !U8(RAM+0x765) && !U8(RAM+0x767) &&
        !U8(RAM+0x878) && !U8(RAM+0x879) && !U8(RAM+0x87a);
}
__attribute__((used,section(".text.probe"))) void probe_service(void){
 ((void(*)(void))0x5c75)();
 if(DONE)return;
 if(U8(RAM+0x82c))SEEN=1;
 if(!SEEN || !quiet()){IDLE=0;return;}
 if(IDLE<8){IDLE++;return;}
 if(U32(RAM+0xc0c)!=NVM || (U32(NVM+8)&0x7ffffu)!=0x30800u ||
    !(U16(NVM+0x20)&(1u<<10)) || !(U8(NVM+0x14)&1u) ||
    (U16(NVM+0x18)&0x1cu))return;
 DONE=1; /* no retry during this power session */
#if PROBE_CLEAR
 if(erased())return;
 if(!quiet())return;
 ((void(*)(void*,uint32_t,uint32_t))0x757d)((void*)NVM,ROW,2);
#else
 if(!erased())return;
 for(unsigned i=0;i<256;i++)U8(BUF+i)=(uint8_t)(17u+i*29u);
 if(!quiet())return;
 ((int(*)(void*,uint32_t,const void*,uint32_t))0x6851)
   ((void*)(RAM+0xbfc),ROW,(void*)BUF,256);
#endif
 /* The stock primitives already poll READY internally. Limit the final
    observation loop; do not retry an uncertain physical operation. */
 for(unsigned i=0;i<100000u;i++)if(U8(NVM+0x14)&1u)break;
}
