#include "focus_move.h"
#include <assert.h>
#include <stddef.h>

/* Synthetic fixtures only. No measured TZM-02 tuning values. */
static const FocusPolicy fixture = {
    .tolerance = 2, .stable_span = 1, .dwell_ms = 3,
    .max_sample_age_ms = 2, .deadline_ms = 14, .correction_limit = 1
};

static FocusAction feed(FocusMove *m, unsigned t, int16_t p)
{
    FocusSample s = {p, t, true};
    return focus_update(m, t, &s);
}

static void overshoot(int sign)
{
    FocusMove m;
    FocusAction forward = sign == 1 ? FOCUS_DRIVE_UP : FOCUS_DRIVE_DOWN;
    FocusAction reverse = sign == 1 ? FOCUS_DRIVE_DOWN : FOCUS_DRIVE_UP;
    focus_begin(&m, fixture, 100);
    assert(feed(&m, 0, 100 - sign * 20) == forward);
    assert(feed(&m, 1, 100 + sign * 4) == FOCUS_VERIFY);
    assert(feed(&m, 2, 100 + sign * 8) == FOCUS_VERIFY);
    assert(feed(&m, 4, 100 + sign * 8) == FOCUS_VERIFY);
    assert(feed(&m, 5, 100 + sign * 8) == reverse);
    assert(feed(&m, 6, 100 + sign) == FOCUS_VERIFY);
    assert(feed(&m, 8, 100) == FOCUS_VERIFY);
    assert(feed(&m, 9, 100) == FOCUS_REACHED);
}

int main(void)
{
    FocusMove m;
    overshoot(1);
    overshoot(-1);

    /* Stalled drive: elapsed deadline must never be arrival. */
    focus_begin(&m, fixture, 100);
    for (unsigned t = 0; t < 14; ++t)
        assert(feed(&m,t,80) == FOCUS_DRIVE_UP);
    assert(feed(&m,14,80) == FOCUS_INCOMPLETE);

    /* One crossing sample, duplicated observations, and a sensor dropout. */
    focus_begin(&m, fixture, 100);
    assert(feed(&m,0,80) == FOCUS_DRIVE_UP);
    assert(feed(&m,1,100) == FOCUS_VERIFY);
    FocusSample repeated = {100,1,true};
    assert(focus_update(&m,3,&repeated) == FOCUS_VERIFY);
    assert(focus_update(&m,4,NULL) == FOCUS_VERIFY);
    assert(feed(&m,5,100) == FOCUS_VERIFY);
    assert(feed(&m,7,100) == FOCUS_VERIFY);
    assert(feed(&m,8,100) == FOCUS_REACHED);

    /* New command clears the prior verdict. An invalid reading stops drive.
     * A delayed or out-of-order sample cannot restore an old verdict. */
    focus_begin(&m, fixture, 60);
    assert(feed(&m,0,100) == FOCUS_DRIVE_DOWN);
    FocusSample invalid = {60,1,false};
    assert(focus_update(&m,1,&invalid) == FOCUS_VERIFY);
    FocusSample old = {60,0,true};
    assert(focus_update(&m,2,&old) == FOCUS_VERIFY);
    assert(focus_update(&m,14,NULL) == FOCUS_INCOMPLETE);

    /* A second overshoot after the allowed correction is a failed move. */
    focus_begin(&m, fixture, 100);
    assert(feed(&m,0,50) == FOCUS_DRIVE_UP);
    for (unsigned t = 1; t < 4; ++t) assert(feed(&m,t,110) == FOCUS_VERIFY);
    assert(feed(&m,4,110) == FOCUS_DRIVE_DOWN);
    for (unsigned t = 5; t < 8; ++t) assert(feed(&m,t,90) == FOCUS_VERIFY);
    assert(feed(&m,8,90) == FOCUS_INCOMPLETE);

    /* Crossing the tolerance boundary cannot accumulate a quiet in-band dwell. */
    focus_begin(&m, fixture, 100);
    assert(feed(&m,0,50) == FOCUS_DRIVE_UP);
    for (unsigned t = 1; t < 14; ++t)
        assert(feed(&m,t,(int16_t)(102 + t % 2)) == FOCUS_VERIFY);
    assert(focus_update(&m,14,NULL) == FOCUS_INCOMPLETE);
    return 0;
}
