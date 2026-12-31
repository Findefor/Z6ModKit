"""Separate diagnostic W2 only. Not a physical packing or scaler claim."""
from pathlib import Path

import nikon_word_path as pins
import relink_nikon_route47 as obs

# Full-width horizontal pairs from a Bayer-aligned 1920x1080 ROI.
# The shared bank holds no history: invalidate it for every new host job.
PLANE = r"""
#include <stdio.h>
#include "/tools/nikon_route47_precision.h"
unsigned char direct47[2][1080][2880];
unsigned direct_generation, direct_target, direct_count;
"""
START = r"""
    int tap47 = j->y_addr == 0x1000000000ull && j->in_bits == 12 &&
                      j->w == 2014 && j->h == 1130;
    uint16_t line47[2][2][1920];
"""
PAIR = r"""
            if (tap47 && qy >= 12 && qy < 552 && qx >= 23 && qx < 983) {
                uint16_t yy[4], cc[4];
                if (!route47_pair(j, tone_lin, mat, f0, f1, x, yy, cc)) {
                    fprintf(stderr, "D47 invalid pair\n");
                    tap47 = 0;
                }
                for (unsigned k = 0; tap47 && k < 4; ++k) {
                    unsigned pos = 2*(qx-23) + (k&1);
                    line47[0][k/2][pos] = yy[k];
                    line47[1][k/2][pos] = cc[k];
                }
            }
"""
PACK = r"""
        if (tap47 && qy >= 12 && qy < 552) {
            for (unsigned p47 = 0; p47 < 2; ++p47) {
                for (unsigned k = 0; k < 2; ++k) {
                    unsigned pos = 2*(qy-12)+k;
                    if (!route47_pack(direct47[p47][pos], 2880, line47[p47][k], 1920)) {
                        tap47 = direct_count = 0;
                        break;
                    }
                    direct_count++;
                }
            }
        }
"""
DECL = r"""
extern unsigned char direct47[2][1080][2880];
extern unsigned direct_generation, direct_target, direct_count;
"""
REGISTER = r"""
            if (direct_count == 2160 && fe_bytes.copy && fe_bytes.used &&
                !fe_bytes.errors && fe_bytes.compared == (size_t)k.in_pitch*k.h) {
                direct_generation = s->lv_gen;
                for (unsigned i47 = 0; i47 < 2; i47++) {
                    g_autofree char *hash47 = g_compute_checksum_for_data(G_CHECKSUM_SHA256,
                        (const uint8_t *)direct47[i47], sizeof(direct47[i47]));
                    fprintf(stderr, "D47 plane %u %u %u %s\n", fe_bytes.generation,
                            direct_generation, i47, hash47);
                }
            }
"""
WRITE = r"""
    if (out == 0x36 && p->win == 2 && p->dst.ypitch == 2880 && p->dst.cpitch == 2880 &&
        p->dst.w == 1920 && p->dst.h == 1080 && p->dst.c == p->dst.y + 0x33b900 &&
        direct_target && direct_target == direct_generation) {
        MipuMem mem47 = ev_mem(ev);
        for (unsigned i47 = 0; i47 < 2; ++i47) {
            uint64_t base47 = i47 ? p->dst.c : p->dst.y;
            for (unsigned r47 = 0; r47 < 1080; ++r47) {
                mem47.write(mem47.opaque, base47 + 2880*r47, direct47[i47][r47], 2880);
            }
        }
        fprintf(stderr, "D47 emit %u %x %x\n", direct_generation,
                (unsigned)p->dst.y, (unsigned)p->dst.c);
        return 0;
    }
"""


def sub(text, key, new):
    if text.count(key) != 1:
        raise ValueError((key, text.count(key)))
    return text.replace(key, new)


def instrument(text, original=obs.instrument):
    text = original(text)
    text = sub(text, 'static int run47(', DECL + 'static int run47(')
    text = sub(text, '    unsigned n = p.win;\n        uint32_t buf',
               '    direct_target = !only_enc && !ch && have ? d.gen : 0;\n'
               '        unsigned n = p.win;\n        uint32_t buf')
    text = sub(text, '    probe47.width = p->dst.w;', '''    probe47.width =
        out == 0x36 && p->win == 2 && p->dst.ypitch == 2880 &&
        direct_target && direct_target == direct_generation ? 2880 : p->dst.w;''')
    return sub(text, '    probe47.width = 0;', '    probe47.width = 0;\n    direct_target = 0;')


def models(base):
    src = 'hw/arm/expeed6_mipu.c'
    path = base.OUT/src
    orig = base.pinned(path, '75987cb9cb88e403081d6e1442e5c7b8eb90fe5b01ce102cdaacc5899dabbe09').decode()
    hook = '        geom = fe_hash(geom, &generation, sizeof(generation));'
    orig = sub(orig, hook, r'''        for (unsigned row47 = 600; row47 < 1200; row47++) {
            for (unsigned x47 = 300; x47 < 900; x47++) {
                s_scene.px[row47*s_scene.w+x47] = (row47 & 1) == (x47 & 1) ?
                    1600 : (row47 & 1) ? 1800 : 1400;
            }
        }
        fprintf(stderr, "D47 scene %u gr-gb\n", generation);
''' + hook)
    orig = sub(orig, '#define MIPU_HOST_Y', DECL + '#define MIPU_HOST_Y')
    orig = sub(orig, '    MipuHostOut h =', '    direct_generation = direct_count = 0;\n    MipuHostOut h =')
    path.write_text(sub(orig, '            s->lv_gen++;', '            s->lv_gen++;' + REGISTER))
    m, i = 'hw/arm/mipu_model.c', 'hw/arm/iip_model.c'
    text = base.pinned(Path('..')/m, pins.MIPU).decode()
    for key, before in [('int mipu_model_develop(', PLANE), ('    for (uint32_t qy = 0;', START),
                        ('            float lin[3];', PAIR),
                        ('        mem.write(mem.opaque, j->y_addr + (uint64_t)(2 * qy) *', PACK)]:
        text = sub(text, key, before+key)
    (base.OUT/m).write_text(text)
    text = base.pinned(Path('..')/i, pins.IIP).decode()
    text = sub(text, 'int iip_out_run(', DECL+'int iip_out_run(')
    key = '    return iip_model_resample(&in, &p->dst, ev_mem(ev));'
    (base.OUT/i).write_text(sub(text, key, WRITE+key))
    return m, i
