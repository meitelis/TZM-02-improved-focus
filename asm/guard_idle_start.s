.syntax unified
.cpu cortex-m0plus
.thumb
.section .text,"ax",%progbits
.global idle_start
.thumb_func
idle_start:
 push {r4,r5,r6,r7,lr}
 sub sp,#4
 mov r7,r0
 ldr r4,motion
 ldrb r0,[r4,#31]
 cmp r0,#0
 bne replay
 ldr r3,gate
 ldrb r0,[r3]
 cmp r0,#0
 beq replay
 ldr r5,[r4,#12]
 ldrh r6,[r4,#6]
 ldr r3,retry
 blx r3
 ldr r1,max_valid
 cmp r0,r1
 bls replay
 str r5,[r4,#12]
 strh r6,[r4,#6]
 add sp,#4
 pop {r4,r5,r6,r7,pc}
replay:
 mov r0,r7
 add sp,#4
 pop {r4,r5,r6,r7}
 pop {r3}
 mov lr,r3
 ldr r3,target
 bx r3
.align 2
motion: .word 0x20000748
gate: .word 0x2000082c
retry: .word 0xf941
max_valid: .word 10000
target: .word 0xfc01
