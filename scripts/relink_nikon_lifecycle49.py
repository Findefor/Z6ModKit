"""Read-only timeline for the isolated pre-byte preview. No guest IO in probes."""
import json
from pathlib import Path
import shlex
import subprocess
from unittest.mock import patch

import build_nikon_nef48_owner as owner
from nikon_route47_model import sub

monitor = owner.monitor
plugin = monitor.plugin
b = monitor.preview.b
SITES = (
    ('stailin49', 0x1034bf6e, 0x1034b04a),
    ('sheadin49', 0x1034bf3a, 0x1034b016),
    ('stail49', 0x1034bf9c, 0x1034b078),
    ('shead49', 0x1034bf6a, 0x1034b046),
    ('sdrop49', 0x1034c05c, 0x1034b138),
    ('spop49', 0x1034c0b2, 0x1034b18e),
    ('sfree49', 0x1034c23e, 0x1034b31a),
    ('sshape49', 0x10308a2a, 0x103081f2),
    ('spush49', 0x102ce4d8, 0x102ce124),
    ('sswap49', 0x102ce400, 0x102ce04c),
    ('smark49', 0x102ce408, 0x102ce054),
    ('sfr49', 0x10264484, 0x10264348),
    ('srel49', 0x10266f22, 0x10266de6),
    ('sclr49', 0x10266f26, 0x10266dea),
    ('sflag49', 0x102ce6ba, 0x102ce306),
    ('scpy49', 0x102cd760, 0x102cd3ac),
    ('sdone49', 0x102ce4a2, 0x102ce0ee),
    ('salloc49', 0x1034c30c, 0x1034b3e8),
    ('sret49', 0x1034c322, 0x1034b3fe),
    ('ssvc49', 0x1010481c, 0x101047e8),
    ('sfreeret49', 0x1010483c, 0x10104808),
    ('sheap49', 0x10118914, 0x101188e0),
    ('sa449', 0x10264492, 0x10264356),
    ('sra449', 0x10266f30, 0x10266df4),
    ('sdelta49', 0x102bf708, 0x102bf354),
    ('wcopy49', 0x102ce544, 0x102ce190),
    ('wassign49', 0x1026454e, 0x10264412),
    ('wrelease49', 0x10266edc, 0x10266da0),
    ('wclear49', 0x10266ee0, 0x10266da4),
    ('wown49', 0x10326bd6, 0x10326262),
    ('wmask49', 0x10326bea, 0x10326276),
    ('wafter49', 0x10326bee, 0x1032627a),
    ('wdispose49', 0x10326bc4, 0x10326250),
    ('wdtor49', 0x10266e5e, 0x10266d22),
    ('wone49', 0x1031e2f6, 0x1031d982),
    ('wtwo49', 0x1031e894, 0x1031df20),
    ('wbuild49', 0x10264cfc, 0x10264bc0),
    ('wdepth49', 0x10264d22, 0x10264be6),
    ('wother49', 0x10117208, 0x101171d4),
    ('wcall49', 0x10264d56, 0x10264c1a),
    ('wstatic49', 0x10264d76, 0x10264c3a),
    ('wret49', 0x102ce546, 0x102ce192),
    ('wload49', 0x102bf7a4, 0x102bf3f0),
    ('wallocret49', 0x1011891c, 0x101188e8),
)

CLOCK = r"""
/* TB-end estimate in the single-threaded icount machine. Never call
 * icount_get() mid-block or mutate the scheduler's idle remainder. */
int64_t lab49_stamp(void);
int64_t lab49_stamp(void)
{
    CPUState *c = current_cpu;
    int64_t n = 0;
    if (c && c->running) {
        int i = c->cpu_index;
        n = icount_get_executed(c);
        if (i >= 0 && i < EMU_IDLE_MAX_CPUS && emu_idle_den[i] &&
            emu_idle_num[i] != emu_idle_den[i]) {
            n = (n * emu_idle_num[i] + emu_idle_rem[i]) / emu_idle_den[i];
        }
    }
    return qatomic_read_i64(&timers_state.qemu_icount_bias) +
        icount_to_ns(qatomic_read_i64(&timers_state.qemu_icount) + n);
}
"""
RAM = r"""
static uint8_t *lab49_base;
uint64_t lab49_word(uint64_t a, unsigned n);
uint64_t lab49_word(uint64_t a, unsigned n)
{
    uint64_t value = 0;
    if (lab49_base && a >= 0xc2300000 && a < 0xc2e00000 && n <= 8) {
        memcpy(&value, lab49_base + (a - RAM_BASE), n);
    }
    return le64_to_cpu(value);
}
"""
PLUGIN = r"""
extern int64_t lab49_stamp(void);
extern uint64_t lab49_word(uint64_t, unsigned);
static uint32_t copying[2];
static void flow49(unsigned cpu, qemu_plugin_meminfo_t info, uint64_t a, void *pc)
{
    unsigned n = 1u << qemu_plugin_mem_size_shift(info);
    bool write = qemu_plugin_mem_is_store(info);
    if (!write && (cpu > 1 || !copying[cpu] || a >= copying[cpu]+0x68 ||
                   a+n <= copying[cpu])) return;
    if (!((a < 0xc2d40000 && a+n > 0xc2cf0000) ||
          (a < 0xc2cd0000 && a+n > 0xc2cc0000) ||
          (a < 0xc2360000 && a+n > 0xc235b000) ||
          (a < 0xc2378400 && a+n > 0xc2374b00))) return;
    long long t = lab49_stamp();
    if (t < 33650000000LL) return;
    struct qemu_plugin_hwaddr *hw = qemu_plugin_get_hwaddr(info,a);
    if (!hw || qemu_plugin_hwaddr_is_io(hw) || qemu_plugin_hwaddr_phys_addr(hw) != a || n > 8) {
        fprintf(stderr, "U49 %lld %u %x %x %u\n", t,cpu,(unsigned)(uintptr_t)pc,(unsigned)a,n);
        return;
    }
    fprintf(stderr, "%c49 %lld %u %x %x %u %llx\n", write?'L':'G', t, cpu,
            (unsigned)(uintptr_t)pc,(unsigned)a,n,(unsigned long long)lab49_word(a,n));
}
"""
TAG = r"""
    const char *tag = arg;
    if (!strcmp(tag,"scpy49") && cpu<2) copying[cpu]=v[1];
    if ((!strcmp(tag,"sdone49") || !strcmp(tag,"wret49")) && cpu<2) copying[cpu]=0;
    long long now = lab49_stamp();
    size_t sz = strlen(tag);
    if (sz < 2 || strncmp(tag + sz - 2, "4", 1)) return;
    if (now < 33650000000LL && tag[sz-1]=='9' && strcmp(tag, "sdelta49") &&
        strcmp(tag, "salloc49") && strcmp(tag, "sret49")) return;
    if (now >= 33650000000LL) fprintf(stderr,"T49 %lld\n",now);
"""


def instrument(src, original=monitor.preview.model.instrument):
    src = original(src)
    src = sub(src, 'static void iip_mem_read(', 'static uint64_t reads49, bytes49;\nstatic void iip_mem_read(')
    src = sub(src, '    MemTxResult status = address_space_read(opaque, addr, MEMTXATTRS_UNSPECIFIED, buf, len);',
              '    ++reads49; bytes49 += len;\n    MemTxResult status = address_space_read(opaque, addr, MEMTXATTRS_UNSPECIFIED, buf, len);')
    key = '    int rc = iip_out_run(ev, out, p);'
    return sub(src, key, '    reads49 = bytes49 = 0;\n' + key +
               '\n    fprintf(stderr, "I49 %lld %u %d %llu %llu\\n", NS47, out, p->win,'
               ' (unsigned long long)reads49, (unsigned long long)bytes49);')


def source(original=plugin.source):
    s = original()
    s = sub(s, 'static void record(', PLUGIN + '\nstatic void record(')
    key = '        qemu_plugin_register_vcpu_mem_cb(insn, record,'
    s = sub(s, key, '        qemu_plugin_register_vcpu_mem_cb(insn, flow49, QEMU_PLUGIN_CB_NO_REGS,\n'
            '                                       QEMU_PLUGIN_MEM_RW, (void *)(uintptr_t)pc);\n' + key)
    # Keep the pre-existing probes and their order. Apply filtering
    # before emitting the paired timestamp line.
    key = '    fprintf(stderr, "FC %u'
    return sub(s, key, TAG + key)


def relink(original=b.relink):
    path = b.OUT/'hw/arm/z6ii.c'
    key = '    memory_region_add_subregion(sysmem, RAM_BASE, ram);'
    text = sub(path.read_text(), key, key + '\n    lab49_base = memory_region_get_ram_ptr(ram);')
    path.write_text(sub(text, '#include "z6ii.h"', '#include "z6ii.h"\n' + RAM))
    if 'uint64_t lab49_word(' not in path.read_text():
        raise ValueError('missing RAM observation')
    name = '../accel/tcg/icount-common.c'
    base = b.pinned(Path(name), '7c4611df141dfdaa0e29c72261dfa1521d44874050cd78de37ca6fef6752c9d7')
    clock = b.OUT/'clock49.c'
    clock.write_bytes(base + CLOCK.encode())
    comp, = [c for c in json.loads(Path('compile_commands.json').read_text()) if c['file'] == name]
    cc = shlex.split(comp['command'])
    dst = str(b.OUT/'clock49.o')
    subprocess.run(cc[:cc.index('-MD')]+['-I../accel/tcg', '-o', dst, '-c', str(clock)], check=True)
    run = subprocess.run

    def observe(argv, **kwargs):
        if argv[:3] == ['cc', '-o', '/out/qemu-system-arm']:
            argv = list(argv)
            if argv.count(comp['output']) != 1:
                raise ValueError('clock link')
            argv[argv.index(comp['output'])] = dst
            argv += ['-Wl,--export-dynamic-symbol=lab49_stamp', '-Wl,--export-dynamic-symbol=lab49_word']
        return run(argv, **kwargs)

    with patch.object(subprocess, 'run', observe):
        original()


if __name__ == '__main__':
    with patch.object(monitor, 'SITES', monitor.SITES + owner.EXTRA + SITES), \
         patch.object(plugin, 'source', source), patch.object(b, 'relink', relink), \
         patch.object(monitor.preview.model, 'instrument', instrument):
        monitor.build()
