ENTRY(trace_rx)
SECTIONS {
 . = 0xf900; .guard : { *(.text.guard) }
 . = 0xf958; .erased : { *(.text.erased) }
 . = 0xf994; .active : { *(.text.active) }
 . = 0xfa10; .text : { *(.text.rx) *(.text.tx) *(.text.service) *(.text*) }
 /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) *(.note*) }
}
ASSERT(SIZEOF(.guard)<=0x40,"guard overlaps V2 retry")
ASSERT(SIZEOF(.erased)<=0x28,"erase check overlaps V2 timeout fix")
ASSERT(SIZEOF(.active)<=0x2c,"active overlaps V2 position fix")
ASSERT(SIZEOF(.text)<=0x1f0,"code overlaps log")
