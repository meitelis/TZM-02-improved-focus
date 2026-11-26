.syntax unified
.cpu cortex-m0plus
.thumb
.section .text,"ax",%progbits
/* Section maps to 0x5c74. Prefix/suffix placeholders are NOT patched. */
.org 0x0a
rest:
.org 0x2e
.global service
.thumb_func
service:
    movs r3, #0x24
    strb r0, [r4, r3]
    cmp r0, #0
    bne arrival
    ldrb r3, [r4, #0x1d]
    cmp r3, #0
    beq rest
    ldrh r3, [r4, #0x20]
    cmp r3, #50
    bhs timeout
    adds r3, #1
    strh r3, [r4, #0x20]
    b rest
arrival:
    ldr r3, stop_ptr
    blx r3
    b rest
timeout:
    ldr r3, stop_ptr
    blx r3
    movs r0, #0
    movs r3, #0x24
    strb r0, [r4, r3]
    b rest
.org 0x5a
.org 0x7c
stop_ptr:
    .word 0x8a95
