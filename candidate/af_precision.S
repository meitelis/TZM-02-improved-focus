/* Build each part with clang --target=arm-none-eabi -mcpu=cortex-m0plus
 * -D SERVICE, TARGET or FEEDBACK (without the space after -D), then link
 * using the addresses and symbols in AF-PRECISION-TEST.md. */
.syntax unified
.cpu cortex-m0plus
.thumb
.section .text,"ax"
.thumb_func
.global start
start:
#if defined(SERVICE)
push {r4,r5,r6,lr}
ldr r5,[pc,#0x12c]
ldrb r0,[r5,#4]
cmp r0,#0
beq tail
movs r0,#0
strb r0,[r5,#4]
ldr r4,motion
ldrb r0,[r5]
cmp r0,#0
bne service
ldrb r0,[r4,#31]
cmp r0,#0
beq service
bl checked_read
bne stop
service:
ldrh r1,[r4,#12]
ldrh r2,[r5,#30]
subs r2,r1,r2
strh r2,[r4,#16]
strh r1,[r5,#30]
bl driver
bl arrival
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
movs r0,#0
str r0,[r4,#96]
stop:
bl shutdown
tail:
adds r5,#252
ldrb r0,[r5,#16]
cmp r0,#0
beq done
movs r0,#0
strb r0,[r5,#16]
bl save
done:
pop {r4,r5,r6,pc}
checked_read:
push {r5,r6,r7,lr}
ldr r5,[r4,#12]
ldrh r6,[r4,#6]
bl sample
ldr r1,[r4,#12]
cmp r0,r1
beq read_done
str r5,[r4,#12]
strh r6,[r4,#6]
read_done:
pop {r5,r6,r7,pc}
.align 2
motion: .word 0x20000748
#elif defined(TARGET)
push {r4,r5,r6,lr}
mov r5,r0
ldr r4,motion
ldrb r0,[r4,#31]
cmp r0,#0
bne target
ldr r0,gate
ldrb r0,[r0]
cmp r0,#0
bne target
bl checked
bne done
target:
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
#elif defined(FEEDBACK)
push {r4,r5,r6,lr}
movs r0,#1
bl sensor
ldr r4,base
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
asrs r1,r0,#2
strh r1,[r4,#14]
pop {r4,r5,r6,pc}
invalid:
movs r1,#0x27
ldrb r2,[r4,r1]
cmp r2,#0
beq done
mov r5,r0
movs r2,#0
str r2,[r4,#104]
bl shutdown
mov r0,r5
done:
pop {r4,r5,r6,pc}
.balign 4
base: .word 0x20000740
midpoint: .word 8191
limit: .word 10000
wrap: .word 16383
#else
#error "Choose exactly one section"
#endif
