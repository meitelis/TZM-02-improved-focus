#include "tzm13_feedback.h"

FocusSample tzm13_feedback(uint16_t reading, uint16_t reference, uint32_t sampled_ms)
{
    FocusSample s = { .sampled_ms = sampled_ms };
    if (reading > 0x3fffu || reference > 0x3fffu)
        return s;
    /* Mirror 0x893C..0x8980 up to the invalid-to-zero substitution.
     * Preserve the observed 0x3fff wrap constant, not an assumed 0x4000. */
    int32_t p = (int32_t)reading - reference;
    if (reference > 0x1fffu) {
        if (p < 0) p += 0x3fff;
    } else if (p > 10000) {
        p = 0x3fff - p;
    }
    if (p < 0 || p > 10000)
        return s;
    s.position = (int16_t)p;
    s.valid = true;
    return s;
}

bool tzm13_begin(FocusMove *move, FocusPolicy policy, int16_t command,
                 uint16_t minimum, uint16_t maximum)
{
    /* Stock 0x8A50 multiplies the command by four. Reject inconsistent
     * bounds and values outside the decoded feedback range. */
    if (minimum > maximum || maximum > 2500u || command < 0 ||
        (uint16_t)command < minimum || (uint16_t)command > maximum) {
        focus_begin(move, policy, 0);
        move->action = FOCUS_INCOMPLETE;
        return false;
    }
    focus_begin(move, policy, (int16_t)(command * 4));
    return move->action != FOCUS_INCOMPLETE;
}
