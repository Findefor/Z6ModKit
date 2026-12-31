#if !defined(ROUTE47_SYNTHETIC_GUEST) || (LANE != 170 && LANE != 162)
#error "Only for the isolated route47 synthetic machine"
#endif
.syntax unified
.cpu cortex-a7
.thumb
/* called in the emulator instead of one LDRB in the movie selector */
push {r0-r3,r12,lr}
ldr r1,=0xd100f000
ldrb r2,[r1]
cmp r2,#1
bne return
add.w r1,r1,#0x800
ldr r2,[r1]
adds r2,#1
str r2,[r1]
str r0,[r1,#4]
ldr r2,[r0,#0x4d4]
str r2,[r1,#8]
ldr r2,[r0,#0xac]
str r2,[r1,#12]
ldr r3,[r0,#0x46c]
str r3,[r1,#16]
ldrb.w r3,[r0,#0x4d5]
cmp r3,#1
bne return
ldrb.w r3,[r0,#0x4d6]
cmp r3,#5
bne return
cmp r2,#1
bne return
movs r2,#5
str r2,[r0,#0xac]
mov.w r2,#0x10000
str r2,[r0,#0x46c]
movs r2,#0
str r2,[r0,#0xec]
ldr r2,=0x04380780
str r2,[r0,#0xf0]
ldr r2,[r1,#20]
adds r2,#1
str r2,[r1,#20]
ldr r0,[r1,#24]
cbz r0,return
movs r2,#0
str r2,[r1,#24]
ldr r3,=0xd1004001
blx r3
return:
pop {r0-r3,r12,lr}
ldrb.w r1,[r0,#0x4d5]
ldr.w pc,end47
.align 2
end47: .word BACK
.ltorg
