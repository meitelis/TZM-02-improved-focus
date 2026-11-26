ENTRY(service3)
sensor = 0x8d19;
shutdown = 0x8a95;
motor = 0x8c31;
save = 0x5c35;
SECTIONS {
 .service 0x5c74 : { *(.service) }
 .feedback 0x8930 : { *(.feedback) }
 .stopmode 0x8a08 : { *(.stopmode) }
 /DISCARD/ : { *(.ARM.attributes) *(.comment) }
}
