#include "feedback_guard.h"
__attribute__((section(".text.guard_service"),used))
void guard_service(void)
{
    /* Only intercept a due, report-gated control service. Keep the factory
     * idle calibration-save path and the gate semantics. */
    if(U8(0x2000082cu) && U8(0x20000830u)) {
        if(!feedback_valid()) {
            U8(0x20000830u)=0;
            abort_feedback();
            return;
        }
        resync_feedback();
    }
    ((void (*)(void))0x5c75u)();
}
