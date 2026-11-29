#ifndef PREDICTIVE_H
#define PREDICTIVE_H
#include <stdint.h>

enum motion_advice { FACTORY_CONTROL, CONSIDER_COAST, TARGET_CROSSED };

/* Samples must be consecutive at a fixed, calibrated cadence. No autonomous
 * movement, drive modification or synthetic completion is authorized here. */
struct motion_sample {
    int32_t previous, position, target;
    uint8_t direction, valid, active, same_target;
};
struct coast_parameters {
    uint16_t decel_per_sample; /* encoder counts / sample^2 */
    uint16_t max_lead;        /* allowed early cutoff in encoder counts */
    uint16_t max_velocity;    /* plausibility bound in counts / sample */
};
enum motion_advice predict_motion(struct motion_sample s,
                                  struct coast_parameters p);
#endif
