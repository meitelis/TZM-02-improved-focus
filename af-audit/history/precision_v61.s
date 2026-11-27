/* Fixed-address Cortex-M0+ replacement sections over the pinned v6 image. */
.section speed
    ldr r2, direction
    ldrb r2, [r2]
    subs r2, #1
    cmp r2, #1
    bhi zero
    mov r1, r0
    cmp r0, #0
    bge magnitude
    rsbs r0, r0, #0
magnitude:
    ldr r2, boundary
    cmp r0, r2
    bls small
    adds r2, #200
    cmp r0, r2
    bls medium
    movs r2, #200
    b limit
medium:
    movs r2, #100
    b limit
small:
    movs r2, #50
limit:
    lsrs r0, r0, #2
    cmp r0, r2
    bls sign
    mov r0, r2
sign:
    cmp r1, #0
    bge done
    rsbs r0, r0, #0
done:
    bx lr
zero:
    movs r0, #0
    bx lr
    .align 2
direction: .word 0x20000764
boundary: .word 400

.section velocity
    /* PI velocity control. Store the integral in eighths of a compare count.
       Saturate it independently so a stalled motor cannot accumulate
       unbounded drive. The v6 shutdown path clears all transient fields. */
    push {r4-r6, lr}
    ldr r4, [r0, #40]
    lsls r5, r4, #3
    ldr r2, [r0, #52]
    adds r2, r2, r1
    cmp r2, r5
    ble low
    mov r2, r5
low:
    rsbs r5, r5, #0
    cmp r2, r5
    bge store
    mov r2, r5
store:
    str r2, [r0, #52]
    lsls r1, r1, #3
    adds r2, r2, r1
    movs r3, #0
    str r3, [r0, #16]
    cmp r2, #0
    bge absolute
    rsbs r2, r2, #0
    movs r3, #1
absolute:
    lsrs r2, r2, #3
    cmp r2, r4
    bls fractional
    mov r2, r4
fractional:
    cmp r2, #128
    bhs signed_drive
    movs r5, #100
    muls r5, r2
    adds r5, #64
    lsrs r5, r5, #7
    beq signed_drive
    ldr r6, tick
    ldrh r6, [r6]
    str r6, [r0, #12]
    str r5, [r0, #16]
    movs r2, #128
signed_drive:
    mov r0, r2
    cmp r3, #0
    beq return_value
    rsbs r0, r0, #0
return_value:
    pop {r4-r6, pc}
    .align 2
tick: .word 0x2000082e

.section motor
    /* Same position-delta bookkeeping and stock output helper pairs as 8C30.
       Direct Thumb calls leave space for the foreground pulse cutoff. */
    push {r4-r6, lr}
    ldr r5, motion
    ldr r6, history
    ldrh r1, [r5, #20]
    ldrh r4, [r6, #44]
    subs r4, r1, r4
    sxth r4, r4
    strh r4, [r5, #24]
    strh r1, [r6, #44]
    movs r2, #39
    ldrb r2, [r5, r2]
    cmp r2, #0
    beq finished
    ldrh r0, [r5, #28]
    subs r0, r0, r1
    sxth r0, r0
    bl 0x8998
    subs r1, r0, r4
    mov r0, r5
    adds r0, #52
    bl 0x8d60
    str r0, [r6, #48]
    cmp r0, #0
    ble negative
    mov r4, r0
    bl 0x8af0
    mov r0, r4
    bl 0x8b90
    b finished
negative:
    rsbs r0, r0, #0
    mov r4, r0
    bl 0x8b40
    mov r0, r4
    bl 0x8be0
finished:
    pop {r4-r6, pc}
    .align 2
motion: .word 0x20000740
history: .word 0x20000940

.section poll
    /* Foreground polling always runs, including when reports are gated. */
    ldr r0, pulse_state
    ldr r2, [r0, #16]
    cmp r2, #0
    beq done
    ldr r1, timer
    ldrh r1, [r1]
    ldr r3, [r0, #12]
    subs r1, r1, r3
    bpl elapsed
    movs r3, #125
    lsls r3, r3, #4
    adds r1, r1, r3
elapsed:
    b 0x89e0
done:
    bx lr
    .align 2
pulse_state: .word 0x20000774
timer: .word 0x2000082e

.section cutoff
    cmp r1, r2
    blo done
    movs r2, #0
    str r2, [r0, #16]
    push {r4, lr}
    /* Stock tail writes zero to all four compares and pops {r4,pc}. */
    b 0x8e2e
done:
    bx lr

.section rest
    bl 0x8c8c
    ldr r3, save_flag
    ldrb r0, [r3]
    cmp r0, #0
    beq done
    movs r0, #0
    strb r0, [r3]
    bl 0x5c34
done:
    pop {r4-r6, pc}
    .align 2
save_flag: .word 0x20000938

.section service
    push {r4-r6, lr}
    ldr r5, [pc, #300] /* Stock scheduler pointer at 0x5DA4. */
    ldrb r0, [r5, #4]
    cmp r0, #0
    beq service_tail
    movs r0, #0
    strb r0, [r5, #4]
    ldr r4, motion
    /* Retain the stock scheduler's cached-position delta bookkeeping. */
    ldrh r1, [r4, #12]
    ldrh r2, [r5, #30]
    subs r2, r1, r2
    strh r2, [r4, #16]
    strh r1, [r5, #30]
    ldrb r0, [r4, #29]
    cmp r0, #0
    beq idle
    bl 0x8930
    cmp r0, #0
    beq service_tail
    ldrh r0, [r4, #32]
    cmp r0, #50
    bhs stop_move
    ldr r6, motor_history
    ldr r1, [r4, #12]
    ldrh r2, [r4, #20]
    subs r2, r2, r1
    /* Reserve one count for quantization and residual coast. */
    adds r2, #3
    cmp r2, #6
    bhi drive
    ldrb r2, [r4, #28]
    cmp r2, #3
    blo pause
    ldrh r3, [r6, #44]
    cmp r1, r3
    bne pause
    adds r2, #1
    strb r2, [r4, #28]
    cmp r2, #6
    blo advance
    movs r0, #1
stop_move:
    bl 0x8a08
    b service_tail
pause:
    strh r1, [r6, #44]
    movs r0, #2
    bl 0x8a08
    b advance
drive:
    lsrs r2, r2, #31
    adds r2, #1
    strb r2, [r4, #28]
    bl 0x89f4
advance:
    ldrh r0, [r4, #32]
    adds r0, #1
    strh r0, [r4, #32]
    b service_tail
idle:
    bl 0x8c30
service_tail:
    bl 0x8a78
    .align 2

motion: .word 0x20000748
motor_history: .word 0x20000940


