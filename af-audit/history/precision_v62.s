/* Replacement sections over the exact v6.1 base. No camera protocol changes. */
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
    subs r0, r0, r2
    lsrs r0, r0, #2
    adds r0, #50
    cmp r0, #200
    bls sign
    movs r0, #200
    b sign
small:
    lsrs r0, r0, #2
    cmp r0, #50
    bls sign
    movs r0, #50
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

.section target
    /* A pending operation keeps its original service budget even on a
       distinct retarget. The next command after a terminal stop starts a
       new budget. Never reset on cached movement or oscillation. */
    lsls r0, r0, #2
    uxth r0, r0
    ldr r3, target_motion
    ldrb r2, [r3, #29]
    cmp r2, #0
    beq reset_age
    ldrh r2, [r3, #20]
    cmp r0, r2
    beq target_done
    b new_target
reset_age:
    movs r2, #0
    str r2, [r3, #32]
new_target:
    strh r0, [r3, #20]
    movs r2, #1
    strb r2, [r3, #29]
    movs r2, #0
    strb r2, [r3, #28]
    movs r1, #36
    strb r2, [r3, r1]
target_done:
    bx lr
    .align 2
target_motion: .word 0x20000748

.section settle_compare
    /* Called only in the settling phase, with the original anchor held
       unchanged. The caller still enforces the +/-3 target band. */
    ldrh r3, [r6, #44]
    subs r3, r1, r3
    adds r3, #1
    cmp r3, #2
    bx lr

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
    bl 0x8db8
    bhi pause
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


