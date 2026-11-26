#ifndef TZM02_FOCUS_MOVE_H
#define TZM02_FOCUS_MOVE_H

#include <stdbool.h>
#include <stdint.h>

/* Standalone supervisor. No I/O and no camera-protocol mapping. */
typedef enum {
    FOCUS_DRIVE_UP, FOCUS_DRIVE_DOWN, FOCUS_VERIFY, FOCUS_REACHED, FOCUS_INCOMPLETE
} FocusAction;

typedef struct {
    uint16_t tolerance;          /* Maximum absolute position error, encoder counts */
    uint16_t stable_span;        /* Maximum peak-to-peak range over a quiet window */
    uint32_t dwell_ms;
    uint32_t max_sample_age_ms;
    uint32_t deadline_ms;
    uint8_t correction_limit;
} FocusPolicy;

typedef struct {
    int16_t position;
    uint32_t sampled_ms;         /* Monotonic elapsed time since this target began */
    bool valid;
} FocusSample;

typedef struct {
    FocusPolicy policy;
    int16_t target, low, high;
    uint32_t last_sample_ms, window_start_ms;
    uint8_t corrections;
    bool have_sample, have_window, drove;
    FocusAction action;
} FocusMove;

void focus_begin(FocusMove *m, FocusPolicy policy, int16_t target);
/* Call periodically even without a new sample (pass NULL). Every action except
 * DRIVE_UP/DOWN means drive off. Only REACHED represents verified arrival. */
FocusAction focus_update(FocusMove *m, uint32_t now_ms, const FocusSample *sample);

#endif
