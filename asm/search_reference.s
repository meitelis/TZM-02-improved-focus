.syntax unified
.cpu cortex-m0plus
.thumb
.text
.global search_reference
.thumb_func
/* Offline hypothesis: only for another observed 0x1008 request in mode 18,
 * after an idle full-extension move with reference zero. No new movement
 * is started here. The original code still selects its own endpoint.
 * Cached position is NOT guaranteed fresh; no release authorization. */
search_reference:
    push {r4,lr}
    ldr r0, =0x20000ac2
    ldrh r4, [r0]
    cmp r4, #0
    bne done
    ldr r0, =0x2000082c
    ldrb r1, [r0]
    cmp r1, #1
    bne done
    ldrb r1, [r0,#5]
    cmp r1, #18
    bne done
    ldr r0, =0x20000988
    ldrb r1, [r0,#1]
    cmp r1, #6
    bne done
    ldrh r1, [r0,#2]
    ldr r2, =0x1008
    cmp r1, r2
    bne done
    ldr r0, =0x20000748
    ldrb r1, [r0,#29]
    ldrb r2, [r0,#31]
    orrs r1,r2
    bne done
    ldr r1, [r0,#12]
    ldr r2, =10000
    cmp r1,r2
    bhi done
    /* Require the actual calibrated maximum to be sane and equal to the
     * prior target, and the reported position at or beyond that maximum. */
    ldr r2, =0x20000740
    ldrh r2, [r2]
    cmp r2,#0
    beq done
    lsls r2,r2,#2
    ldrh r3, [r0,#20]
    cmp r3,r2
    bne done
    cmp r1,r2
    blo done
    lsrs r4,r1,#2
done:
    mov r3,r4
    pop {r4,pc}
    .ltorg
