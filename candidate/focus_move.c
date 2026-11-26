#include "focus_move.h"
#include <stddef.h>

void focus_begin(FocusMove *m, FocusPolicy policy, int16_t target)
{
    *m = (FocusMove){ .policy = policy, .target = target, .action = FOCUS_VERIFY };
    if (!policy.dwell_ms || !policy.max_sample_age_ms ||
        policy.deadline_ms <= policy.dwell_ms)
        m->action = FOCUS_INCOMPLETE;
}

static void stop_for_feedback(FocusMove *m)
{
    m->action = FOCUS_VERIFY;
    m->have_window = false;
}

static bool quiet_window(FocusMove *m, FocusSample s)
{
    if (m->have_window) {
        if (s.position < m->low) m->low = s.position;
        if (s.position > m->high) m->high = s.position;
    }
    if (!m->have_window || (int32_t)m->high - m->low > m->policy.stable_span) {
        m->low = m->high = s.position;
        m->window_start_ms = s.sampled_ms;
        m->have_window = true;
        return false;
    }
    return s.sampled_ms - m->window_start_ms >= m->policy.dwell_ms;
}

FocusAction focus_update(FocusMove *m, uint32_t now_ms, const FocusSample *sample)
{
    if (m->action == FOCUS_REACHED || m->action == FOCUS_INCOMPLETE)
        return m->action;
    if (now_ms >= m->policy.deadline_ms)
        return m->action = FOCUS_INCOMPLETE;

    /* Silence or a gap breaks the evidence of settling, even when the next
     * sample happens to be equal to the previous one. */
    if (m->have_sample && now_ms - m->last_sample_ms > m->policy.max_sample_age_ms)
        stop_for_feedback(m);
    if (sample == NULL)
        return m->action;
    if (sample->sampled_ms > now_ms ||
        (m->have_sample && sample->sampled_ms <= m->last_sample_ms))
        return m->action;
    m->last_sample_ms = sample->sampled_ms;
    m->have_sample = true;
    if (!sample->valid || now_ms - sample->sampled_ms > m->policy.max_sample_age_ms) {
        stop_for_feedback(m);
        return m->action;
    }

    int32_t lower = (int32_t)m->target - m->policy.tolerance;
    int32_t upper = (int32_t)m->target + m->policy.tolerance;
    int32_t position = sample->position;
    if ((m->action == FOCUS_DRIVE_UP && position < lower) ||
        (m->action == FOCUS_DRIVE_DOWN && position > upper))
        return m->action;

    if (m->action != FOCUS_VERIFY)
        stop_for_feedback(m);
    if (!m->drove && (position < lower || position > upper)) {
        m->drove = true;
        m->have_window = false;
        return m->action = position < lower ? FOCUS_DRIVE_UP : FOCUS_DRIVE_DOWN;
    }
    if (!quiet_window(m, *sample))
        return m->action;
    if (m->low >= lower && m->high <= upper)
        return m->action = FOCUS_REACHED;
    if (m->high < lower || m->low > upper) {
        if (m->corrections >= m->policy.correction_limit)
            return m->action = FOCUS_INCOMPLETE;
        ++m->corrections;
        m->have_window = false;
        return m->action = position < lower ? FOCUS_DRIVE_UP : FOCUS_DRIVE_DOWN;
    }
    /* A window straddling the acceptance boundary needs fresh evidence. */
    m->have_window = false;
    return m->action;
}
