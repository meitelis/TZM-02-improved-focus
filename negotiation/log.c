/* Transport observation only; clean/control.c retains all motor policy.
 * Snapshot candidate RX and first staged TX, never alter either buffer.
 * Persistent writes use the qualified Early2 journal extent and quiet gate. */
#include "../src/feedback_guard.h"
#define RAM 0x20000000u
#define NVM 0x41004000u
#define FIRST 0x14000u
#define ROWS 128u
#define GATE U8(RAM+0x82c)
#define MODE U8(RAM+0x831)
#define RX (RAM+0x988u)
#define MAGIC 0x31474e54u
struct event { uint8_t rx[18],tx[14]; uint16_t length,meta,pos,target; };
struct row { uint32_t magic,hash; uint16_t sequence,session,count,omitted; struct event e[6]; };
struct state { struct row row; uint16_t cursor,session; uint8_t seen,gate,failed,quiet,slot; };
#define S ((volatile struct state *)(RAM+0x1004))
_Static_assert(sizeof(struct row)==256,"row size");
_Static_assert(0x1004+sizeof(struct state)<=0x1300,"RAM extent");
extern void service(void);
static unsigned select(void) {
    if(U8(RX)!=0x55) return 0;
    unsigned sum=0;
    for(unsigned i=0;i<8;i++)sum+=U8(RX+i);
    unsigned cls=U8(RX+2);
    if(!(sum&255u)&&(cls==1||cls==2)) {
        unsigned op=U8(RX+3)|(unsigned)U8(RX+4)<<8;
        unsigned bit=0;
        if(op==0x10)bit=1;
        else if(op==0x74)bit=2;
        else if(op==0x76)bit=4;
        else if(op==0x20)bit=8;
        else if(op==0x15)bit=16;
        else if(op==0x27e||op==0x37e||op==0x67e)return 8;
        if(!bit||(S->seen&bit))return 0;
        S->seen|=bit;
        return 8;
    }
    return MODE==14||MODE==16||MODE==18?MODE:0;
}
void receive(void) {
    S->slot=0;
    if(GATE)S->gate=1;
    unsigned n=select();
    if(n&&!S->failed&&S->cursor<ROWS) {
        unsigned i=S->row.count;
        if(i==6){i=5;if(S->row.omitted!=65535)S->row.omitted++;}
        else S->row.count++;
        S->slot=i+1;
        volatile struct event *e=&S->row.e[i];
        e->meta=(U16(RAM+0x82e)&2047u)|((unsigned)MODE<<11);
        e->length=0;
        for(unsigned j=0;j<18;j++)e->rx[j]=j<n?U8(RX+j):0;
        for(unsigned j=0;j<14;j++)e->tx[j]=0;
    }
    ((void(*)(void))0x55e5u)();
    if(S->slot){volatile struct event *e=&S->row.e[S->slot-1];e->pos=POS;e->target=TARGET;}
    S->slot=0;
}
unsigned stage(unsigned tx,unsigned rx,unsigned n) {
    unsigned result=((unsigned(*)(unsigned,unsigned,unsigned))0x5e89u)(tx,rx,n);
    if(S->slot){
        volatile struct event *e=&S->row.e[S->slot-1];
        if(!e->length){e->length=n;for(unsigned i=0;i<14&&i<n;i++)e->tx[i]=U8(tx+i);}
    }
    return result;
}
static int quiet(void){return !GATE&&!ENABLED&&!PENDING&&!U8(RAM+0x878)&&!U8(RAM+0x879)&&!U8(RAM+0x87a);}
void logged_service(void){
    service();
    if(GATE)S->gate=1;
    if(!S->gate||!S->row.count||S->failed||S->cursor>=ROWS)return;
    if(!quiet()){S->quiet=0;return;}
    if(S->quiet<8){S->quiet++;return;}
    unsigned addr=FIRST+256u*S->cursor;
    if(U32(RAM+0xc0c)!=NVM||(U32(NVM+8)&0x7ffff)!=0x30800||
       !(U16(NVM+0x20)&(1u<<(addr>>13)))||!(U8(NVM+0x14)&1)||(U16(NVM+0x18)&0x1c))return;
    for(unsigned i=0;i<256;i+=4)if(U32(addr+i)!=0xffffffffu){S->cursor++;return;}
    if(!S->session)S->session=S->cursor+1;
    S->row.magic=MAGIC;S->row.sequence=S->cursor;S->row.session=S->session;
    uint32_t hash=2166136261u;
    for(unsigned i=0;i<64;i++)if(i!=1)hash=(hash^U32(RAM+0x1004+4*i))*16777619u;
    S->row.hash=hash;
    if(!quiet()){S->quiet=0;return;}
    S->failed=1;
    if(((int(*)(void*,unsigned,const volatile void*,unsigned))0x6851u)((void*)(RAM+0xbfc),addr,&S->row,256))return;
    if((U16(NVM+0x18)&0x1c)||!(U8(NVM+0x14)&1))return;
    for(unsigned i=0;i<256;i+=4)if(U32(addr+i)!=U32(RAM+0x1004+i))return;
    S->cursor++;S->row.count=0;S->row.omitted=0;S->quiet=0;S->failed=0;
}
