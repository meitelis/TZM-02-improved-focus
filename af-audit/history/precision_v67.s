/* Offline experiment: predictive braking and timer-enforced output lease. */
.section target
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
    str r2, [r3, #64]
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


.section stop
    push {r4-r6, lr}
    mov r6, r0
    bl 0x8a94
    ldr r4, stop_motion
    movs r0, #0
    strb r0, [r4, #28]
    ldr r5, pid_state
    str r0, [r5, #12]
    str r0, [r5, #16]
    strh r0, [r5, #22]
    str r0, [r5, #52]
    cmp r6, #1
    beq stop_done
    movs r1, #36
    strb r0, [r4, r1]
    cmp r6, #2
    beq pending
    cmp r6, #3
    bne stop_done
pending:
    movs r0, #1
    strb r0, [r4, #29]
    cmp r6, #2
    bne stop_done
    movs r0, #3
    strb r0, [r4, #28]
stop_done:
    pop {r4-r6, pc}
    .align 2
stop_motion: .word 0x20000748
pid_state: .word 0x20000774



.section service
    push {r4-r6, lr}
    ldr r5, [pc, #300] 
    ldrb r0, [r5, #4]
    cmp r0, #0
    beq service_tail
    movs r0, #0
    strb r0, [r5, #4]
    ldr r4, motion
    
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
    cmp r0, #90
    bhs stop_move
    ldr r6, motor_history
    ldr r1, [r4, #12]
    ldrh r2, [r4, #20]
    subs r2, r2, r1
    
    adds r2, #3
    cmp r2, #6
    bhi drive
    ldrb r2, [r4, #28]
    cmp r2, #3
    blo pause
    bl 0x8dbc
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
    bl 0x89ee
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






.section drive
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
    b 0x8c30

.section velocity
    push {r4-r6, lr}
    ldr r4, [r0, #40]
    lsls r5, r4, #3
    ldr r2, [r0, #52]
    eors r3, r2
    bpl keep_integral
    movs r2, #0
keep_integral:
    lsls r3, r1, #1
    adds r2, r2, r3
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
    movs r3, #6
    muls r1, r3
    adds r2, r2, r1
    movs r3, #0
    str r3, [r0, #16]
    asrs r3, r2, #31
    eors r2, r3
    subs r2, r2, r3
    lsrs r2, r2, #3
    cmp r2, r4
    bls fractional
    mov r2, r4
fractional:
    movs r6, #128
    lsls r6, r6, #1
    cmp r2, r6
    bhs signed_drive
    movs r5, #100
    muls r5, r2
    adds r5, #128
    lsrs r5, r5, #8
    str r5, [r0, #16]
    mov r2, r6
    bne signed_drive
    movs r2, #0
signed_drive:
    mov r0, r2
    eors r0, r3
    subs r0, r0, r3
    pop {r4-r6, pc}




.section motor
    push {r4-r6, lr}
    ldr r5, motion
    ldr r6, history
    ldrh r1, [r5, #12]
    ldrh r4, [r6, #44]
    subs r4, r1, r4
    sxth r4, r4
    strh r4, [r5, #16]
    strh r1, [r6, #44]
    ldrb r2, [r5, #31]
    cmp r2, #0
    beq finished
    ldrh r0, [r5, #20]
    subs r0, r0, r1
    sxth r0, r0
    bl 0x8998
    ldrh r1, [r5, #20]
    ldrh r2, [r5, #12]
    subs r1, r1, r2
    mov r2, r4
    bl 0x8c78
    subs r1, r0, r4
    mov r0, r5
    adds r0, #44
    bl 0x8d60
    str r0, [r6, #48]
    bl 0x8af0
finished:
    pop {r4-r6, pc}
    .align 2
motion: .word 0x20000748
history: .word 0x20000940

.section predict
    asrs r3, r1, #31
    eors r1, r3
    subs r1, r1, r3
    eors r2, r3
    subs r2, r2, r3
    cmp r2, #0
    ble cap
    lsls r2, r2, #1
    subs r1, r1, r2
    bpl cap
    movs r1, #0
cap:
    ldr r2, reciprocal
    muls r1, r2
    lsrs r1, r1, #18
    eors r0, r3
    subs r0, r0, r3
    cmp r0, r1
    bls signed_result
    mov r0, r1
signed_result:
    eors r0, r3
    subs r0, r0, r3
    bx lr
    .align 2
reciprocal: .word 52429

.section rest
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


.section timer
    push {r4-r6, lr}
    ldr r5, scheduler
    ldrh r4, [r5, #2]
    ldr r2, maximum
    cmp r4, r2
    beq wrap
    adds r4, #1
    b updated
wrap:
    movs r4, #0
updated:
    strh r4, [r5, #2]
    bl 0x8c08
    movs r1, #100
    mov r0, r4
    bl 0x8f60
    uxth r1, r1
    cmp r1, #0
    bne report_gate
    movs r2, #1
    strb r2, [r5, #4]
report_gate:
    ldrb r3, [r5]
    cmp r3, #0
    beq done
    movs r1, #10
    mov r0, r4
    bl 0x8f60
    uxth r1, r1
    movs r2, #1
    cmp r1, #0
    bne refresh_phase
    ldr r3, send_flag
    strb r2, [r3]
    b done
refresh_phase:
    cmp r1, #5
    bne done
    ldr r3, refresh_flag
    strb r2, [r3]
done:
    pop {r4-r6, pc}
    .align 2
scheduler: .word 0x2000082c
maximum: .word 1999
send_flag: .word 0x2000087a
refresh_flag: .word 0x20000879

.section gate
    ldr r0, iobus_clear
    ldr r1, mask
    str r1, [r0]
    ldr r0, port
    movs r1, #1
    movs r2, #0x48
    ldrb r3, [r0, r2]
    bics r3, r1
    strb r3, [r0, r2]
    adds r2, #1
    ldrb r3, [r0, r2]
    bics r3, r1
    strb r3, [r0, r2]
    adds r2, #9
    ldrb r3, [r0, r2]
    bics r3, r1
    strb r3, [r0, r2]
    adds r2, #1
    ldrb r3, [r0, r2]
    bics r3, r1
    strb r3, [r0, r2]
    bx lr
    .align 2
iobus_clear: .word 0x60000018
mask: .word 0x000c0300
port: .word 0x41004400

.section lease
    ldr r0, state
    ldrh r1, [r0, #22]
    cmp r1, #0
    beq done
    subs r1, #1
    strh r1, [r0, #22]
    bne done
    b 0x8bc0
done:
    bx lr
    .align 2
state: .word 0x20000774

.section output
    push {r4-r7, lr}
    sub sp, #4
    mov r4, r0
    ldr r5, state
    bl 0x8bc0
    movs r0, #0
    strh r0, [r5, #22]
    cmp r4, #0
    beq done
    ldrh r6, [r5, #20]
    ldr r0, budget
    cmp r6, r0
    bhs done
    subs r0, r0, r6
    ldr r7, [r5, #16]
    cmp r7, #100
    bhi done
    cmp r7, #0
    bne have_duration
    movs r7, #100
have_duration:
    cmp r7, r0
    bls duration_ok
    mov r7, r0
duration_ok:
    mov r0, r4
    movs r1, #0
    cmp r4, #0
    bge pwm_first
    rsbs r1, r4, #0
    movs r0, #0
pwm_first:
    bl 0x8dc8
    mov r0, r4
    movs r1, #0
    cmp r4, #0
    bge pwm_second
    rsbs r1, r4, #0
    movs r0, #0
pwm_second:
    bl 0x8df0
    mrs r4, primask
    cpsid i
    ldr r0, motion
    ldrb r1, [r0, #29]
    cmp r1, #0
    beq restore
    ldrb r1, [r0, #31]
    cmp r1, #0
    beq restore
    adds r6, r6, r7
    strh r6, [r5, #20]
    strh r7, [r5, #22]
    ldr r0, port
    movs r2, #0x34
    movs r1, #0x44
    strb r1, [r0, r2]
    adds r2, #5
    movs r1, #0x55
    strb r1, [r0, r2]
    movs r1, #1
    movs r2, #0x48
    ldrb r3, [r0, r2]
    orrs r3, r1
    strb r3, [r0, r2]
    adds r2, #1
    ldrb r3, [r0, r2]
    orrs r3, r1
    strb r3, [r0, r2]
    adds r2, #9
    ldrb r3, [r0, r2]
    orrs r3, r1
    strb r3, [r0, r2]
    adds r2, #1
    ldrb r3, [r0, r2]
    orrs r3, r1
    strb r3, [r0, r2]
restore:
    msr primask, r4
done:
    add sp, #4
    pop {r4-r7, pc}
    .align 2
state: .word 0x20000774
budget: .word 5000
motion: .word 0x20000748
port: .word 0x41004400

