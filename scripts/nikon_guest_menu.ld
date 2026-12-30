ENTRY(menu45_init)
SECTIONS {
  . = 0xd1000000;
  .text : { *(.text.entry) *(.text*) *(.rodata*) *(.data*) }
  .bss (NOLOAD) : { *(.bss*) *(COMMON) }
  ASSERT(. < 0xd100e000, "menu state overlaps observer")
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) }
}
