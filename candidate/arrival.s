.syntax unified
.cpu cortex-m0plus
.thumb
.section .text,"ax",%progbits
.global arrival
.thumb_func
arrival:
    ldr r2, base
    movs r3, #0x27
    ldrb r0, [r2, r3]
    cmp r0, #0
    bne check                  /* active: never trust cached latch */
    movs r3, #0x2c
    ldrb r0, [r2, r3]
    cmp r0, #0
    bne ret                    /* preserve inactive latched stop */
    movs r3, #0x24
    ldrb r3, [r2, r3]
    cmp r3, #0
    bne check                  /* inactive, non-idle direction */
    movs r0, #1                /* preserve stock idle direction */
    b ret
check:
    movs r0, #0
    movs r1, #28
    ldrsh r1, [r2, r1]
    ldr r3, [r2, #20]
    subs r1, r1, r3
    adds r1, #4                /* experimental position tolerance */
    cmp r1, #8
    bhi ret
    movs r1, #24
    ldrsh r1, [r2, r1]
    cmp r1, #0                /* experimental: no measured delta */
    bne ret
    movs r0, #1
ret:
    bx lr
    .balign 4
base:
    .word 0x20000740
