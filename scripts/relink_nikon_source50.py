"""Observe three completed-graph jobs, without changing guest time or pixels.

Apply to the offline stage 49 machine alone. The RAM snapshot is not a
model read. R and W are actual IIP guest transactions. H and J are
evaluator-internal reads/writes. T and O begin trace/run of each output.
"""
from pathlib import Path
import runpy
from unittest.mock import patch

import relink_nikon_lifecycle49 as p
from nikon_route47_model import sub

BASE = {
    'hw/arm/expeed6_iip.c': '2b6849b01f52919bdf443e94ff318abfdcddd2fbb1b0dc2fbf0c712fc170728e',
    'hw/arm/expeed6_mipu.c': '7f3f4ea242818b9182e90ae1d21c9bdcb7ab18a55e83c05d97d5a738d9d66e4d',
    'hw/arm/iip_model.c': '8689814b82e463767a39309a2dcaf2e5206f5312ad492da3664e0794bfce71e4',
    'hw/arm/mipu_model.c': 'a023891bdf3b660dd1cd73b1e3bd77f71ac0221e62221784f9c163e1bafc3e03',
    'system/physmem.c': '7d29f610c9fc671ef4605b122200cba1a367aa0489ac6c4a53303c46e9bbe069',
}
WATCH = r"""
static FILE *state50;
extern const void *selected50(uint32_t base);
void access50(unsigned kind, uint64_t address, const void *data, size_t width);
void access50(unsigned kind, uint64_t address, const void *data, size_t width)
{
    if (!state50) return;
    uint64_t header[] = {kind, address, width};
    if (fwrite(header, sizeof(header), 1, state50) != 1 ||
        (data && fwrite(data, 1, width, state50) != width)) abort();
}
"""
BEGIN = r"""
    if (s->master && have && !ch && !only_enc && NS47 >= 36770000000LL &&
        NS47 < 36970000000LL && d.w == 2014 && d.h == 1130 &&
        (s->lv_frames[ch] == 76 || (getenv("LAB_LANE") &&
         (!strcmp(getenv("LAB_LANE"),"170") ? s->lv_frames[ch] == 75 :
          (s->lv_frames[ch] == 72 || s->lv_frames[ch] == 74))))) {
        g_autofree char *path50 = g_strdup_printf("/out/state50-%u.dat",s->lv_frames[ch]);
        state50 = fopen(path50, "wbx");
        if (!state50 || direct_generation != d.gen || direct_count != 2160) abort();
        access50('F', NS47, NULL, s->lv_frames[ch]);
        access50('G', (row-s->reg)*4, NULL, d.gen);
        access50('A', 0, s->reg, sizeof(s->reg));
        access50('B', 0, units, sizeof(units));
        access50('S', 0, row, 16*sizeof(*row));
        access50('Y', 0, d.y, d.w*d.h);
        access50('C', 0, d.c, d.w*(d.h/2));
        access50('P', row[8], selected50(row[8]), 3024*1695);
        access50('D', direct_generation, direct47, sizeof(direct47));
        fprintf(stderr,"K50 start %lld %u %u %x\n",NS47,s->lv_frames[ch],d.gen,row[8]);
    }
"""
END = r"""
    if (state50) {
        access50('Z', NS47, NULL, 0);
        if (fclose(state50)) abort();
        state50 = NULL;
        fprintf(stderr,"K50 end %lld\n",NS47);
    }
"""
RAM = r"""
volatile unsigned active50;
const void *selected50(uint32_t base);
const void *selected50(uint32_t base)
{
    if (!lab49_base || base < RAM_BASE || (uint64_t)base + 3024*1695 > (uint64_t)RAM_BASE+RAM_SIZE) abort();
    return lab49_base+(base-RAM_BASE);
}
"""
# Log overlapping writes including same-value rewrites. The selected bases
# themselves always come from row[8], never from the filter.
OVERLAP = """((a < 0xedb82c00ull + 3024*1695 && a+n > 0xedb82c00ull) ||
               (a < 0xef5a6a00ull + 3024*1695 && a+n > 0xef5a6a00ull))"""
DMA = r"""
    extern volatile unsigned active50;
    if (active50) {
        uint64_t a=addr, n=len;
        if (OVERLAP) {
            fprintf(stderr, "D50 %lld %llx %llu %u\n", (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL),
                    (unsigned long long)a,(unsigned long long)n,(unsigned)result);
        }
    }
""".replace('OVERLAP', OVERLAP)
CPU = r"""
static void watch50(unsigned cpu, qemu_plugin_meminfo_t info, uint64_t va, void *pc)
{
    if (!lab49_word(0,0)) return;
    struct qemu_plugin_hwaddr *hw = qemu_plugin_get_hwaddr(info, va);
    if (!hw) { fprintf(stderr, "C50 unknown\n"); return; }
    if (qemu_plugin_hwaddr_is_io(hw)) return;
    uint64_t a=qemu_plugin_hwaddr_phys_addr(hw), n=1u<<qemu_plugin_mem_size_shift(info);
    if (OVERLAP) fprintf(stderr, "C50 %lld %u %x %llx %llx %llu\n",
       (long long)lab49_stamp(),cpu,(unsigned)(uintptr_t)pc,
       (unsigned long long)va,(unsigned long long)a,(unsigned long long)n);
}
""".replace('OVERLAP', OVERLAP)


def source(original=p.source):
    code = sub(original(), 'static void track(', CPU+'static void track(')
    site = '        if (pc < 0x10020000 || pc >= 0x12400000) continue;'
    return sub(code, site, '''        qemu_plugin_register_vcpu_mem_cb(insn, watch50, QEMU_PLUGIN_CB_NO_REGS,
                                       QEMU_PLUGIN_MEM_W, (void *)(uintptr_t)pc);
'''+site)


def relink(original=p.relink):
    src = {k: p.b.pinned(p.b.OUT/k, h).decode() for k, h in BASE.items()}
    key = 'hw/arm/expeed6_iip.c'
    text = sub(src[key], 'static uint64_t reads49,', WATCH+'static uint64_t reads49,')
    for s, before, after in (
            ('    IipOutPath path[IIP_UNIT_OUTS];\n    int traced[IIP_UNIT_OUTS];\n    for (unsigned k = 0; k < IIP_UNIT_OUTS; k++) {\n        unsigned out', BEGIN, ''),
            ('    memset(&sample, 0, sizeof(sample));\n    iip_eval_free(ev);', END, ''),
            ('        traced[k] = units[out]', """        if (units[out]) access50('T',out,NULL,0);
""", ''),
            ('    int rc = iip_out_run(ev, out, p);', "    access50('O',out,NULL,direct_target);\n", ''),
            ('MemTxResult status = address_space_read(opaque, addr, MEMTXATTRS_UNSPECIFIED, buf, len);', '',
             "\n    if (state50 && status) abort();\n    access50('R',addr,buf,len);"),
            ('        observe47(addr, len, status);', '', "\n        if (state50 && status) abort();\n        access50('W',addr,buf,len);")):
        text = sub(text, s, before+s+after)
    src[key] = text
    key = 'hw/arm/iip_model.c'
    text = sub(src[key], 'static void ev_read(', '''extern void access50(unsigned, uint64_t, const void *, size_t);
static void ev_read(''')
    for k, action in [('H', '        unsigned k = (addr - EV_HOST) / EV_SLOT;'),
                      ('J', '        unsigned k = (addr - EV_HOST) / EV_SLOT;')]:
        start = text.index('static void ev_read(' if k == 'H' else 'static void ev_write(')
        pos = text.index(action, start)
        text = text[:pos]+f"        access50('{k}',addr,NULL,len);\n"+text[pos:]
    src[key] = text
    key = 'hw/arm/expeed6_mipu.c'
    src[key] = sub(src[key], '            s->lv_gen++;', '''            s->lv_gen++;
            extern volatile unsigned active50;
            int64_t stamp50 = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
            active50 = stamp50 >= 36650000000LL && stamp50 < 37030000000LL;''')
    key = 'system/physmem.c'
    src[key] = sub(src[key], '    if ((addr < 0xed0eac00', DMA+'    if ((addr < 0xed0eac00')
    for name, code in src.items():
        (p.b.OUT/name).write_text(code)
    original()


if __name__ == '__main__':
    ram = sub(p.RAM, 'static uint8_t *lab49_base;', 'static uint8_t *lab49_base;\n'+RAM)
    ram = sub(ram, '    uint64_t value = 0;', '    if (!a && !n) return active50;\n    uint64_t value = 0;')
    with patch.object(p, 'RAM', ram), patch.object(p, 'source', source), patch.object(p, 'relink', relink):
        runpy.run_module('relink_nikon_port49', run_name='__main__')
