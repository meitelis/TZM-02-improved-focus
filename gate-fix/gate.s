.syntax unified
.cpu cortex-m0plus
.thumb
.section .text,"ax"
.global gate
.thumb_func
gate:
    /* Entry 0x5174: r3 is the stock reporting gate pointer. */
    ldrb r3,[r3]
    cmp r3,#0
    bne open_gate
    ldr r3, motion
    ldrb r2,[r3,#29] /* pending */
    ldrb r3,[r3,#31] /* enabled */
    orrs r2,r3
    beq idle
    /* Run the original feedback-only phase calculation, NOT send. */
    ldr r0, refresh_resume
    bx r0
open_gate:
    movs r1,#10
    ldr r0, open_resume
    bx r0
idle:
    ldr r0, idle_resume
    bx r0
.balign 4
motion: .word 0x20000748
refresh_resume: .word 0x518f
open_resume: .word 0x517d
idle_resume: .word 0x51a1
