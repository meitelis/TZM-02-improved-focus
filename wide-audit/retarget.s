.syntax unified
.cpu cortex-m0plus
.thumb
.section .text,"ax",%progbits
.global exact_target
.thumb_func
exact_target:
 /* V2 idle-start and stock target setter. r7 holds the clamped command
    in protocol units. r4 points at the stock position cache. */
 push {r4,r5,r6,r7,lr}
 sub sp,#4
 mov r7,r0
 ldr r4,motion
 ldrb r0,[r4,#31]
 cmp r0,#0
 bne active_change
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
.balign 4
motion: .word 0x20000748
gate: .word 0x2000082c
retry: .word 0xf941
max_valid: .word 10000
target: .word 0x8a49

active_change:
 /* Repeats keep their original timing. The halfword target is stored
    in encoder counts (four counts per protocol unit). */
 lsls r0,r7,#2
 ldrh r1,[r4,#20]
 cmp r0,r1
 beq replay
 ldr r3,active_gate
 ldrb r0,[r3]
 cmp r0,#0
 beq replay
 /* One acquisition after command acknowledgement, before direction
    selection. Preserve the V2 cache unless the fresh reading strictly
    requires motion and the cached position would pick another direction.
    Equality on a moving carriage still uses the existing crossing rule. */
 ldrh r0,[r4]
 str r0,[sp]
 ldr r5,[r4,#12]
 ldrh r6,[r4,#6]
 ldr r3,sample
 blx r3
 ldr r1,active_max
 cmp r0,r1
 bhi restore_cache
 lsls r1,r7,#2
 cmp r0,r1
 beq restore_cache
 blo fresh_below
 cmp r5,r1
 bls replay
 b restore_cache
fresh_below:
 cmp r5,r1
 bhs replay
restore_cache:
 ldr r0,[sp]
 strh r0,[r4]
 str r5,[r4,#12]
 strh r6,[r4,#6]
 b replay
.balign 4
active_gate: .word 0x2000082c
sample: .word 0x8931
active_max: .word 10000
