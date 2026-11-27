.syntax unified
.cpu cortex-m0plus
.thumb
.section .text,"ax"
.global retry
.thumb_func
retry:
    /* Called only from the foreground encoder/report update at 0x5d80.
       Do not change calibration or other callers of the stock reader. */
    push {r4,lr}
    ldr r4,stock_sample
    blx r4
    ldr r1,valid_max
    cmp r0,r1
    bls done
    blx r4
 done:
    pop {r4,pc}
.balign 4
stock_sample: .word 0x8931
valid_max: .word 10000
