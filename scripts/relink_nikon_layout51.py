"""Narrow observation for the isolated 49 all-slot machine; no pixel dumps.

The extra interval is an address predicate only. Do not fetch any bytes
from the hypothetical second half of a UV surface.
"""
import runpy
from unittest.mock import patch

import relink_nikon_lifecycle49 as p
from nikon_route47_model import sub
from relink_nikon_source50 import BASE, CPU, DMA

SITES = (
    ('req51', 0x10264f1a, 0x10264dde), ('null51', 0x10264f20, 0x10264de4),
    ('sec51', 0x102c06dc, 0x102c0328), ('secget51', 0x102e7946, 0x102e763a),
    ('helper51', 0x102c1c88, 0x102c18d4), ('pick51', 0x102c1c90, 0x102c18dc),
    ('set51', 0x102c1c9c, 0x102c18e8), ('read51', 0x102e81ba, 0x102e7eae),
    ('write51', 0x1036ea46, 0x1036e24a), ('cfg51', 0x102e750e, 0x102e7202),
    ('table51', 0x102e823a, 0x102e7f2e), ('start51', 0x102e7234, 0x102e6f28),
    ('arm51', 0x1036c108, 0x1036b90c), ('win51', 0x102bcc1e, 0x102bc86a),
    ('branch51', 0x1026a43c, 0x1026a300), ('gate51', 0x1026a12e, 0x10269ff2),
    ('flag51', 0x1026a140, 0x1026a004), ('span51', 0x1026a164, 0x1026a028),
    ('send51', 0x1026a196, 0x1026a05a), ('other51', 0x1026a1dc, 0x1026a0a0),
    ('next51', 0x1026a210, 0x1026a0d4),
)

CONFIG = r"""
    unsigned ip = (uintptr_t)pc;
    uint64_t req = delta ? 0xc235c354 : 0xc235ef94;
    if ((write && ((a<=0xc3c5ade6 && a+n>0xc3c5ade6) ||
                   (a<req+0x360 && a+n>req+0x35c) ||
                   (a<=req+0x384 && a+n>req+0x384) ||
                   ip==(delta?0x102c18e8:0x102c1c9c))) ||
        (!write && (ip==(delta?0x102e7eae:0x102e81ba) ||
                    ip==(delta?0x102c18dc:0x102c1c90)))) {
        struct qemu_plugin_hwaddr *hw = qemu_plugin_get_hwaddr(info,a);
        if (!hw || qemu_plugin_hwaddr_is_io(hw) || qemu_plugin_hwaddr_phys_addr(hw)!=a ||
            a<0xc2300000 || a+n>0xc4000000 || n>8) {
            fprintf(stderr,"U51 %x %x %u\n",ip,(unsigned)a,n);
        } else {
            fprintf(stderr,"%c51 %lld %u %x %x %u %llx\n",write?'S':'G',
                    (long long)lab49_stamp(),cpu,ip,(unsigned)a,n,(unsigned long long)lab49_word(a,n));
        }
    }
"""
DESC = r"""
    if (!strcmp(tag,"win51") && v[0]==(delta?0xc235c724:0xc235f364)) {
        fprintf(stderr,"W51 %lld %u %x %x",now,cpu,v[0],v[1]);
        for (int i=0;i<7;i++) fprintf(stderr," %x",(unsigned)lab49_word(v[0]+4*i,4));
        fputc('\n',stderr);
    }
"""
MMIO = r"""
    if (o==0 || o==8 || o==0x10 || o==0x24 || o==0x84 ||
        o==0x404 || o==0x408 || o==0x410 || o==0x42c ||
        (o>=0x488 && o<=0x4a4) || o==0x4c8 || (o&~3ULL)==0xe14) {
        fprintf(stderr,"M51 %lld %d %d %x %u %llx\n",
                (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL),s->keep_develop,ch,
                (unsigned)o,size,(unsigned long long)val);
    }
"""
DEVELOP = r"""
            extern volatile unsigned active51;
            int64_t stamp51 = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
            active51 = stamp51 >= 36650000000LL && stamp51 < 37030000000LL;
            fprintf(stderr,"F51 %lld %d %d %u %x\n",(long long)stamp51,s->keep_develop,
                    ch,s->lv_gen,s->regs[ch][0xe14/4]);
"""


def widened(code):
    if code.count('3024*1695') != 2:
        raise ValueError('unexpected observer bounds')
    return code.replace('3024*1695', '3024*2260').replace('active50', 'active51').replace(
        'watch50', 'watch51').replace('C50 ', 'C51 ').replace('D50 ', 'D51 ')


def source(original=p.source):
    code = sub(original(), 'static void track(', widened(CPU)+'static void track(')
    site = '        if (pc < 0x10020000 || pc >= 0x12400000) continue;'
    code = sub(code, site, '''        qemu_plugin_register_vcpu_mem_cb(insn, watch51, QEMU_PLUGIN_CB_NO_REGS,
                                       QEMU_PLUGIN_MEM_W, (void *)(uintptr_t)pc);
'''+site)
    key = '    if (!write && (cpu > 1'
    code = sub(code, key, CONFIG+key)
    key = '    size_t sz = strlen(tag);'
    code = sub(code, key, DESC+key)
    return sub(code, 'strncmp(tag + sz - 2, "4", 1)', '(tag[sz-2]!=\'4\' && strcmp(tag+sz-2,"51"))')


def relink(original=p.relink):
    key = 'hw/arm/expeed6_mipu.c'
    text = p.b.pinned(p.b.OUT/key, BASE[key]).decode()
    text = sub(text, '            s->lv_gen++;', '            s->lv_gen++;'+DEVELOP)
    pos = '    if (o == MIPU_STATUS_REG) {'
    (p.b.OUT/key).write_text(sub(text, pos, MMIO+pos))
    key = 'system/physmem.c'
    text = p.b.pinned(p.b.OUT/key, BASE[key]).decode()
    pos = '    if ((addr < 0xed0eac00'
    (p.b.OUT/key).write_text(sub(text, pos, widened(DMA)+pos))
    original()


if __name__ == '__main__':
    ram = sub(p.RAM, 'static uint8_t *lab49_base;', 'static uint8_t *lab49_base;\nvolatile unsigned active51;')
    ram = sub(ram, '    uint64_t value = 0;', '    if (!a && !n) return active51;\n    uint64_t value = 0;')
    with patch.object(p, 'RAM', ram), patch.object(p, 'SITES', p.SITES+SITES), \
         patch.object(p, 'source', source), patch.object(p, 'relink', relink):
        runpy.run_module('relink_nikon_port49', run_name='__main__')
