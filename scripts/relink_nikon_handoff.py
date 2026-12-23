"""Diagnostic destination binding before IIP runs; AVC uses only the programmed bank."""
from unittest.mock import patch

import relink_nikon_active as active
from relink_nikon_active import base, pre, sub

EXPECTED = 'e3f202ba521b3b31c48f3464fb428534508989b1c9b763eff40ec20164ed9629'
BIND = br"""
uint32_t handoff_slot(unsigned gen, uint32_t original);
uint32_t handoff_slot(unsigned gen, uint32_t original)
{
    Expeed6H264State *s = s_h264_master;
    if (!s || s->ending || !s->encode || !timer_pending(s->sync)) {
        return original;
    }
    unsigned slot = ((s->frames / 3) & 1) * 32 + 4 * (s->frames % 3);
    uint32_t y = s->in_addr[slot], c = s->in_addr[slot+1];
    if (!y || (y & 0x7ff) || c-y != 0x1ffe00 || y < 0x88000000u || c >= 0xc0000000u) {
        exit(1);
    }
    fprintf(stderr, "AC bind %lld %u %u %u %x %x %x\n",
            (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), gen, s->frames, slot, original, y, c);
    return y;
}
"""


def relink():
    with patch.object(base, 'relink'):
        active.relink()
    iip = base.OUT/'hw/arm/expeed6_iip.c'
    site = b'        row = resolved;'
    data = sub(iip.read_bytes(), site,
               b'        resolved[1] = handoff_slot(d.gen, row[1]);\n'+site)
    data = sub(data, b'#define IIP_BASE',
               b'extern uint32_t handoff_slot(unsigned, uint32_t);\n#define IIP_BASE')
    iip.write_bytes(sub(data, b'getenv("LAB_ACTIVE"), "w8"', b'getenv("LAB_ACTIVE"), "handoff"'))
    avc = base.OUT/'hw/arm/expeed6_h264.c'
    site = b'static Expeed6H264State *s_h264_master;'
    data = sub(avc.read_bytes(), site, site+BIND)
    # Omit even the ability to select the most recent W1 at the encoder.
    data = sub(data, b'''    if (!strcmp(getenv("LAB_ACTIVE"), "route")) {
        ay = active_y;
        ac = active_c;
    }
''', b'')
    avc.write_bytes(sub(data, b'extern uint32_t active_y, active_c, active_w1;', b'extern uint32_t active_w1;'))
    with patch.multiple(base, FILES=(*base.FILES, pre.series.live.MIPU, pre.HDMI), EXPECTED=EXPECTED):
        base.relink()


if __name__ == '__main__':
    relink()
