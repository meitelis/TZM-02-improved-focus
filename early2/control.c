#include "../src/feedback_guard.h"

#define RAM 0x20000000u
#define NVM 0x41004000u
#define FIRST 0x14000u
#define ROWS 128u
#define MAGIC 0x324a4145u
enum event_type { REQUEST=1, REVERSAL, INVALID, CROSSING, STABLE, TIMEOUT };

struct event {
    uint8_t kind, mode;
    uint16_t phase, raw, reference, position, target;
    uint8_t rx_prefix[8];
    uint16_t staged_length;
    uint8_t staged_prefix[8];
};
struct row {
    uint32_t magic, hash;
    uint16_t sequence, session, count, omitted;
    struct event events[8];
};
struct state {
    struct row row;
    uint16_t cursor, session, previous;
    uint8_t settling, quiet_count, failed, request_slot;
    uint16_t staged_length;
    uint8_t staged_prefix[8];
};
#define S ((volatile struct state *)(RAM+0x1004))
_Static_assert(sizeof(struct row)==256, "flash row size");
_Static_assert(0x1004+sizeof(struct state)<=0x1300, "qualified RAM extent");
static int active(void) { return ENABLED || PENDING; }

static void record(unsigned kind) {
    /* A pending row thus proves that the communication gate was seen open
       before the subsequent quiet window, as on the physical row probe. */
    if (!U8(RAM+0x82c) || S->failed || S->cursor >= ROWS) return;
    unsigned i = S->row.count;
    if (i==8) {
        i=7; /* Keep the first seven and the latest event. */
        if (S->row.omitted!=65535) S->row.omitted++;
    } else S->row.count++;
    volatile struct event *e=&S->row.events[i];
    e->kind=kind;
    e->mode=U8(RAM+0x831);
    e->phase=U16(RAM+0x82e);
    e->raw=U16(RAM+0x748);
    e->reference=U16(RAM+0x750);
    e->position=POS;
    e->target=TARGET;
    e->staged_length=0;
    S->request_slot=(kind==REQUEST || kind==REVERSAL) ? i+1 : 0;
    for (unsigned j=0;j<8;j++) e->rx_prefix[j]=U8(RAM+0x988+j);
}

void receive(void) {
    S->staged_length=0;
    S->request_slot=0;
    ((void (*)(void))0x55e5u)();
    if (S->request_slot) {
        volatile struct event *e=&S->row.events[S->request_slot-1];
        e->staged_length=S->staged_length;
        for (unsigned i=0;i<8;i++) e->staged_prefix[i]=S->staged_prefix[i];
    }
    S->request_slot=0;
}

unsigned stage(unsigned tx, unsigned rx, unsigned n) {
    unsigned result=((unsigned (*)(unsigned,unsigned,unsigned))0x5e89u)(tx,rx,n);
    if (!S->staged_length) {
        S->staged_length=n;
        for (unsigned i=0;i<8 && i<n;i++) S->staged_prefix[i]=U8(tx+i);
    }
    return result;
}

static int usable(void) {
    if (feedback_valid()) {
        resync_feedback();
        return 1;
    }
    if (!RESYNC) record(INVALID);
    S->settling=0;
    abort_feedback();
    return 0;
}

void request(int32_t units) {
    S->settling=0;
    if (!usable()) return;
    unsigned kind=REQUEST;
    uint16_t age=AGE;
    int preserve=0;
    if (active() && units>=32 && units<=1632) {
        unsigned next=(unsigned)units*4;
        preserve=ENABLED && PENDING && next==TARGET && !VELOCITY && POS==HISTORY;
        if ((TARGET<POS && next>POS) || (TARGET>POS && next<POS)) {
            kind=REVERSAL;
            U32(RAM+0x780)=0;
            U32(RAM+0x784)=0;
            U32(RAM+0x788)=0;
            U32(RAM+0x7a8)=0;
        }
    }
    ((void (*)(int32_t))0x8a49u)(units);
    if (preserve) AGE=age;
    record(kind);
}

unsigned arrival(void) {
    if (!usable()) return 0;
    if (S->settling && !active()) {
        if (POS==S->previous) {
            S->settling=0;
            LATCH=1;
            record(STABLE);
            return 1;
        }
        S->previous=POS;
        LATCH=0;
        return 0;
    }
    unsigned result=((unsigned (*)(void))0x8a09u)();
    unsigned direction=U8(RAM+0x764);
    if (result==1 && ENABLED==1 && PENDING==1 &&
        ((direction==1 && POS>=TARGET) || (direction==2 && POS<=TARGET))) {
        ((void (*)(void))0x8a95u)();
        S->previous=POS;
        S->settling=1;
        LATCH=0;
        record(CROSSING);
        return 0;
    }
    return result;
}

static int quiet(void) {
    return !U8(RAM+0x82c) && !active() && !U8(RAM+0x878) &&
           !U8(RAM+0x879) && !U8(RAM+0x87a);
}
static void flush(void) {
    if (!S->row.count || S->failed || S->cursor>=ROWS) return;
    if (!quiet()) { S->quiet_count=0; return; }
    if (S->quiet_count<8) { S->quiet_count++; return; }
    unsigned addr=FIRST+256u*S->cursor;
    if (U32(RAM+0xc0c)!=NVM || (U32(NVM+8)&0x7ffff)!=0x30800 ||
        !(U16(NVM+0x20)&(1u<<(addr>>13))) || !(U8(NVM+0x14)&1) ||
        (U16(NVM+0x18)&0x1c)) return;
    for (unsigned i=0;i<256;i+=4) if (U32(addr+i)!=0xffffffffu) {
        S->cursor++; /* Includes torn rows. Never rewrite an occupied row. */
        return;
    }
    if (!S->session) S->session=S->cursor+1;
    S->row.magic=MAGIC;
    S->row.sequence=S->cursor;
    S->row.session=S->session;
    uint32_t hash=2166136261u;
    for (unsigned i=0;i<64;i++)
        if (i!=1) hash=(hash^U32(RAM+0x1004+4*i))*16777619u;
    S->row.hash=hash;
    if (!quiet()) { S->quiet_count=0; return; }
    S->failed=1;
    if (((int (*)(void*,unsigned,const volatile void*,unsigned))0x6851u)(
            (void*)(RAM+0xbfc),addr,&S->row,256)) return;
    if ((U16(NVM+0x18)&0x1c) || !(U8(NVM+0x14)&1)) return;
    for (unsigned i=0;i<256;i+=4)
        if (U32(addr+i)!=U32(RAM+0x1004+i)) return;
    S->cursor++;
    S->row.count=0;
    S->row.omitted=0;
    S->quiet_count=0;
    S->failed=0;
}
void service(void) {
    if (U8(RAM+0x82c) && U8(RAM+0x830) && !usable()) {
        U8(RAM+0x830)=0;
        return;
    }
    unsigned running=active();
    ((void (*)(void))0x5c75u)();
    if (running && !active() && AGE==50) record(TIMEOUT);
    flush();
}
