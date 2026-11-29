/* Cortex-M0+ sections assembled at their existing v1.3.0 entry points. */
/* Motion block at 0x20000748. Position +12 and target +20 use raw counts.
   Direction +28, pending +29, drive enable +31, age +32, arrival +36.
   Direction 3 marks a motor-off settling sample for the current target. */

.section service
    push {r4-r6, lr}
    ldr r5, scheduler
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
    bl FEEDBACK
    cmp r0, #0
    beq service_tail
    ldrh r0, [r4, #32]
    cmp r0, #50
    bhs stop_move
    ldr r6, motor_history
    ldr r1, [r4, #12]
    ldrh r2, [r4, #20]
    subs r2, r2, r1
    adds r2, #4
    cmp r2, #8
    bhi drive
    ldrb r2, [r4, #28]
    cmp r2, #3
    bne pause
    ldrh r2, [r6, #44]
    cmp r1, r2
    bne pause
    movs r0, #1
stop_move:
    bl STOP_MODE
    b service_tail
pause:
    strh r1, [r6, #44]
    movs r0, #2
    bl STOP_MODE
    b advance
drive:
    lsrs r2, r2, #31
    adds r2, #1
    strb r2, [r4, #28]
    bl DRIVE
advance:
    ldrh r0, [r4, #32]
    adds r0, #1
    strh r0, [r4, #32]
    b service_tail
idle:
    bl MOTOR
service_tail:
    bl SERVICE_REST
    .align 2
scheduler: .word 0x2000082c
motion: .word 0x20000748
motor_history: .word 0x20000940

.section speed
    /* Symmetric requested speed in encoder counts per motor-service interval. */
    ldr r2, motion_base
    ldrb r3, [r2, #28]
    subs r3, #1
    cmp r3, #1
    bhi zero_speed
    cmp r0, #0
    mov r1, r0
    bge magnitude
    rsbs r0, r0, #0
magnitude:
    cmp r0, #100
    bhi small_travel
    lsrs r0, r0, #2
    b signed_speed
small_travel:
    ldr r2, small_limit
    cmp r0, r2
    bhi medium_travel
    subs r0, #100
    lsrs r0, r0, #3
    adds r0, #25
    cmp r0, #50
    bls signed_speed
    movs r0, #50
    b signed_speed
medium_travel:
    subs r0, r0, r2
    cmp r0, #200
    bhi far_travel
    lsrs r0, r0, #2
    adds r0, #50
    b signed_speed
far_travel:
    /* Blend 100 -> 200 over the next 100 raw counts. */
    subs r0, #100
    cmp r0, #200
    bls signed_speed
    movs r0, #200
signed_speed:
    cmp r1, #0
    bge return_speed
    rsbs r0, r0, #0
return_speed:
    bx lr
zero_speed:
    movs r0, #0
    bx lr
    .align 2
motion_base: .word 0x20000748
small_limit: .word 400

.section stop_mode
    /* r0 = 1 verified arrival, 2 motor-off settling, otherwise abort. */
    push {r4-r6, lr}
    mov r6, r0
    bl SHUTDOWN
    ldr r4, stop_motion
    movs r0, #0
    strb r0, [r4, #28]
    ldr r5, pid_state
    str r0, [r5, #12]
    str r0, [r5, #16]
    str r0, [r5, #20]
    str r0, [r5, #52]
    cmp r6, #1
    beq stop_done
    movs r1, #36
    strb r0, [r4, r1]
    cmp r6, #2
    bne stop_done
    movs r0, #1
    strb r0, [r4, #29]
    movs r0, #3
    strb r0, [r4, #28]
stop_done:
    pop {r4-r6, pc}
    .align 2
stop_motion: .word 0x20000748
pid_state: .word 0x20000774

.section target
    /* Preserve 4x scaling. Refresh the deadline on a distinct retarget
       only after actual position change, or when starting a new move. */
    lsls r0, r0, #2
    uxth r0, r0
    ldr r3, target_motion
    ldrb r2, [r3, #29]
    cmp r2, #0
    beq reset_age
    ldrh r2, [r3, #20]
    cmp r0, r2
    beq target_done
    ldrh r2, [r3, #16]
    cmp r2, #0
    beq new_target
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

.section drive
    /* Seed the delta only on the first service after drive was disabled. */
    ldrb r2, [r4, #31]
    cmp r2, #0
    bne run_motor
    cmp r0, #0
    bne enable_motor
    strh r1, [r6, #44]
enable_motor:
    movs r2, #1
    strb r2, [r4, #31]
run_motor:
    b MOTOR

.section feedback
    /* Preserve stock encoder conversion. Hold the last usable position
       and abort pending movement when conversion lands outside 0..10000. */
    push {r4, lr}
    movs r0, #1
    bl SENSOR
    ldr r4, feedback_base
    strh r0, [r4, #8]
    ldrh r1, [r4, #16]
    subs r0, r0, r1
    sxth r0, r0
    ldr r2, midpoint
    cmp r1, r2
    bls low_reference
    cmp r0, #0
    bge validate
    ldr r2, wrap
    adds r0, r0, r2
    b validate
low_reference:
    ldr r2, limit
    cmp r0, r2
    ble validate
    ldr r2, wrap
    subs r0, r2, r0
validate:
    ldr r2, limit
    cmp r0, r2
    bhi invalid
    str r0, [r4, #20]
    asrs r0, r0, #2
    strh r0, [r4, #14]
    movs r0, #1
    pop {r4, pc}
invalid:
    movs r1, #0x25
    ldrb r0, [r4, r1]
    cmp r0, #0
    beq invalid_return
    movs r0, #0
    bl STOP_MODE
invalid_return:
    movs r0, #0
    pop {r4, pc}
    .align 2
feedback_base: .word 0x20000740
midpoint: .word 8191
limit: .word 10000
wrap: .word 16383

.section service_rest
    /* Tail called with service's original saved registers on the stack. */
    ldr r3, save_flag
    ldrb r0, [r3]
    cmp r0, #0
    beq done
    movs r0, #0
    strb r0, [r3]
    bl SAVE
done:
    pop {r4-r6, pc}
    .align 2
save_flag: .word 0x20000938

.section startup
    /* Restore the exact 44-byte record, then clear only live move flags.
       A saved profile may contain a move that was pending before power loss. */
    push {r4, lr}
    ldr r3, calibration_ram
    movs r2, #0x82
    lsls r2, r2, #7
    movs r1, #11
copy_calibration:
    ldmia r2!, {r0}
    stmia r3!, {r0}
    subs r1, #1
    bne copy_calibration
    subs r3, #44
    strb r1, [r3, #29]
    strb r1, [r3, #31]
    movs r2, #0x80
    lsls r2, r2, #9
    movs r3, #0xc0
    lsls r3, r3, #23
    str r2, [r3, #0x18]
    pop {r4, pc}
    .align 2
calibration_ram: .word 0x20000748
