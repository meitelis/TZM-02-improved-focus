#include "feedback_guard.h"
__attribute__((section(".text.guard_arrival"),used))
unsigned guard_arrival(void)
{
    if(!feedback_valid()) {
        abort_feedback();
        return 0;
    }
    resync_feedback();
    unsigned result=((unsigned (*)(void))0x8a09u)();
    if(result==1 && ENABLED==1 && PENDING==1 &&
       ((U8(0x20000764u)==1 && POS>=TARGET) ||
        (U8(0x20000764u)==2 && POS<=TARGET)))
        ((void (*)(void))0x8a95u)();
    return result;
}
