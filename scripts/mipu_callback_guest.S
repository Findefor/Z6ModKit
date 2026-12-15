/* Freestanding ARMv7 fixture, QEMU virt with GICv2. No Nikon guest code. */
.syntax unified
.arm
.section .text
.balign 32
vectors:
    b start
    b .
    b .
    b .
    b .
    b .
    b handler
    b .
start:
    cpsid if
    adr r0, vectors
    mcr p15, 0, r0, c12, c0, 0
    isb
    ldr r4, =0x0b100000
    ldr r5, =0x08000000
    ldr r6, =0x08010000
    mov r0, #1
    str r0, [r5]
    str r0, [r6]
    strb r0, [r5, #0x863]     /* target CPU 0, INTID 99 */
    mov r0, #8
    str r0, [r5, #0x10c]      /* enable interrupt 96 + 3 */
    mov r0, #255
    str r0, [r6, #4]
    mov r8, #0
    cpsie i
    dsb
    isb
next:
    mov r0, #1
    str r0, [r4]
wait:
    wfi
    b wait
handler:
    ldr r3, [r6, #12]
    str r3, [r4, #4]          /* first observable handler marker */
    ldr r1, [r4]
    str r1, [r4, #8]
    ldr r2, =0x81000000
    ldrb r0, [r2]
    str r0, [r4, #12]
    add r2, r2, #0x1000
    ldrb r0, [r2]
    str r0, [r4, #16]
    add r2, r2, #0x1000
    ldrb r0, [r2]
    str r0, [r4, #20]
    add r2, r2, #0x1000
    ldrb r0, [r2]
    str r0, [r4, #24]
    str r1, [r4, #28]
    str r3, [r6, #16]         /* GIC end of interrupt */
    dsb
    add r8, r8, #1
    cmp r8, #3
    beq finished
    adr lr, next
    movs pc, lr
finished:
    str r8, [r4, #32]
    b .
