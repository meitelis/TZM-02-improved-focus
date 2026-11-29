ENTRY(trace_rx)
SECTIONS { . = 0xfa10; .text : { *(.text.rx) *(.text.service) *(.text*) } /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) *(.note*) } }
ASSERT(SIZEOF(.text) <= 0x1f0, "payload overlaps log")
