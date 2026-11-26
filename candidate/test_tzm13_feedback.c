#include "tzm13_feedback.h"
#include <assert.h>
#include <stddef.h>

static const FocusPolicy fixture = {2, 1, 3, 2, 14, 1};

/* Reference for 0x8930 conversion, using the stock unsigned compare. */
static uint32_t stock_preclamp(uint16_t reading, uint16_t reference)
{
    int32_t d = (int32_t)reading - reference;
    if (reference > 8191) return (uint32_t)(d < 0 ? d + 16383 : d);
    return (uint32_t)(d > 10000 ? 16383 - d : d);
}

int main(void)
{
    /* Exhaust every 14-bit reading/reference pair. A valid zero must remain
     * distinct from the original firmware's out-of-range substitution. */
    for (unsigned r = 0; r < 16384; ++r) {
        for (unsigned v = 0; v < 16384; ++v) {
            uint32_t p = stock_preclamp((uint16_t)v, (uint16_t)r);
            FocusSample s = tzm13_feedback((uint16_t)v, (uint16_t)r, 17);
            assert(s.sampled_ms == 17);
            assert(s.valid == (p <= 10000));
            if (s.valid) assert((uint32_t)s.position == p);
        }
    }
    assert(!tzm13_feedback(16384, 0, 0).valid);
    assert(!tzm13_feedback(0, 16384, 0).valid);
    assert(tzm13_feedback(100, 100, 0).valid);
    FocusMove m;
    assert(tzm13_begin(&m, fixture, 32, 32, 1632));
    assert(m.target == 128);
    FocusSample s = tzm13_feedback(400, 100, 0);
    assert(focus_update(&m, 0, &s) == FOCUS_DRIVE_DOWN);
    s = tzm13_feedback(99, 100, 1); /* Stock would substitute zero. */
    assert(!s.valid);
    assert(focus_update(&m, 1, &s) == FOCUS_VERIFY);
    for (unsigned t = 2; t < 14; ++t) {
        s = tzm13_feedback(99, 100, t);
        assert(focus_update(&m, t, &s) == FOCUS_VERIFY);
    }
    assert(focus_update(&m, 14, NULL) == FOCUS_INCOMPLETE);
    assert(tzm13_begin(&m, fixture, 32, 32, 1632));
    for (unsigned t = 0; t < 3; ++t) {
        s = tzm13_feedback(228, 100, t);
        assert(focus_update(&m, t, &s) == FOCUS_VERIFY);
    }
    s = tzm13_feedback(228, 100, 3);
    assert(focus_update(&m, 3, &s) == FOCUS_REACHED);
    assert(!tzm13_begin(&m, fixture, 31, 32, 1632));
    assert(!tzm13_begin(&m, fixture, 1633, 32, 1632));
    assert(!tzm13_begin(&m, fixture, 32, 100, 32));
    assert(!tzm13_begin(&m, fixture, 32, 0, 2501));
    return 0;
}
