.syntax unified
.cpu cortex-m0plus
.thumb
.section .text,"ax",%progbits
.global arrival2
.thumb_func
arrival2:
    ldr r2, base
    movs r3, #0x27
    ldrb r0, [r2, r3]
    cmp r0, #0
    bne active
    adds r3, #5
    ldrb r0, [r2, r3]
    bx lr
active:
    movs r0, #0
    movs r1, #28
    ldrsh r1, [r2, r1]
    ldr r3, [r2, #20]
    subs r1, r1, r3
    adds r1, #4
    cmp r1, #8
    bhi reset
    ldrh r1, [r2, #24]
    cmp r1, #0
    bne reset
    ldrh r1, [r2, #42]
    adds r1, #1
    strh r1, [r2, #42]
    cmp r1, #1
    bls ret
    movs r0, #1
ret:
    bx lr
reset:
    strh r0, [r2, #42]
    b ret
    .balign 4
    .org 60
base:
    .word 0x20000740
