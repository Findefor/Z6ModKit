"""Re-use #99 HPD and AVC; replace the pre-roll path, not the guest."""
from pathlib import Path
from unittest.mock import patch

import relink_nikon_preroll as pre
from relink_nikon_preroll import base

EXPECTED = '04eb865aebd4297a6ffbb6f08259e0aef9b893fd8b69bae50fd4b01ab75c77b6'
TAP = br"""
static LiveRoute route;
static LiveBuffers parallel;
static uint32_t color[MIPU_MODEL_REGS / 4];
static bool calibrated, captured;
static unsigned staged, last_read, skipped;
static int64_t staged_ns;

static void freeze_control(uint64_t a, const void *b, size_t n)
{
    if (!captured && sample.generation == 58 && (sample.writer == 3 || sample.writer == 1)
        && a - sample.base >= LP*LH*3/2) {
        uint32_t tag[2] = {a, n};
        LOK(a <= UINT32_MAX && n && n <= 1024 && route.used + sizeof(tag) + n <= LDESCS);
        memcpy(route.desc + route.used, tag, sizeof(tag));
        memcpy(route.desc + route.used + sizeof(tag), b, n);
        route.used += sizeof(tag) + n;
        route.commands += n;
    }
}

void live_stage(unsigned g, const void *regs, const uint8_t *raw, size_t size,
                const uint8_t *native_y, const uint8_t *native_c);
void live_stage(unsigned g, const void *regs, const uint8_t *raw, size_t size,
                const uint8_t *native_y, const uint8_t *native_c)
{
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    if (g != 55 && now < 40000000000LL) {
        return;
    }
    LOK(size == LRAW);
    if (g == 55) {
        LOK(!captured && !calibrated && now < 36000000000LL);
        memcpy(color, regs, sizeof(color));
        live_develop(&parallel, color, raw);
        LOK(!memcmp(parallel.middle, native_y, LW*LH));
        LOK(!memcmp(parallel.middle + LW*LH, native_c, LW*LH/2));
        calibrated = true;
        return;
    }
    LOK(captured && g > staged && now > staged_ns);
    live_develop(&parallel, color, raw);
    live_scale(&parallel, &route);
    if (staged > last_read) {
        skipped++;
    }
    staged = g;
    staged_ns = now;
    g_autofree char *a = g_compute_checksum_for_data(G_CHECKSUM_SHA256, raw, size);
    g_autofree char *b = g_compute_checksum_for_data(G_CHECKSUM_SHA256, parallel.middle, LW*LH);
    g_autofree char *c = g_compute_checksum_for_data(G_CHECKSUM_SHA256, parallel.middle+LW*LH, LW*LH/2);
    g_autofree char *d = g_compute_checksum_for_data(G_CHECKSUM_SHA256, parallel.frame, LY+LC);
    fprintf(stderr, "LV stage %lld %u %u %s %s %s %s\n", (long long)now, g, skipped, a, b, c, d);
}

const uint8_t *live_take(unsigned i);
const uint8_t *live_take(unsigned i)
{
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    LOK(captured && staged > last_read && staged_ns <= now && now-staged_ns < 33370000);
    g_autofree char *d = g_compute_checksum_for_data(G_CHECKSUM_SHA256, parallel.frame, LY+LC);
    fprintf(stderr, "LV take %lld %u %u %lld %s\n", (long long)now, i, staged,
            (long long)(now-staged_ns), d);
    last_read = staged;
    return parallel.frame;
}
"""
CAL = br"""                        if (sample.generation == 58 && !captured) {
                            LOK(calibrated && sample.current == 5343106 && sample.outside == 164696);
                            LOK(!sample.changed && !sample.stale && !sample.unknown && !sample.failed);
                            LOK(!sample.other && !sample.w3 && !sample.w4 && !rc && !t.bad);
                            LOK(t.ny == LY && t.nc == LC);
                            memcpy(route.regs, s->reg, sizeof(route.regs));
                            memcpy(route.slots, row, sizeof(route.slots));
                            memcpy(route.units, units, sizeof(route.units));
                            route.out1 = out;
                            live_scale(&parallel, &route);
                            LOK(!memcmp(t.capture, parallel.frame, LY+LC));
                            memset(&parallel, 0, sizeof(parallel));
                            LOK(g_file_set_contents("/out/live-route.bin", (const char *)&route, sizeof(route), NULL));
                            g_autofree char *h = g_compute_checksum_for_data(G_CHECKSUM_SHA256,
                                    (const uint8_t *)&route, sizeof(route));
                            fprintf(stderr, "LV equal 55 58 %u %u %s\n", route.commands, route.used, h);
                            captured = true;
                        }
"""
EXTRA = b"""        if (generation >= 256) {
            for (unsigned y = 2350; y < 2770; y++) {
                for (unsigned x = 672; x < 5472; x++) {
                    unsigned bit = 8 + (x-672) / 1200;
                    s_scene.px[y * s_scene.w + x] = code & (1u << bit) ? 1480 : 1012;
                }
            }
        }
"""


def sub(data, old, new):
    if data.count(old) != 1:
        raise ValueError(f'not a unique site: {old[:45]!r}')
    return data.replace(old, new)


def relink():
    with patch.object(base, 'relink'):
        pre.relink()
    iip = base.OUT/'hw/arm/expeed6_iip.c'
    data = sub(iip.read_bytes(), pre.SAVE, CAL)
    data = sub(data, b'uint8_t *lab_preroll[81];',
               Path(__file__).with_name('nikon_live_planes.h').read_bytes()+TAP)
    call = b'        sample.consumer[sample.writer'
    data = sub(data, call, b'        freeze_control(addr, buf, len);\n'+call)
    site = b'        sample.writer = p.win;'
    iip.write_bytes(sub(data, site, site+b'\n        if (sample.generation == 58 && p.win == 3) { route.out3 = out; }'))
    mip = base.OUT/pre.series.live.MIPU
    data = sub(mip.read_bytes(), b'g <= 500', b'g <= 4095')
    site = b'        geom = fe_hash(geom, &generation, sizeof(generation));'
    data = sub(data, site, EXTRA+site)
    site = b'                    g_clear_pointer(&fe_bytes.copy'
    data = sub(data, b'static void mipu_host_develop(', b'''extern void live_stage(unsigned, const void *, const uint8_t *, size_t, const uint8_t *, const uint8_t *);
static void mipu_host_develop(''')
    mip.write_bytes(sub(data, site, b'''                    live_stage(g, s->regs[ch], fe_bytes.copy, fe_bytes.len, h.y, h.c);
'''+site))
    avc = base.OUT/'hw/arm/expeed6_h264.c'
    data = sub(avc.read_bytes(), b'    extern uint8_t *lab_preroll[81];\n'+pre.LOAD,
               b'    const uint8_t *frame = live_take(s->frames);\n')
    avc.write_bytes(sub(data, b'#include "expeed6.h"', b'#include "expeed6.h"\nextern const uint8_t *live_take(unsigned);'))
    with patch.multiple(base, FILES=(*base.FILES, pre.series.live.MIPU, pre.HDMI), EXPECTED=EXPECTED):
        base.relink()


if __name__ == '__main__':
    relink()
