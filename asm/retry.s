.syntax unified
.cpu cortex-m0plus
.thumb
.text
.global retry
.thumb_func
retry:
    push {r4,lr}
    ldr r4,=0x8931
    blx r4
    ldr r1,=10000
    cmp r0,r1
    bls done
    blx r4
done:
    pop {r4,pc}
    .ltorg
