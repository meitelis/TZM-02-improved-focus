/* One consolidated replacement control unit, built directly against stock
 * TZM-02 v1.3.0. No recorder, transport tap, flash writer or logger state. */
#include "../src/feedback_guard.h"

#define RAM 0x20000000u
#define GATE U8(RAM+0x82c)
#define DUE U8(RAM+0x830)
#define DIRECTION U8(RAM+0x764)
#define SETTLING U8(RAM+0x1001)
#define PREVIOUS U16(RAM+0x1002)
#define FACTORY_SAMPLE ((unsigned (*)(void))0x8931u)
#define FACTORY_ARRIVAL ((unsigned (*)(void))0x8a09u)
#define FACTORY_REQUEST ((void (*)(int32_t))0x8a49u)
#define FACTORY_STOP ((void (*)(void))0x8a95u)
#define FACTORY_SERVICE ((void (*)(void))0x5c75u)

static inline int active(void) { return ENABLED || PENDING; }

static int usable(void)
{
    if (feedback_valid()) {
        resync_feedback();
        return 1;
    }
    SETTLING=0;
    abort_feedback();
    return 0;
}

/* Preserve the previously qualified transient sample retry. */
unsigned sample_retry(void)
{
    unsigned position=FACTORY_SAMPLE();
    return position>10000u ? FACTORY_SAMPLE() : position;
}

/* The original timeout clears incremental output before shutdown. */
void timeout(void)
{
    U32(RAM+0x7a8)=0;
    FACTORY_STOP();
}

void request(int32_t units)
{
    SETTLING=0;
    if (!usable()) return;
    uint16_t age=AGE;
    int preserve=0;
    if (active() && units>=32 && units<=1632) {
        unsigned next=(unsigned)units*4u;
        preserve=ENABLED && PENDING && next==TARGET && !VELOCITY && POS==HISTORY;
        if ((TARGET<POS && next>POS) || (TARGET>POS && next<POS)) {
            U32(RAM+0x780)=0;
            U32(RAM+0x784)=0;
            U32(RAM+0x788)=0;
            U32(RAM+0x7a8)=0;
        }
    }
    FACTORY_REQUEST(units);
    if (preserve) AGE=age;
}

/* Direct replacement for the stock clamped-request call site.
 * Preserve the existing idle retry and restore exactly the same fields. */
void idle_request(int32_t units)
{
    if (!ENABLED && GATE) {
        uint32_t previous=POS;
        uint16_t saved=U16(RAM+0x74e);
        if (sample_retry()>10000u) {
            POS=previous;
            U16(RAM+0x74e)=saved;
            return;
        }
    }
    request(units);
}

unsigned arrival(void)
{
    if (!usable()) return 0;
    if (SETTLING && !active()) {
#ifdef NEW_ARRIVAL_31
        /* Count feedback samples around one fixed anchor. Comparing only to
         * the previous sample would also accept a slow, continuous coast. */
        unsigned position=POS;
        unsigned anchor=PREVIOUS;
        if (position+1u < anchor || position > anchor+1u) {
            PREVIOUS=(uint16_t)position;
            SETTLING=1;
        } else if (++SETTLING >= 3) {
            SETTLING=0;
            LATCH=1;
            return 1;
        }
#else
        if (POS==PREVIOUS) {
            SETTLING=0;
            LATCH=1;
            return 1;
        }
        PREVIOUS=POS;
#endif
        LATCH=0;
        return 0;
    }
    unsigned result=FACTORY_ARRIVAL();
    unsigned direction=DIRECTION;
    if (result==1 && ENABLED==1 && PENDING==1 &&
        ((direction==1 && POS>=TARGET) || (direction==2 && POS<=TARGET))) {
        FACTORY_STOP();
        PREVIOUS=POS;
        SETTLING=1;
        LATCH=0;
        return 0;
    }
    return result;
}

void service(void)
{
    if (GATE && DUE && !usable()) {
        DUE=0;
        return;
    }
    FACTORY_SERVICE();
}
