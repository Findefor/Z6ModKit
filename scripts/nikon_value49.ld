/* Offline preview scheduler. Fixed entries are in the synthetic spacer only. */
ENTRY(offer)
SECTIONS {
 . = 0x1001f400; .offer : { *(.text.offer) }
 . = 0x1001f600; .receive : { *(.text.receive) }
 . = 0x1001f800; .wait : { *(.text.wait) }
 . = 0x1001fa00; .side : { *(.text.side) }
 .text : { *(.text*) *(.rodata*) *(.data*) *(.bss*) }
 ASSERT(. < 0x10020000, "fixture spacer overflow")
 /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) }
}
