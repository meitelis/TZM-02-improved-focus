#include "predictive.h"

enum motion_advice predict_motion(struct motion_sample s,
                                  struct coast_parameters p)
{
    if (!s.valid || !s.active || !s.same_target ||
        (s.direction != 1 && s.direction != 2) ||
        s.previous < 1 || s.previous > 10000 ||
        s.position < 1 || s.position > 10000 ||
        s.target < 128 || s.target > 6528)
        return FACTORY_CONTROL;
    int32_t sign = s.direction == 1 ? 1 : -1;
    int32_t remaining = sign * (s.target - s.position);
    if (remaining <= 0)
        return TARGET_CROSSED;
    int32_t velocity = sign * (s.position - s.previous);
    if (velocity <= 0 || !p.decel_per_sample || !p.max_lead ||
        !p.max_velocity || velocity > p.max_velocity)
        return FACTORY_CONTROL;
    /* Bounded integer stopping-distance estimate; model assumes constant
     * deceleration during coast. Parameters require physical calibration. */
    uint32_t v = (uint32_t)velocity;
    uint32_t denominator = 2u * p.decel_per_sample;
    uint32_t distance = (v*v + denominator - 1u) / denominator;
    if (distance > p.max_lead)
        distance = p.max_lead;
    return (uint32_t)remaining <= distance ? CONSIDER_COAST : FACTORY_CONTROL;
}
