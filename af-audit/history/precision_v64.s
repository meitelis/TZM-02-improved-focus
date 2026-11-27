/* Offline: motor-off verification grace, never additional powered cycles. */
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
    cmp r0, #58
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
    bl 0x89f0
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
    cmp r0, #50
    blo allowed
    b 0x8a08
allowed:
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
