.syntax unified
.cpu cortex-m0plus
.thumb
.section .feedback,"ax",%progbits
.global feedback
.thumb_func
feedback:
    push {r4,lr}
    movs r0,#1
    bl sensor
    ldr r4,fb_base
    strh r0,[r4,#8]
    ldrh r1,[r4,#16]
    subs r0,r0,r1
    sxth r0,r0
    ldr r2,midpoint
    cmp r1,r2
    bls low_ref
    cmp r0,#0
    bge validate
    ldr r2,wrap
    adds r0,r0,r2
    b validate
low_ref:
    ldr r2,limit
    cmp r0,r2
    ble validate
    ldr r2,wrap
    subs r0,r2,r0
validate:
    ldr r2,limit
    cmp r0,r2
    bhi invalid
    str r0,[r4,#20]
    asrs r0,r0,#2
    strh r0,[r4,#14]
    movs r0,#1
    pop {r4,pc}
invalid:
    movs r1,#0x25
    ldrb r0,[r4,r1]
    cmp r0,#0
    beq invalid_return
    bl shutdown
    movs r0,#0
    movs r1,#0x2c
    strb r0,[r4,r1]
invalid_return:
    movs r0,#0
    pop {r4,pc}
    .balign 4
fb_base: .word 0x20000740
midpoint: .word 8191
limit: .word 10000
wrap: .word 16383

.section .service,"ax",%progbits
.global service3
.thumb_func
service3:
    push {r4-r6,lr}
    ldr r5,flags
    ldrb r0,[r5,#4]
    cmp r0,#0
    beq rest
    movs r0,#0
    strb r0,[r5,#4]
    ldr r4,base
    ldrh r1,[r4,#12]
    ldrh r2,[r5,#30]
    subs r2,r1,r2
    strh r2,[r4,#16]
    strh r1,[r5,#30]
    ldrb r0,[r4,#29]  /* pending: independent of drive-enable */
    cmp r0,#0
    beq idle
    bl feedback
    cmp r0,#0
    beq rest
    ldrh r0,[r4,#32]
    cmp r0,#50
    bhs expired
    ldr r6,previous
    ldr r1,[r4,#12]
    ldrh r2,[r4,#20]
    subs r2,r2,r1
    adds r2,#4
    cmp r2,#8
    bhi drive
    ldrb r0,[r4,#31]
    cmp r0,#0
    bne pause
    ldrh r2,[r6,#44]
    cmp r1,r2
    beq arrived
pause:
    strh r1,[r6,#44]
    movs r0,#2
    bl stopmode
    b advance
drive:
    lsrs r2,r2,#31
    adds r2,#1
    movs r3,#28
    strb r2,[r4,r3]
    bl resume
advance:
    ldrh r0,[r4,#32]
    adds r0,#1
    strh r0,[r4,#32]
    b rest
arrived:
    movs r0,#1
expired: /* timeout retains counter >=50, never mode 1 or 2 */
    bl stopmode
    b rest
idle:
    bl motor
rest:
    bl service_rest
    .balign 4
flags: .word 0x2000082c
base: .word 0x20000748
previous: .word 0x20000940

.section .stopmode,"ax",%progbits
.global stopmode
.thumb_func
stopmode:
    push {r5,lr}
    mov r5,r0
    bl shutdown
    cmp r5,#1
    beq mode_done
    movs r0,#0
    movs r1,#36
    strb r0,[r4,r1]
    cmp r5,#2
    bne mode_done
    movs r0,#1
    strb r0,[r4,#29] /* keep pending, drive remains disabled */
mode_done:
    pop {r5,pc}

/* Tail of service3: returns through service3's saved frame, never to BL. */
.thumb_func
service_rest:
    ldr r3,saveflag
    ldrb r0,[r3]
    cmp r0,#0
    beq done
    movs r0,#0
    strb r0,[r3]
    bl save
 done:
    pop {r4-r6,pc}
    .balign 4
saveflag: .word 0x20000938

.thumb_func
resume:
    movs r0,#1
    strb r0,[r4,#31]
    b motor
