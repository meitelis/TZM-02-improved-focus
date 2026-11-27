.syntax unified
.cpu cortex-m0plus
.thumb
.text
.thumb_func
on_sample:
 push {r4,r5,r6,lr}
 mov r4,r0
 ldr r3,arrival
 blx r3
 cmp r0,#1
 bne done
 ldr r1,valid
 cmp r4,r1
 bhi done
 ldr r3,mode
 ldrb r1,[r3]
 cmp r1,#16
 bne done
 ldr r2,base
 ldr r3,gate
 ldrb r1,[r3]
 cmp r1,#0
 beq done
 movs r1,#36
 ldrb r1,[r2,r1]
 cmp r1,#0
 bne done
 ldrb r1,[r2,#31]
 cmp r1,#0
 beq done
 ldrh r6,[r2,#20]
 ldr r5,limits
 ldrh r3,[r5]
 lsls r3,r3,#2
 cmp r6,r3
 bhs done
 ldrh r1,[r5,#2]
 lsls r1,r1,#2
 cmp r6,r1
 bls done
 adds r1,#128
 cmp r6,r1
 beq done
 ldrb r1,[r2,#28]
 subs r1,#1
 cmp r1,#1
 bhi done
 ldr r2,pwm
 ldr r3,[r2,#8]
 cmp r3,#0
 bne done
 cmp r1,#0
 bne negative
 cmp r4,r6
 bls done
 ldr r1,[r2,#0x44]
 cmp r1,#0
 bne done
 ldr r1,[r2,#0x48]
 b check_power
negative:
 cmp r4,r6
 bhs done
 ldr r1,[r2,#0x48]
 cmp r1,#0
 bne done
 ldr r1,[r2,#0x44]
check_power:
 cmp r1,#0
 beq done
 ldr r3,poweroff
 blx r3
 movs r0,#1
done:
 pop {r4,r5,r6,pc}
.balign 4
arrival: .word 0x8a09
valid: .word 10000
mode: .word 0x20000831
base: .word 0x20000748
poweroff: .word 0x8a95
pwm: .word 0x42002000
gate: .word 0x2000082c
limits: .word 0x20000740
