.syntax unified
.cpu cortex-m0plus
.thumb
.text
.global bound_pid
.thumb_func
/* Offline counterfactual, factory PID calculation and output unchanged on
 * this invocation. Bound ONLY the accumulated state passed to the next tick.
 * Verified stock PID: divisor 200, maximum output magnitude 1280.
 * A saturated motor command must not accumulate unbounded excess history.
 * No use in released firmware until physical dynamics are assessed. */
bound_pid:
    push {r4,lr}
    mov r4,r0
    ldr r3,=0x8d61
    blx r3
    ldr r1,[r4,#52]
    ldr r2,=256000
    cmp r1,r2
    ble negative
    str r2,[r4,#52]
    b done
negative:
    rsbs r2,r2,#0
    cmp r1,r2
    bge done
    str r2,[r4,#52]
done:
    pop {r4,pc}
    .ltorg
