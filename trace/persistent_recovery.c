/* Diagnostic only: post-endpoint RX and periodic TX staging, never changes motor control. */
#include <stdint.h>
#define U8(a) (*(volatile uint8_t *)(a))
#define U16(a) (*(volatile uint16_t *)(a))
#define U32(a) (*(volatile uint32_t *)(a))
#define B 0x20001000u
#define M 0x20000748u
#define RX 0x20000988u
#define G 0x2000082cu
#define MODE 0x20000831u
#define LOG 0xfc00u
#define SIZE 768u
struct ev { uint32_t raw[2]; uint16_t phase,pos,target,ref; uint8_t kind,mode,flags,aux; };
struct cap {uint32_t magic,count,armed,hash,done,last_report; uint16_t endpoint_pos,endpoint_target,stop_pos,stop_target; uint32_t tx_count,rx_count; uint32_t reserved[22]; struct ev e[32];};
_Static_assert(sizeof(struct cap)==SIZE,"size");
#define T ((volatile struct cap*)B)
__attribute__((noinline,section(".text.active"))) static unsigned active(void){return U8(M+31)|U8(M+29);}
static void record(unsigned kind,uint32_t raw,uint32_t raw2){
 unsigned n=T->count;unsigned slot=n<16?n:16+(n&15);
 volatile struct ev *e=&T->e[slot];
 e->raw[0]=raw;e->raw[1]=raw2;e->phase=U16(G+2);e->pos=U32(M+12);e->target=U16(M+20);e->ref=U16(0x20000ac2);e->kind=kind;e->mode=U8(MODE);e->flags=active();T->count=n+1;
}
__attribute__((used,section(".text.rx"))) void trace_rx(void){
 uint32_t raw=U32(RX),raw2=U32(RX+4);unsigned op=raw>>16;
 ((void(*)(void))0x55e5)();
 if(T->armed&&!T->done){T->rx_count++;if(op==0x7e01 || ((raw>>8)&255)==6 || op==0xc || op==0x1601) record(1,raw,raw2); }
}
__attribute__((used,section(".text.tx"))) int trace_tx(unsigned a,const uint32_t *p,unsigned n){
 if(T->armed&&!T->done && n==42){T->tx_count++; if(!active()){uint32_t raw=p[0];if((raw>>16)!=T->last_report){T->last_report=raw>>16;record(2,raw,p[1]);}}}
 return ((int(*)(unsigned,const uint32_t*,unsigned))0x69f9)(a,p,n);
}
__attribute__((noinline,section(".text.guard"))) static int guard(void){
 return U32(0x20000c0c)==0x41004000u && (U32(0x41004008)&0x7ffff)==0x30800 && (U16(0x41004020)&0x80);
}
__attribute__((noinline,section(".text.erased"))) static int erased(void){
 for(unsigned i=0;i<SIZE;i+=4)if(U32(LOG+i)!=0xffffffffu)return 0;return 1;
}
__attribute__((used,section(".text.service"))) void trace_service(void){
 ((void(*)(void))0x5c75)();
 if(T->done||active())return;
 unsigned pos=U32(M+12),target=U16(M+20);
 if(!T->armed){if(U8(MODE)!=18||target!=6528||pos<6400)return;T->armed=1;T->endpoint_pos=pos;T->endpoint_target=target;T->last_report=65535;return;}
 if(target==6528 || U8(MODE)!=16)return;
 T->done=1;
 if(!guard() || !erased())return;
 T->stop_pos=pos;T->stop_target=target;T->magic=0x354d5a54;
 uint32_t h=2166136261u;for(unsigned i=0;i<SIZE/4;i++)if(i!=3)h=(h^U32(B+4*i))*16777619u;T->hash=h;
 ((int(*)(void*,uint32_t,const void*,uint32_t))0x6851)((void*)0x20000bfc,LOG,(void*)B,SIZE);
}
