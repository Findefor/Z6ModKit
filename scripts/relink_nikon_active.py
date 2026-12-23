"""Instrument the single active stream. No cached frame source or external input."""
from unittest.mock import patch

from relink_nikon_live import EXTRA, base, pre, sub

EXPECTED = '69449dded294a3300e7ce05b559814b765ab0e1f53ad1a74f9d85df21e629433'
MIPU = br"""
/* Private selection state: no guest register writes. Retain the decoded
 * color fields from one observed job; never its addresses or any pixels. */
static MipuJob anchor;
static bool have_anchor;
uint32_t active_ring[2], active_gen;
static void color_hold(MipuJob *k, unsigned fe, uint32_t pitch)
{
    size_t off = offsetof(MipuJob, matrix_src);
    size_t len = offsetof(MipuJob, decompand_src) - off;
    if (fe == 55) {
        if (have_anchor || pitch != 3024 || k->in_bits != 12) {
            exit(1);
        }
        anchor = *k;
        have_anchor = true;
    }
    if (fe && have_anchor) {
        g_autofree char *before = g_compute_checksum_for_data(G_CHECKSUM_SHA256,
                                    (const uint8_t *)k + off, len);
        if (pitch == 2016 && strcmp(getenv("LAB_ACTIVE"), "off")) {
            memcpy((uint8_t *)k + off, (const uint8_t *)&anchor + off, len);
        }
        g_autofree char *after = g_compute_checksum_for_data(G_CHECKSUM_SHA256,
                                    (const uint8_t *)k + off, len);
        fprintf(stderr, "AC job %u %u %s %s %s\n", fe, pitch, getenv("LAB_ACTIVE"), before, after);
    }
}
"""
STORE = br"""        if (ch == 0 && e < 2 && pitch == 2016 && d->w == 2014 && d->h == 1130 &&
            ny == 1130 && nc == 565 && ca == ya + pitch * 1130) {
            if (s->lv_gen != active_gen) {
                active_ring[0] = active_ring[1] = 0;
                active_gen = s->lv_gen;
            }
            active_ring[e] = ya;
        }
"""
ROW = br"""    /* Keep the scheduled destination. Only the opt-in route arms
     * resolve a foreign W8 row against an actual completed stream store. */
    extern uint32_t active_ring[2], active_gen;
    uint32_t resolved[IIP_WIN_EN_INST] = {0};
    if (!ch && !only_enc && have && d.gen == active_gen && active_ring[0] && active_ring[1]) {
        memcpy(resolved, row, 9 * sizeof(*row));
        if ((!strcmp(getenv("LAB_ACTIVE"), "route") || !strcmp(getenv("LAB_ACTIVE"), "w8")) &&
            row[8] != active_ring[0] && row[8] != active_ring[1]) {
            resolved[8] = active_ring[0];
        }
        fprintf(stderr, "AC row %lld %u %u %x %x %x\n",
            (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), d.gen, s->lv_frames[ch],
            row[8], resolved[8], row[1]);
        row = resolved;
    }
"""
WITNESS = br"""                        if (sample.generation == 58 && !calibrated) {
                            if (sample.current != 5343106 || sample.outside != 164696 ||
                                sample.failed || t.bad || rc || t.ny != 2073600 || t.nc != 1036800) {
                                exit(1);
                            }
                            calibrated = true;
                        }
                        if (!t.bad && !rc && t.ny == 2073600 && t.nc == 1036800) {
                            active_y = t.y;
                            active_c = t.c;
                            active_w1 = sample.generation;
                            g_autofree char *h = g_compute_checksum_for_data(G_CHECKSUM_SHA256,
                                                                              t.capture, 3110400);
                            fprintf(stderr, "AC written %lld %u %x %x %s\n",
                                (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL),
                                active_w1, active_y, active_c, h);
                        }
"""
READ = br"""    /* No playlist, staging buffer or developer callback. Read both
     * actual guest planes at the synchronous encoder call. */
    extern uint32_t active_y, active_c, active_w1;
    unsigned slot = ((s->frames / 3) & 1) * 32 + 4 * (s->frames % 3);
    uint32_t ay = s->in_addr[slot], ac = s->in_addr[slot+1];
    if (!strcmp(getenv("LAB_ACTIVE"), "route")) {
        ay = active_y;
        ac = active_c;
    }
    g_autofree uint8_t *frame = g_malloc(3110400);
    if (!ay || !ac || address_space_read(s->as, ay, MEMTXATTRS_UNSPECIFIED, frame, 2073600) != MEMTX_OK ||
        address_space_read(s->as, ac, MEMTXATTRS_UNSPECIFIED, frame+2073600, 1036800) != MEMTX_OK) {
        exit(1);
    }
    g_autofree char *hy = g_compute_checksum_for_data(G_CHECKSUM_SHA256, frame, 2073600);
    g_autofree char *hc = g_compute_checksum_for_data(G_CHECKSUM_SHA256, frame+2073600, 1036800);
    g_autofree char *hh = g_compute_checksum_for_data(G_CHECKSUM_SHA256, frame, 3110400);
    fprintf(stderr, "AC load %lld %u %u %x %x %u %x %x %s %s %s\n",
            (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), s->frames, slot,
            s->in_addr[slot], s->in_addr[slot+1], active_w1, ay, ac, hy, hc, hh);
"""


def relink():
    with patch.object(base, 'relink'):
        pre.relink()
    iip = base.OUT/'hw/arm/expeed6_iip.c'
    data = sub(iip.read_bytes(), pre.SAVE, WITNESS)
    data = sub(data, b'uint8_t *lab_preroll[81];',
               b'uint32_t active_y, active_c, active_w1;\nstatic bool calibrated;')
    site = b'    IipEval *ev = iip_eval_new(s->reg, units, row, iip_mem(s));'
    iip.write_bytes(sub(data, site, ROW+site))
    mip = base.OUT/pre.series.live.MIPU
    data = sub(mip.read_bytes(), b'g <= 500', b'g <= 4095')
    site = b'        geom = fe_hash(geom, &generation, sizeof(generation));'
    data = sub(data, site, EXTRA+site)
    site = b'static void mipu_host_develop('
    data = sub(data, site, MIPU+site)
    site = b'    MipuJob k = *j;'
    data = sub(data, site, site+b'\n    if (!ch && fe_bytes.copy) { color_hold(&k, fe_bytes.generation, j->out_pitch); }')
    site = b'        if (getenv("LAB_BYTES")) {\n            fprintf(stderr, "VF %lld store'
    mip.write_bytes(sub(data, site, STORE+site))
    avc = base.OUT/'hw/arm/expeed6_h264.c'
    avc.write_bytes(sub(avc.read_bytes(), b'    extern uint8_t *lab_preroll[81];\n'+pre.LOAD, READ))
    with patch.multiple(base, FILES=(*base.FILES, pre.series.live.MIPU, pre.HDMI), EXPECTED=EXPECTED):
        base.relink()


if __name__ == '__main__':
    relink()
