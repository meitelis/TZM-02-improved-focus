#ifndef TZM13_FEEDBACK_H
#define TZM13_FEEDBACK_H
#include "focus_move.h"

/* Input: 14-bit reading returned by stock 0x8D18(1), calibration
 * reference from SRAM 0x20000750, timestamp of actual acquisition.
 * Output: unscaled encoder counts, not camera command units.
 * No hardware access, no wire-protocol changes, no flash image. */
FocusSample tzm13_feedback(uint16_t reading, uint16_t reference, uint32_t sampled_ms);

/* Start a move using the already-clamped stock command and the runtime
 * bounds. All policy positions are expressed in raw encoder counts. */
bool tzm13_begin(FocusMove *move, FocusPolicy policy, int16_t command,
                 uint16_t minimum, uint16_t maximum);
#endif
