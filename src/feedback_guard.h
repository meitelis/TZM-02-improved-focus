#ifndef FEEDBACK_GUARD_H
#define FEEDBACK_GUARD_H
#include <stdint.h>
#define U8(a) (*(volatile uint8_t *)(a))
#define U16(a) (*(volatile uint16_t *)(a))
#define U32(a) (*(volatile uint32_t *)(a))
#define POS U32(0x20000754u)
#define TARGET U16(0x2000075cu)
#define PENDING U8(0x20000765u)
#define ENABLED U8(0x20000767u)
#define AGE U16(0x20000768u)
#define LATCH U8(0x2000076cu)
#define VELOCITY U16(0x20000758u)
#define HISTORY U16(0x2000096cu)
#define SERVICE_HISTORY U16(0x2000084au)
#define RESYNC U8(0x20001000u)

static inline unsigned feedback_valid(void)
{
    /* Reconstruct the stock normalized value from its raw/reference fields.
     * Zero is not by itself invalid: a genuine calibrated zero is accepted. */
    unsigned raw=U16(0x20000748u), ref=U16(0x20000750u);
    if(raw>16383u || ref>16383u) return 0;
    unsigned normalized=raw>=ref ? raw-ref : raw+16383u-ref;
    return normalized<=10000u && POS==normalized;
}
static inline void abort_feedback(void)
{
    if(ENABLED || PENDING) ((void (*)(void))0x8a95u)();
    LATCH=0;
    U32(0x20000780u)=0; /* current PID error */
    U32(0x20000784u)=0; /* previous error */
    U32(0x20000788u)=0; /* second previous error */
    U32(0x200007a8u)=0; /* incremental PID output */
    VELOCITY=0;
    RESYNC=1;
}
static inline void resync_feedback(void)
{
    if(RESYNC) {
        HISTORY=(uint16_t)POS;
        SERVICE_HISTORY=(uint16_t)POS;
        VELOCITY=0;
        RESYNC=0;
    }
}
#endif
