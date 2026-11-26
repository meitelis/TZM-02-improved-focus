.syntax unified
.cpu cortex-m0plus
.thumb
.section .text,"ax",%progbits
.global speed
.thumb_func
speed:
    ldr r2, base
    movs r3, #36
    ldrb r3, [r2,r3]
    subs r3,#1
    cmp r3,#1
    bhi zero
    cmp r0,#0
    beq zero
    mov r1,r0
    bge magnitude
    rsbs r0,r0,#0
magnitude:
    cmp r0,#100
    bhi middle
    lsrs r0,r0,#2
    cmp r0,#2
    bhs sign
    movs r0,#2
    b sign
middle:
    movs r2,#100
    lsls r2,r2,#2
    cmp r0,r2
    bhi far
    subs r0,#100
    lsrs r0,r0,#4
    adds r0,#25
    b sign
far:
    subs r0,r0,r2
    lsrs r0,r0,#2
    adds r0,#43
    cmp r0,#140
    bls sign
    movs r0,#140
sign:
    cmp r1,#0
    bge done
    rsbs r0,r0,#0
done:
    bx lr
zero:
    movs r0,#0
    bx lr
    .balign 4
base: .word 0x20000740
