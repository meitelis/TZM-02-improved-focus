.syntax unified
.cpu cortex-m0plus
.thumb
.text
.global timeout
.thumb_func
timeout:
    ldr r3,=0x200007a8
    movs r2,#0
    str r2,[r3]
    ldr r3,=0x8a95
    bx r3
    .ltorg
