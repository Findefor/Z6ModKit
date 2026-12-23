"""Snapshot a four-row channel-0 command bank on entry. No surface copies."""
from unittest.mock import patch

import relink_nikon_active as active
from relink_nikon_active import base, pre, sub

EXPECTED = '3d24a8ea409fb58ce87a5b0691f472830c76fba8644b011eb0aceb67d9d33591'
LATCH = br"""
        if (!ch) {
            unsigned index = row % IIP_LV_ROWS;
            if (!index) {
                for (unsigned j = 0; j < IIP_LV_ROWS; ++j) {
                    memcpy(s->active_rows[j], iip_ring_row(s, row+j), IIP_LV_SLOTS * sizeof(*r));
                }
            }
            r = s->active_rows[index];
        }
"""


Y_ONLY = br"""
        uint32_t live[IIP_WIN_EN_INST] = {0};
        if (!ch) {
            unsigned index = row % IIP_LV_ROWS;
            if (!index) {
                for (unsigned j = 0; j < IIP_LV_ROWS; ++j) {
                    s->active_rows[j][1] = iip_ring_row(s, row+j)[1];
                }
            }
            memcpy(live, r, IIP_LV_SLOTS * sizeof(*r));
            live[1] = s->active_rows[index][1];
            r = live;
        }
"""
Y_HASH = '3d84ce7527d86374b9adfd909fc6b18cfc913efd7440fbc12519652fbafb4a83'


RUN_HASH = '90b4eefb180cb17d4ee008d73cea9aa3e7a5c84babd96e09bba5b91b9067a89e'


GROUP_HASH = 'e295e5db1b11c62da29781d006dc72e4f19d81f93bdab7fe43bea67b9fefb553'


EARLY_HASH = '4ca10688754f99e4ce78cabd9a845daccdb2fd9cdba480b9d0c36198787ac5d7'


def relink(mode):
    w1, running = mode == 'w1', mode == 'running'
    group = mode in ('group', 'prepare')
    with patch.object(base, 'relink'):
        active.relink()
    iip = base.OUT/'hw/arm/expeed6_iip.c'
    data = sub(iip.read_bytes(), b'    uint32_t lv_frames[2];',
               b'    uint32_t lv_frames[2];\n    uint32_t active_rows[4][IIP_WIN_EN_INST];')
    site = b'        const uint32_t *r = iip_ring_row(s, row);'
    latch = Y_ONLY if w1 else LATCH
    if running:
        latch = sub(Y_ONLY, b'            r = live;', br'''            extern bool lab_coding;
            if (lab_coding) {
                r = live;
            }''')
    if group:
        latch = sub(LATCH, b'            r = s->active_rows[index];', br'''            extern bool lab_coding;
            if (lab_coding) {
                r = s->active_rows[index];
            }''')
    data = sub(data, site, site+latch)
    # Pin a hold-only color arm; compile out both address interventions.
    begin = active.ROW.index(b'        if ((!strcmp')
    end = active.ROW.index(b'        fprintf', begin)
    iip.write_bytes(sub(data, active.ROW, active.ROW[:begin]+active.ROW[end:]))
    avc = base.OUT/'hw/arm/expeed6_h264.c'
    begin = active.READ.index(b'    if (!strcmp')
    end = active.READ.index(b'    g_autofree', begin)
    data = sub(avc.read_bytes(), active.READ, active.READ[:begin]+active.READ[end:])
    if running or group:
        slot = b'static Expeed6H264State *s_h264_master;'
        data = sub(data, slot, slot+b'\nbool lab_coding;')
        start = b'off == 0x440 && (val & 1)'
        for arm, enable in ((start, b'true'),
                            (b'off == H264_CMD && val == 0x2000', b'false')):
            site = b'} else if ('+arm+b') {'
            if arm == start and mode == 'prepare':
                # Observe the command at the existing arm trace point.
                trace = b'        if (off == 0x440 || off == H264_ENABLE || off == H264_CMD) {'
                data = sub(data, trace, br'''        if (off == H264_CMD && val == 0x800) {
            lab_coding = true;
        }
'''+trace)
            else:
                data = sub(data, site, site+b'\n            lab_coding = '+enable+b';')
    avc.write_bytes(sub(data, b'extern uint32_t active_y, active_c, active_w1;', b'extern uint32_t active_w1;'))
    expected = {'w1': Y_HASH, 'running': RUN_HASH, 'group': GROUP_HASH, 'prepare': EARLY_HASH,
                'color': EXPECTED, None: EXPECTED}[mode]
    with patch.multiple(base, FILES=(*base.FILES, pre.series.live.MIPU, pre.HDMI), EXPECTED=expected):
        base.relink()


if __name__ == '__main__':
    import os
    mode = os.environ.get("LAB_ACTIVE")
    relink(mode)
