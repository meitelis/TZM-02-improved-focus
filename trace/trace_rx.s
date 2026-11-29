.syntax unified
.cpu cortex-m0plus
.thumb
.text
.global trace_rx
.thumb_func
trace_rx:
    /* OFFLINE prototype. Replace only the foreground dispatch call's
       literal, not the DMA ISR. 64 records of 64 bytes after a 64-byte
       header. Provisional RAM reservation 0x20001000..0x20002040.
       No flash writes, no packet changes, no independent motor commands. */
    push {r4,r5,r6,r7,lr}
    sub sp,#4
    push {r0,r1,r2,r3}
    ldr r5, trace_base
    ldr r6, magic
    ldr r0,[r5]
    cmp r0,r6
    bne init
    ldr r0,[r5,#8]
    cmp r0,#1
    beq ready
init:
    movs r0,#0
    str r0,[r5,#4]
    movs r0,#1
    str r0,[r5,#8]
    str r6,[r5]
ready:
    ldr r6,[r5,#4]
    movs r0,#63
    ands r0,r6
    lsls r0,r0,#6
    adds r0,#64
    adds r4,r5,r0
    str r6,[r4,#0]
    ldr r7,motion
    ldr r0,[r7,#12]
    str r0,[r4,#8]
    ldrh r0,[r7,#20]
    strh r0,[r4,#12]
    ldr r0,[r7,#28]
    str r0,[r4,#16]
    movs r2,#36
    ldrb r0,[r7,r2]
    strb r0,[r4,#20]
    ldr r1,reference
    ldrh r0,[r1]
    strh r0,[r4,#14]
    ldr r1,scheduler
    ldrh r0,[r1,#2]
    strh r0,[r4,#4]
    ldrb r0,[r1,#5]
    strb r0,[r4,#6]
    ldrb r0,[r1]
    strb r0,[r4,#7]
    ldr r1,rx
    ldr r0,[r1,#0]
    str r0,[r4,#24]
    ldr r0,[r1,#4]
    str r0,[r4,#28]
    ldr r0,[r1,#8]
    str r0,[r4,#32]
    ldr r0,[r1,#12]
    str r0,[r4,#36]
    ldr r0,[r1,#16]
    str r0,[r4,#40]
    pop {r0,r1,r2,r3}
    ldr r3,dispatcher
    blx r3
    push {r0,r1,r2,r3}
    ldr r0,[r7,#12]
    str r0,[r4,#44]
    ldrh r0,[r7,#20]
    strh r0,[r4,#48]
    movs r2,#36
    ldrb r0,[r7,r2]
    movs r2,#50
    strb r0,[r4,r2]
    ldr r0,[r7,#28]
    str r0,[r4,#52]
    ldr r1,scheduler
    ldrb r0,[r1,#5]
    movs r2,#56
    strb r0,[r4,r2]
    ldrb r0,[r1]
    movs r2,#57
    strb r0,[r4,r2]
    adds r6,#1
    str r6,[r5,#4]
    pop {r0,r1,r2,r3}
    add sp,#4
    pop {r4,r5,r6,r7,pc}
.balign 4
trace_base: .word 0x20001000
magic: .word 0x314d5a54
motion: .word 0x20000748
reference: .word 0x20000ac2
scheduler: .word 0x2000082c
rx: .word 0x20000988
dispatcher: .word 0x55e5
