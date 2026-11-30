#include "feedback_guard.h"
/* Offline-only experiment: on a valid new target crossing the measured
 * position while a previous command is still active, discard old PID error
 * and integral history. Keep measured velocity, requested target and all
 * original motor gains, speed map, current/output limits and stock dispatch. */
__attribute__((used,section(".text.reversal_reset")))
void reversal_reset(int32_t units)
{
    if(ENABLED && PENDING && feedback_valid()) {
        unsigned low=U16(0x20000742u),high=U16(0x20000740u);
        if(units>=0 && (unsigned)units>=low && (unsigned)units<=high && high<=2500u) {
            int32_t old_delta=(int32_t)TARGET-(int32_t)POS;
            int32_t new_delta=4*units-(int32_t)POS;
            if((old_delta>0 && new_delta<0)||(old_delta<0 && new_delta>0)) {
                U32(0x20000780u)=0;
                U32(0x20000784u)=0;
                U32(0x20000788u)=0;
                U32(0x200007a8u)=0;
            }
        }
    }
    ((void(*)(int32_t))0x8a49u)(units);
}
