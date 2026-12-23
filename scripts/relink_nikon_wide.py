"""One diagnostic MIPU/IIP path, real high-byte DMA and two-bit software extensions."""
from pathlib import Path
from unittest.mock import patch

import nikon_word_path as wp
import relink_nikon_active as active
from relink_nikon_active import base, pre, sub

EXPECTED = '18058bf1bb55f61e7cfc560491c6eff81749bbe5e5f8eb68353adc3510f605cb'
START = br"""    word_sensor = !ch && fe_bytes.copy && j->out_pitch == 2016;
    if (word_sensor) {
        word_quads = 0;
    }
"""
END = br"""    if (word_sensor) {
        if (word_quads != 1007*565) {
            exit(1);
        }
        g_autofree char *hash = g_compute_checksum_for_data(G_CHECKSUM_SHA256, low8, sizeof(low8));
        fprintf(stderr, "WB develop %u %u %s\n", s->lv_gen, word_quads, hash);
    }
    word_sensor = 0;
"""
BEGIN = br"""        if (qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) >= 40000000000LL) {
            word_path = 1;
            word_base = resolved[8];
            word_pitch = 2016;
            word_y = resolved[1];
            word_c = word_y + 0x1ffe00;
            word_read_count = word_write_count = 0;
        }
"""
FINISH = br"""                            if (word_path) {
                                if (word_read_count != 5343106 || word_write_count != 3110400 ||
                                    active_y != word_y || active_c != word_c) {
                                    exit(1);
                                }
                                g_autofree char *bits = g_compute_checksum_for_data(
                                    G_CHECKSUM_SHA256, low1, sizeof(low1));
                                fprintf(stderr, "WB written %u %u %u %s\n",
                                        active_w1, word_read_count, word_write_count, bits);
                                word_path = 0;
                            }
"""
LOAD = br"""    g_autofree uint16_t *words = g_new(uint16_t, 3110400);
    word_planar(frame, words);
    g_autofree char *wh = g_compute_checksum_for_data(G_CHECKSUM_SHA256, (uint8_t *)words, 6220800);
    fprintf(stderr, "WB load %lld %u %u %s\n",
            (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), s->frames, active_w1, wh);
"""


def relink(producer=active.relink, expected=EXPECTED):
    with patch.object(base, 'relink'):
        producer()
    targets = ('hw/arm/mipu_model.c', 'hw/arm/iip_model.c')
    for target, generate in zip(targets, (wp.widen_mipu, wp.widen_iip)):
        (base.OUT/target).write_text(generate((Path('..')/target).read_bytes()))
    mip = base.OUT/pre.series.live.MIPU
    site = b'    MipuHostOut h ='
    data = sub(mip.read_bytes(), site, START+site)
    site = b'    g_free(h.y);'
    mip.write_bytes(sub(sub(data, site, END+site), active.MIPU, wp.DECL.encode()+active.MIPU))
    iip = base.OUT/'hw/arm/expeed6_iip.c'
    site = b'        row = resolved;'
    data = sub(iip.read_bytes(), site, BEGIN+site)
    site = b'                            active_w1 = sample.generation;\n'
    data = sub(data, site, site+FINISH)
    scope = b'    memset(&sample, 0, sizeof(sample));\n    iip_eval_free(ev);'
    data = sub(data, scope, b'    word_path = 0;\n'+scope)
    iip.write_bytes(sub(data, b'#define IIP_BASE', wp.DECL.encode()+b'#define IIP_BASE'))
    avc = base.OUT/'hw/arm/expeed6_h264.c'
    site = b'#include "expeed6.h"'
    data = sub(avc.read_bytes(), site, site+(wp.DECL+wp.PLANAR).encode())
    site = b'    g_autoptr(GByteArray) au = g_byte_array_new();'
    data = sub(data, site, LOAD+site)
    data = sub(data, b'lab_intra(frame,', b'lab_intra((const uint8_t *)words,')
    data = sub(data, b'g_bytes_new_static(nv12, 1920 * 1080 * 3 / 2)',
               b'g_bytes_new_static(nv12, 1920 * 1080 * 3)')
    avc.write_bytes(sub(data, b'"-pix_fmt", "nv12"', b'"-pix_fmt", "yuv420p10le"'))
    with patch.multiple(base, FILES=(*base.FILES, pre.series.live.MIPU, pre.HDMI, *targets), EXPECTED=expected):
        base.relink()


if __name__ == '__main__':
    relink()
