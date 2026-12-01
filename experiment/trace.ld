ENTRY(trace_rx)
SECTIONS {
 . = 0xf900;
 .text : { *(.text.rx) *(.text.stage) *(.text.periodic) *(.text.service) *(.text*) *(.rodata*) }
 .data : { *(.data*) }
 .bss : { *(.bss*) *(COMMON) }
 /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) *(.note*) }
}
ASSERT(SIZEOF(.text)<=0x500,"diagnostic overlaps log")
ASSERT(SIZEOF(.data)==0 && SIZEOF(.bss)==0,"unexpected RAM allocation")
