@ Motor service at 0x5c74. One sample per serviced, active closed-gate interval.
push {r4,r5,r6,lr}
@ Reuse the stock scheduler literal at 0x5da4, in the untouched foreground code.
ldr r5,[pc,#0x12c]
ldrb r0,[r5,#4]
cmp r0,#0
beq tail
movs r0,#0
strb r0,[r5,#4]
ldr r4, motion
ldrb r0,[r5]
cmp r0,#0
bne service
ldrb r0,[r4,#31]
cmp r0,#0
beq service
bl checked_read
bne stop
service:
@ Original sample delta, drive, crossing test, age and timeout order.
ldrh r1,[r4,#12]
ldrh r2,[r5,#30]
subs r2,r1,r2
strh r2,[r4,#16]
strh r1,[r5,#30]
bl 0x8c30
bl 0x8a08
movs r3,#36
strb r0,[r4,r3]
cmp r0,#0
bne stop
ldrb r0,[r4,#29]
cmp r0,#0
beq tail
ldrh r0,[r4,#32]
cmp r0,#50
beq deadline
adds r0,#1
strh r0,[r4,#32]
b tail
deadline:
@ Stock age 50 with a pending, unreached target. At this terminal path only,
@ discard the saturated signed output history before the existing cutoff.
movs r0,#0
str r0,[r4,#96]
stop:
bl 0x8a94
tail:
@ Original explicit save flag at scheduler base + 252 + 16.
adds r5,#252
ldrb r0,[r5,#16]
cmp r0,#0
beq done
movs r0,#0
strb r0,[r5,#16]
bl 0x5c34
done:
pop {r4,r5,r6,pc}
checked_read:
@ Shared entry 0x5cdc. Return Z on a valid conversion. Save both published
@ cache fields across a bad raw read. The final stores preserve CMP flags.
push {r5,r6,r7,lr}
ldr r5,[r4,#12]
ldrh r6,[r4,#6]
bl 0x8930
ldr r1,[r4,#12]
cmp r0,r1
beq read_done
str r5,[r4,#12]
strh r6,[r4,#6]
read_done:
pop {r5,r6,r7,pc}
.align 2
motion: .word 0x20000748

