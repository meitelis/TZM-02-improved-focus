ENTRY(arrival)
SECTIONS {
 . = 0xfa10;
 .text : { *(.text*) *(.rodata*) }
 .data : { *(.data*) }
 .bss : { *(.bss*) *(COMMON) }
 /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) *(.note*) }
}
ASSERT(. <= 0xff00, "code exceeds verified lower flash extent")
ASSERT(SIZEOF(.data)==0 && SIZEOF(.bss)==0, "unexpected RAM allocation")
