ENTRY(probe_service)
SECTIONS {
 . = 0xfb00;
 .text : { *(.text.probe) *(.text*) *(.rodata*) }
 .data : { *(.data*) }
 .bss : { *(.bss*) *(COMMON) }
 /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) *(.note*) }
}
ASSERT(SIZEOF(.text)<=0x400,"probe outside verified lower extent")
ASSERT(SIZEOF(.data)==0 && SIZEOF(.bss)==0,"unexpected allocation")
