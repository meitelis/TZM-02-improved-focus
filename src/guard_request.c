#include "feedback_guard.h"
__attribute__((section(".text.guard_request"),used))
void guard_request(int32_t units)
{
    if(!feedback_valid()) {
        abort_feedback();
        return;
    }
    resync_feedback();
    /* Keep the original timeout budget only for an active identical target
     * without measured progress. New targets and measured motion preserve
     * normal factory retarget behavior. */
    unsigned preserve=ENABLED && PENDING && units>=32 && units<=1632 &&
        TARGET==(uint32_t)units*4u && !VELOCITY && POS==HISTORY;
    uint16_t age=AGE;
    ((void (*)(int32_t))0x8a49u)(units);
    if(preserve) AGE=age;
}
