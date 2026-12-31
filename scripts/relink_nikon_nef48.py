"""Read-only observers for the private route47 preview build."""
from pathlib import Path
from unittest.mock import patch
import subprocess

import build_nikon_route47 as plugin
import relink_nikon_route47_preview as preview
from nikon_route47_model import sub

RAW = 'hw/arm/expeed6_raw.c'
MEM = 'system/physmem.c'
PINS = {
    RAW: 'caf1c4d1cae7007dcb2c0d9ba8d01c69a5b249145e853fbe25f7c19e34b3c13a',
    MEM: 'f87e9fc9c6fb3c4dfd11f423503f52613c106b6fad01fab5f66c1954a3e5fa99',
    'hw/arm/nef_model.c': 'c82c9b403f61ba8d0876804315f97f38f6305ce08e9b9822c7f6cc4fd0e957aa',
}
SITES = (
    ('post48', 0x103b7bc0, 0x103b6e64),
    ('dispatch48', 0x103b7a36, 0x103b6cda),
    ('driver48', 0x103b260e, 0x103b18b2),
    ('start48', 0x103b25f0, 0x103b1894),
    ('irq48', 0x103b2424, 0x103b16c8),
    ('return48', 0x103b7ac0, 0x103b6d64),
    ('item48', 0x103bf8d4, 0x103beb38),
)
CPU = r"""
    unsigned n48 = 1u << qemu_plugin_mem_size_shift(info);
    if ((a < 0xed0eac00 && a+n48 > 0xeaa20000) ||
        (a >= 0xd1007000 && a < 0xd100f000)) {
        fprintf(stderr, "N48 cpu %u %x %x %u\n", cpu, (unsigned)(uintptr_t)pc, (unsigned)a, n48);
    }
"""
# Forward the existing callbacks once. Hash bytes actually handed off, not
# a second view of a buffer after the job.
PROBE = r"""
#define TIME48 ((long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL))
typedef struct {
    AddressSpace *as;
    GChecksum *sum;
    uint64_t next, dst;
    unsigned rows, pitch, errors, writes;
} Tap48;

static void read48(void *opaque, uint64_t addr, void *buf, size_t n)
{
    Tap48 *t = opaque;
    mipu_mem_read(t->as, addr, buf, n);
    g_checksum_update(t->sum, buf, n);
    t->errors += addr != t->next || n != t->pitch;
    t->next += n;
    t->rows++;
}

static void write48(void *opaque, uint64_t addr, const void *buf, size_t n)
{
    Tap48 *t = opaque;
    t->errors += addr != t->dst;
    t->writes++;
    mipu_mem_write(t->as, addr, buf, n);
    g_autofree char *hash = g_compute_checksum_for_data(G_CHECKSUM_SHA256, buf, n);
    fprintf(stderr, "N48 out %lld %x %zu %s\n", TIME48, (unsigned)addr, n, hash);
}
"""
JOB = r"""
            Tap48 tap = { .as = s->as, .sum = g_checksum_new(G_CHECKSUM_SHA256),
                          .next = j.src, .dst = j.dst, .pitch = j.spitch };
            fprintf(stderr, "N48 job %lld %x %x %u %u %u %d %u %u %d %x %x %u\n",
                    TIME48, (unsigned)j.src, (unsigned)j.dst, j.spitch, j.w, j.h,
                    j.bits, j.limit, j.pred0, j.lossy, r[0x188/4], r[0x18c/4], r[0x198/4]);
            long n = nef_model_encode_lossless(&j, (MipuMem){ &tap, read48, write48 });
            fprintf(stderr, "N48 done %lld %ld %u %u %u %s\n", TIME48, n,
                    tap.rows, tap.writes, tap.errors, g_checksum_get_string(tap.sum));
            g_checksum_free(tap.sum);
"""
DMA = r"""
    if ((addr < 0xed0eac00 && len && addr + len > 0xeaa20000) ||
        (addr < 0xd2700000 && len && addr + len > 0xd1800000)) {
        long long now48 = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
        if (now48 >= 33800000000LL) {
            fprintf(stderr, "N48 dma %lld %llu %llu %u\n", now48,
                    (unsigned long long)addr, (unsigned long long)len, (unsigned)result);
        }
    }
"""


def models(base, original=preview.model.models):
    names = original(base)
    text = {p: base.pinned(Path('..') / p, digest).decode() for p, digest in PINS.items()}
    key = 'static void rawb_done('
    raw = sub(text[RAW], key, PROBE + key)
    raw = sub(raw, '    s->status |= 0x100;', r'''    s->status |= 0x100;
    fprintf(stderr, "N48 signal %lld %u\n", TIME48, s->reg[0x198/4]);''')
    raw = sub(raw, 'long n = nef_model_encode_lossless(&j, (MipuMem){ s->as, mipu_mem_read, mipu_mem_write });', JOB)
    (base.OUT/RAW).write_text(raw)
    (base.OUT/MEM).parent.mkdir(exist_ok=True)
    (base.OUT/'system/trace.h').write_bytes(Path('../system/trace.h').read_bytes())
    src = text[MEM]
    i = src.index('MemTxResult address_space_write(')
    j = src.index('    return result;', i)
    (base.OUT/MEM).write_text(src[:i] + '#include "qemu/timer.h"\n' + src[i:j] + DMA + src[j:])
    return *names, RAW, MEM


def build():
    with patch.object(plugin, 'SITES', plugin.SITES + SITES), patch.object(plugin, 'WATCH', CPU + plugin.WATCH):
        text = plugin.source()
    key = 'if (pc < 0x10020000 || pc >= 0x12400000) continue;'
    text = sub(text, key, 'if (!((pc >= 0xd1004000 && pc < 0xd1006000) || '
                         '(pc >= 0x10020000 && pc < 0x12400000))) continue;')
    b = preview.b
    pin = b.pinned

    def verify(path, digest):
        if str(path) == '/out/qemu-system-arm':
            return Path(path).read_bytes()
        return pin(path, digest)

    with patch.object(preview.model, 'models', models), patch.object(b, 'pinned', verify):
        preview.build()
    src = b.OUT/'n48.c'
    src.write_text(text)
    flags = subprocess.check_output(['pkg-config', '--cflags', '--libs', 'glib-2.0'], text=True).split()
    subprocess.run(['cc', '-Wall', '-Werror', '-fPIC', '-shared', '-O2', '-I/tools',
                    '-I/opt/qemu-9.1.0/include', str(src), '-o', str(b.OUT/'n48.so'), *flags], check=True)


if __name__ == '__main__':
    build()
