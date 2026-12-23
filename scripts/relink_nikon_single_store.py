"""Two complementary initial phases of a one-store MIPU control."""
from unittest.mock import patch

import relink_nikon_active as active
from relink_nikon_active import base, pre, sub

EXPECTED = 'fbe0ae3f93ac757bd220b7884b18f009a9cfc162ac18017605e57aecbc7b6f9e'
SELECT = br"""
    /* No row, descriptor, AVC or frame-number inputs. A capture-scoped
     * toggle, clocked once per new two-output FHD development. */
    if (!ch && pitch == 2016 && d->w == 2014 && d->h == 1130 &&
        ring[0][0] >= 0x80000000u && ring[1][0] >= 0x80000000u) {
        if (s->last_store_job != s->lv_gen) {
            s->last_store_job = s->lv_gen;
            s->store_bit ^= 1;
            fprintf(stderr, "OS %u %u %x %x\n", s->lv_gen,
                    s->store_bit ^ !!getenv("LAB_SWAP"), ring[0][0], ring[1][0]);
        }
        pick = s->store_bit ^ !!getenv("LAB_SWAP");
    }
"""


def relink():
    with patch.object(base, 'relink'):
        active.relink()
    mip = base.OUT/pre.series.live.MIPU
    data = sub(mip.read_bytes(), b'    uint32_t lv_gen;',
               b'    uint32_t lv_gen;\n    uint32_t last_store_job, store_bit;')
    site = b'    for (int e = 0; e < 4; e++) {\n        uint32_t ya = ring[e][0], ca = ring[e][1];'
    data = sub(data, site, b'    int pick = -1;'+SELECT+site+
               b'\n        if (pick >= 0 && e != pick) { continue; }')
    mip.write_bytes(data)
    iip = base.OUT/'hw/arm/expeed6_iip.c'
    begin = active.ROW.index(b'        if ((!strcmp')
    end = active.ROW.index(b'        fprintf', begin)
    data = sub(iip.read_bytes(), active.ROW, active.ROW[:begin]+active.ROW[end:])
    iip.write_bytes(sub(data, b'active_ring[0] && active_ring[1]', b'(active_ring[0] || active_ring[1])'))
    avc = base.OUT/'hw/arm/expeed6_h264.c'
    first = active.READ.index(b'    if (!strcmp')
    last = active.READ.index(b'    g_autofree', first)
    data = sub(avc.read_bytes(), active.READ, active.READ[:first]+active.READ[last:])
    avc.write_bytes(sub(data, b'extern uint32_t active_y, active_c, active_w1;', b'extern uint32_t active_w1;'))
    with patch.multiple(base, FILES=(*base.FILES, pre.series.live.MIPU, pre.HDMI), EXPECTED=EXPECTED):
        base.relink()


if __name__ == '__main__':
    relink()
