ENTRY(menu45_init)
SECTIONS {
 . = 0xd1000000;
 .menu : { *(.text.init49) *(.text*) *(.rodata*) *(.data*) }
 .bss (NOLOAD) : { *(.bss*) *(COMMON) }
 ASSERT(. < 0xd1004000, "menu overflow")
 . = 0xd1004000;
 .rec : { *(.entry49) *(.callback) }
 ASSERT(. < 0xd1006000, "entry overflow")
 /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) }
}
