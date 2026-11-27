/* Offline experiment; see design notes. */
.section speed
    ldr r2, direction
    ldrb r2, [r2]
    subs r2, #1
    cmp r2, #1
    bhi zero
    movs r1, r0
    bge magnitude
    rsbs r0, r0, #0
magnitude:
    movs r2, #200
    lsls r2, r2, #1
    cmp r0, r2
    bls small
    subs r0, r0, r2
    cmp r0, #200
    bhi far
    lsrs r0, r0, #1
    adds r0, #50
    movs r2, #100
    b limit
far:
    subs r0, #100
    movs r2, #200
    b limit
small:
    lsrs r0, r0, #2
    movs r2, #50
limit:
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

.section velocity
    push {r4-r6, lr}
    ldr r4, [r0, #40]
    lsls r5, r4, #3
    ldr r2, [r0, #52]
    eors r3, r2
    bpl keep_integral
    movs r2, #0
keep_integral:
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
    movs r6, #186
    ldrh r6, [r0, r6]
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
    asrs r3, r0, #31
    subs r1, r0, r4
    mov r0, r5
    adds r0, #44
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
motion: .word 0x20000748
history: .word 0x20000940


.section settle_compare
    ldrh r3, [r6, #44]
    subs r3, r1, r3
    adds r3, #1
    cmp r3, #2
    bx lr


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
    cmp r0, #50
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



