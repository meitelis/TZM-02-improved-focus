.syntax unified
.cpu cortex-m0plus
.thumb
.section .text.early_arrival,"ax",%progbits
.global early_arrival
.type early_arrival,%function
.thumb_func
early_arrival:
    push {r4,lr}
    ldr r3, =0x8a09
    blx r3
    mov r4, r0
    cmp r0, #1
    bne done
    ldr r3, =0x20000748
    ldrb r0, [r3,#31]
    cmp r0, #1
    bne done
    ldrb r0, [r3,#29]
    cmp r0, #1
    bne done
    ldr r0, [r3,#12]
    cmp r0, #0
    beq done
    ldr r2, =10000
    cmp r0, r2
    bhi done
    ldrh r1, [r3,#20]
    ldrb r2, [r3,#28]
    cmp r2, #1
    beq positive
    cmp r2, #2
    bne done
    cmp r0, r1
    bhi done
    b shutdown
positive:
    cmp r0, r1
    blo done
shutdown:
    ldr r3, =0x8a95
    blx r3
done:
    mov r0, r4
    pop {r4,pc}
    .ltorg
.size early_arrival, .-early_arrival
