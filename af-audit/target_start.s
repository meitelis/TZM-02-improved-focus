@ Preserve the selected target. A closed-gate start from idle needs one
@ validated sample before the stock direction comparison can be trusted.
push {r4,r5,r6,lr}
mov r5,r0
ldr r4, motion
ldrb r0,[r4,#31]
cmp r0,#0
bne target
ldr r0,gate
ldrb r0,[r0]
cmp r0,#0
bne target
bl 0x5cdc
bne done
target:
@ Keep the original publish order and field widths for the motion state.
movs r2,#1
strb r2,[r4,#29]
lsls r0,r5,#2
sxth r0,r0
strh r0,[r4,#20]
strb r2,[r4,#31]
movs r3,#0
strh r3,[r4,#32]
strh r3,[r4,#34]
movs r5,#36
strb r3,[r4,r5]
ldr r1,[r4,#12]
cmp r0,r1
bgt store
adds r2,#1
cmp r0,r1
blt store
adds r2,#1
store:
strb r2,[r4,#28]
done:
pop {r4,r5,r6,pc}
.align 2
motion: .word 0x20000748
gate: .word 0x2000082c
