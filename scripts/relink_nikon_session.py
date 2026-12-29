"""An opt-in, volatile mode-10 color experiment for the offline z6ii machine.

No modified firmware or flash file is produced. Link into the synthetic boot
spacer in the emulator only, not a location in either Nikon master.
"""
from hashlib import sha256
from pathlib import Path
import struct
import subprocess
from unittest.mock import patch

import relink_nikon_direct as direct
import relink_nikon_native_avc as codec

ORIGIN = 0x10020000
EXT = 0x1001f000
CHOICE = EXT + 0x100
# module size, SHA, arithmetic instruction before the live frame link, modeled sink,
# live 3300, 1688 and 16BF. Addresses are virtual in the running machine.
LANES = (
    (38750138, 'bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4',
     0x103217ea, 0xc1d01800, 0xc256142c, 0xc253daa8, 0xc253db84),
    (38637882, 'cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b',
     0x10320e76, 0xc1cfed80, 0xc255e780, 0xc253ae00, 0xc253aedc),
)


def jump(pc, target):
    """Thumb B.W T4: signed halfword displacement with complemented J bits."""
    delta = target - (pc+4)
    if delta & 1 or not -(1 << 24) <= delta < (1 << 24):
        raise ValueError('branch range')
    s, i1, i2 = [(delta >> n) & 1 for n in (24, 23, 22)]
    return struct.pack('<HH', 0xf000 | s << 10 | (delta >> 12 & 1023),
                       0x9000 | (1 ^ i1 ^ s) << 13 | (1 ^ i2 ^ s) << 11 | (delta >> 1 & 2047))


def extension(i):
    """Only R0 (the original destination) is scratch. The original CMP follows the link."""
    _, _, pc, sink, link, log, hlg = LANES[i]
    words, failures, literals = [], [], []

    def address(a):
        literals.append((len(words), a))
        words.append(0)  # ldr r0, [pc, literal]

    def equal(value):
        words.append(0x2800 | value)  # cmp r0, #imm8
        failures.append(len(words))
        words.append(0)               # bne original

    address(CHOICE)
    words.append(0x7800)              # ldrb r0, [r0]
    decision = EXT+2*len(words)
    equal(1)
    words.append(0x4640)              # mov r0, r8
    equal(10)
    words.append(0x7b60)              # ldrb r0, [r4, #13]
    equal(10)
    for cell in (sink, link, log, hlg):
        address(cell)
        words.append(0x7800 if cell == sink else 0x6800)
        equal(0)
    # Primary display only, FHD, eligibility predicate, ordinary depth/log/HLG word.
    for op, offset, value in ((0xf8d6, 0xac, 1), (0xf8b6, 0xd6, 1920),
                              (0xf8b6, 0xd8, 1080), (0xf8d6, 0x46c, 1)):
        words.extend([op, offset])
        if value > 255:
            words += [0xf5b0, 0x6ff0 if value == 1920 else 0x6f87]
            failures.append(len(words))
            words.append(0)
        else:
            equal(value)
    words.extend([0xf506, 0x5030, 0xf890, 0xe5])  # add.w r0,r6,#0x2c00 ; ldrb.w r0,[r0,#0xe5]
    equal(1)
    store = EXT+len(words)*2
    words.extend([0xf886, 0x046e])    # strb.w r0, [r6, #0x46e]
    resume = EXT+len(words)*2
    for pos in failures:
        words[pos] = 0xd100 | (len(words)-pos-2)
    # The displaced arithmetic word is relocated from the live image at boot.
    words.extend([0, 0])
    words.extend(struct.unpack('<HH', jump(resume+4, pc+4)))
    if len(words) % 2:
        words.append(0xbf00)
    for pos, value in literals:
        words[pos] = 0x4800 | ((len(words)*2-((pos*2+4) & ~3)) // 4)
        words.extend([value & 65535, value >> 16])
    return struct.pack('<%dH' % len(words), *words), (decision, store, resume)


BOARD = 'hw/arm/z6ii.c'
EXPECTED = '3492c7d4a74f16749eadce693dbcb2087998222fd455de64d2b8625fa2fabcc8'
RUNTIME = br'''
static void session_off(void *opaque)
{
    uint8_t *choice = opaque;
    fprintf(stderr, "SW43 %lld %d 0\n", (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), *choice);
    *choice = 0;
}

/* After loading the unmodified synthetic image; before either CPU runs. No flash I/O. */
static void session_init(MemoryRegion *image)
{
    const char *arm = getenv("LAB_SESSION43");
    if (!arm || !getenv("Z6II_XQD")) {
        return;
    }
    bool older = !g_strcmp0(getenv("LAB_LANE"), "162");
    bool modified = !strcmp(arm, "M0") || !strcmp(arm, "M1") || !strcmp(arm, "M2");
    bool enabled = !strcmp(arm, "K") || !strcmp(arm, "M1") || !strcmp(arm, "M2");
    if ((!older && g_strcmp0(getenv("LAB_LANE"), "170")) || getenv("LAB_DIRECT42") ||
        g_strcmp0(getenv("LAB_DDC"), "sham") || getenv("LAB_EARLY_HPD") ||
        (!modified && strcmp(arm, "A") && strcmp(arm, "K"))) {
        error_report("invalid session controls");
        exit(1);
    }
    uint8_t *ram = memory_region_get_ram_ptr(image);
    uint8_t *module = ram + 0x20000, *body = ram + 0x1f000, *choice = ram + 0x1f100;
    size_t size = older ? @size1 : @size0, offset = older ? @off1 : @off0;
    uint8_t *entry = module + offset;
    static const uint8_t ext[2][132] = { @ext0, @ext1 };
    static const uint8_t redirect[2][4] = { @jump0, @jump1 };
    g_autofree char *before = g_compute_checksum_for_data(G_CHECKSUM_SHA256, module, size);
    if (strcmp(before, older ? "@hash1" : "@hash0") || memcmp(body, (uint8_t[257]){0}, 257)) {
        error_report("unexpected boot spacer or EG module");
        exit(1);
    }
    /* Digest the complete guest module excluding exactly the displaced word. */
    g_autoptr(GChecksum) other = g_checksum_new(G_CHECKSUM_SHA256);
    g_checksum_update(other, module, offset);
    g_checksum_update(other, entry + 4, size - offset - 4);
    if (modified) {
        memcpy(body, ext[older], sizeof(ext[0]));
        memcpy(body + 104, entry, 4);
        memcpy(entry, redirect[older], 4);
    }
    g_autofree char *after = g_compute_checksum_for_data(G_CHECKSUM_SHA256, module, size);
    g_autofree char *block = g_compute_checksum_for_data(G_CHECKSUM_SHA256, body, 132);
    g_autoptr(GChecksum) check = g_checksum_new(G_CHECKSUM_SHA256);
    g_checksum_update(check, module, offset);
    g_checksum_update(check, entry + 4, size - offset - 4);
    if (strcmp(g_checksum_get_string(check), g_checksum_get_string(other))) {
        error_report("unexpected color experiment footprint");
        exit(1);
    }
    fprintf(stderr, "IN43 %s %d %d %zu %s %s %s %s\n", arm, modified,
            !!getenv("LAB_EVERY43"), offset, before, after, block, g_checksum_get_string(check));
    *choice = enabled;
    fprintf(stderr, "SW43 0 0 %d\n", *choice);
    if (!strcmp(arm, "M2")) {
        timer_mod(timer_new_ms(QEMU_CLOCK_VIRTUAL, session_off, choice), 41000);
    }
}

'''


def machine():
    code = RUNTIME
    for i, (size, h, pc, *_) in enumerate(LANES):
        block, sites = extension(i)
        assert len(block) == 132 and sites[2] == EXT+104
        values = dict(size=size, off=pc-ORIGIN, hash=h, ext=block, jump=jump(pc, EXT))
        for key, value in values.items():
            text = '{'+','.join(map(str, value))+'}' if isinstance(value, bytes) else str(value)
            code = code.replace(f'@{key}{i}'.encode(), text.encode())
    return code


def sites(i):
    read = [v-0x13c*i for v in (0x102751f8, 0x102751fc, 0x102755fc, 0x10275600)]
    writer = (0x1035584a, 0x1035490e)[i]
    copy = (0x1030678a, 0x10305f52)[i]
    return (LANES[i][2], *extension(i)[1], *read, writer, writer+4, copy, copy+4)


def observation():
    # Passive instruction probes only. Keep the existing register and link records intact.
    parts = []
    for i in (0, 1):
        for j, pc in enumerate(sites(i)):
            base = 'r[6]' if j < 4 else 'r[0]' if j < 8 else 'r[4]-0xac' if j < 10 else 'r[5]'
            parts.append(f'if (older == {i} && site == {pc:#x}) {{ seq = {j}; cfg = {base}; }}')
    return br'''
        {
            int seq = -1;
            cfg = 0;
            '''+'\n            '.join(parts).encode()+br'''
            if (seq >= 0 && cfg >= 0xc0000000 && cfg < 0xcfffd000) {
                uint32_t obj = seq < 4 ? r[4] : seq < 8 ? r[5] : 0;
                fprintf(stderr, "FW43 %d %x %x %x %x %x %x %x %x %x %x %x %x %x %x\n",
                        seq, site, cpu->cpu_index, obj, obj ? RD(obj) : 0, cfg, RD(cfg+0x46c),
                        RD(cfg+0x2ce5)&255, RD(cfg+0xac), RD(cfg+0xd6), r[0], r[1], r[2],
                        r[14], seq >= 10 ? RD(r[6]+0x46c) : 0);
            }
        }
'''


def build():
    mode, base = direct.mode, direct.producer.base
    probe = mode.routes.display.cadence.probe
    old_build, old_relink = mode.build, base.relink

    def link():
        path = base.OUT/BOARD
        marker = b'static void load_flash('
        src = probe.edit((Path('..')/BOARD).read_bytes(), marker, machine()+marker)
        call = b'    load_flash(as, flash);\n\n    MemoryRegion *sram'
        path.write_bytes(probe.edit(src, call, call.replace(b'\n\n', b'\n    session_init(image);\n\n')))
        avc = base.OUT/'hw/arm/expeed6_h264.c'
        data = base.pinned('/patch/nikon-native-avc.patch', codec.PATCH)
        subprocess.run(['patch', '-p1', '-F0'], cwd=base.OUT, input=data, check=True)
        src = base.pinned(avc, 'f12a8d844e6ebda23b3f39aacd8faa6e8848479a2a7bc64b873a872841a1b929')
        src = probe.edit(src, b'    if (frame) {\n        uint32_t offsets',
                         b'    if (frame && getenv("LAB_EVERY43")) {\n        uint32_t offsets')
        # Diagnostic dumps use an independent namespace for the second manual clip.
        at = b'g_autofree char *file = g_strdup_printf("/out/input-%u.bin", s->frames);'
        avc.write_bytes(probe.edit(src, at, br'''static unsigned clip;
        if (!s->frames) {
            clip++;
        }
        g_autofree char *file = g_strdup_printf(clip == 1 ? "/out/input-%u.bin" :
                                                "/out/second/input-%u.bin", s->frames);'''))
        with patch.multiple(base, FILES=(*base.FILES, BOARD), EXPECTED=EXPECTED):
            old_relink()

    def observer(arm):
        # Pull just the non-writing stage-40 observers into the matrix build.
        prior = mode.samples(arm)
        start = prior.index(b'                if (!ref && site ==')
        end = prior.index(b'                fprintf(stderr, "MC40 %s', start)
        clean = observation()+prior[:start]+prior[end:]
        if b'LAB_DIRECT42' in clean or b'rw_debug' in clean or b'DR42' in clean:
            raise ValueError('legacy external input present')
        pcs = tuple(tuple(a)+sites(i) for i, a in enumerate(probe.POINTS))
        with patch.object(mode, 'samples', return_value=clean), patch.object(probe, 'POINTS', pcs):
            old_build(arm)

    with patch.object(base, 'relink', link), patch.object(mode, 'build', observer):
        direct.build(matrix=True)


if __name__ == '__main__':
    build()
