/* Experimental due-service feedback guard plus bounded diagnostic; no protocol or PWM changes. */
#include <stdint.h>
#define U8(a) (*(volatile uint8_t *)(a))
#define U16(a) (*(volatile uint16_t *)(a))
#define U32(a) (*(volatile uint32_t *)(a))
#define RAM 0x20000000u
#define B (RAM+0x1000)
#define RX (RAM+0x988)
#define M (RAM+0x748)
#define LOG 0xfdc0u
#define SIZE 320u
#define RESYNC U8(B+SIZE)
#define MODE (RAM+0x831)
struct event {
 uint8_t rx[18],tx[8];
 uint16_t pos,target,ref,phase,txlen;
 uint8_t rawlen,mode,stages,flags;
};
struct capture {
 uint32_t magic,version,armed,hash,done,pre,post,rx_count,periodic_count,
          headers[3],orphan,stage_total,idle,next,slot,post_exact,post_search,post_other;
 uint16_t ep_pos,ep_target,stop_pos,stop_target;
 uint8_t first_report[8],last_report[8];
 uint32_t header_stage,reserved[3];
 struct event events[5];
};
_Static_assert(sizeof(struct event)==40,"event");
_Static_assert(sizeof(struct capture)==SIZE,"capture");
#define T ((volatile struct capture*)B)
static unsigned active(void){return U8(M+29)|U8(M+31);}
static void copy(volatile uint8_t *d,const volatile uint8_t *s,unsigned n){
 for(unsigned i=0;i<n;i++)d[i]=s[i];
}
static unsigned movement_header(void){
 if(U8(RX)!=0x55||U8(RX+2)!=1||U8(RX+3)!=0x7e||U8(RX+6))return 0;
 unsigned h=U8(RX+4),w=U8(RX+5);
 if(!((h==2&&w==7)||(h==3&&w==8)||(h==6&&w==6)))return 0;
 unsigned sum=0;for(unsigned i=0;i<8;i++)sum+=U8(RX+i);
 return (sum&255)?0:2*w+2;
}
__attribute__((used,section(".text.rx"))) void trace_rx(void){
 if(T->done){((void(*)(void))0x55e5)();return;}
 unsigned len=movement_header(),previous=T->next;
 T->next=0;T->header_stage=0;
 if(len&&!T->armed){T->armed=1;T->version=2;}
 if(T->armed){
  T->rx_count++;
  if(len){
   if(previous)T->orphan++;
   T->next=len;
   if(T->armed==2)T->headers[(len-14)>>1]++;
  }else if(previous){
   unsigned n,slot;
   if(T->armed==1){n=T->pre++;slot=n?1:0;}
   else{
    n=T->post++;
    if(n==0)slot=2;
    else{unsigned ring=T->reserved[0];slot=3+ring;T->reserved[0]=ring^1;}
    if(previous==16)T->post_exact++;
    else if(previous==18)T->post_search++;
    else T->post_other++;
   }
   volatile struct event *e=&T->events[slot];
   e->rawlen=previous;e->mode=U8(MODE);e->pos=U32(M+12);
   e->ref=U16(RAM+0xac2);e->phase=U16(RAM+0x82e);
   e->stages=0;e->txlen=0;
   /* Buffer tail may be stale; rawlen and txlen define the recorded extents. */
   copy(e->rx,(const volatile uint8_t*)RX,18);
   T->slot=slot+1;
  }
 }
 ((void(*)(void))0x55e5)();
 if(T->slot){
  volatile struct event *e=&T->events[T->slot-1];
  e->target=U16(M+20);e->flags=active();T->slot=0;
 }
 if(T->next&&!T->header_stage){T->next=0;T->orphan++;}
}
__attribute__((used,section(".text.stage"))) unsigned trace_stage(unsigned tx,unsigned rx,unsigned n){
 unsigned ret=((unsigned(*)(unsigned,unsigned,unsigned))0x5e89)(tx,rx,n);
 unsigned slot=T->slot;
 if(slot){
  volatile struct event *e=&T->events[slot-1];
  if(e->stages)e->stages=2;
  else{e->stages=1;if(slot>2)T->stage_total++;e->txlen=n;copy(e->tx,(const volatile uint8_t*)tx,n<8?n:8);}
 }else if(T->next==n&&rx==RX)T->header_stage=1;
 return ret;
}
__attribute__((used,section(".text.periodic"))) int trace_periodic(unsigned a,const uint8_t *p,unsigned n){
 if(T->armed==2&&!T->done&&n==42){
  if(!T->periodic_count)copy(T->first_report,p,8);
  copy(T->last_report,p,8);T->periodic_count++;
 }
 return ((int(*)(unsigned,const uint8_t*,unsigned))0x69f9)(a,p,n);
}
__attribute__((used,section(".text.service"))) void trace_service(void){
 unsigned due=U8(RAM+0x830);
 /* Identical predicate and reset/resync state as the qualified service guard,
    but no arrival or request interception. Guard remains enabled after save. */
 if(due&&U8(RAM+0x82c)){
  unsigned raw=U16(M),ref=U16(M+8);
  unsigned norm=raw>=ref?raw-ref:raw+16383u-ref;
  if(raw>16383u||ref>16383u||norm>10000u||U32(M+12)!=norm){
   U8(RAM+0x830)=0;
   if(active())((void(*)(void))0x8a95)();
   U8(M+36)=0;
   U32(RAM+0x780)=0;U32(RAM+0x784)=0;U32(RAM+0x788)=0;U32(RAM+0x7a8)=0;
   U16(M+16)=0;RESYNC=1;
   if(!T->done){
    T->reserved[2]++;
    if(T->armed<2){T->version=2;T->armed=2;T->ep_pos=U32(M+12);T->ep_target=U16(M+20);}
   }
  }else{
   if(RESYNC){U16(RAM+0x96c)=U32(M+12);U16(RAM+0x84a)=U32(M+12);U16(M+16)=0;RESYNC=0;}
   ((void(*)(void))0x5c75)();
  }
 }else ((void(*)(void))0x5c75)();
 if(!T->armed||T->done)return;
 if(T->armed==2&&due)T->reserved[1]++;
 if(active()){T->idle=0;return;}
 unsigned pos=U32(M+12),target=U16(M+20),max=4u*U16(RAM+0x740);
 if(T->armed==1){
  if(U8(MODE)!=18||!max||target!=max||pos+128<max||pos>10000)return;
  T->armed=2;T->ep_pos=pos;T->ep_target=target;return;
 }
 if(!due)return;
 T->idle++;
 if(T->idle<200 && T->reserved[1]<400 && !(T->post_exact&&target!=T->ep_target&&T->idle>=3))return;
 if(U8(RAM+0x878))return;
 T->done=1;
 if(U32(RAM+0xc0c)!=0x41004000u || (U32(0x41004008)&0x7ffff)!=0x30800 || !(U16(0x41004020)&0x80))return;
 for(unsigned i=0;i<SIZE;i+=4)if(U32(LOG+i)!=0xffffffffu)return;
 T->stop_pos=pos;T->stop_target=target;T->magic=0x374d5a54;
 uint32_t h=2166136261u;
 for(unsigned i=0;i<SIZE/4;i++)if(i!=3)h=(h^U32(B+4*i))*16777619u;
 T->hash=h;
 ((int(*)(void*,uint32_t,const void*,uint32_t))0x6851)((void*)(RAM+0xbfc),LOG,(void*)B,SIZE);
}
