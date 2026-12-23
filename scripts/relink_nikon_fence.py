"""Test one IRQ edge in the model. Do not retain, latch or rewrite buffers."""
from unittest.mock import patch

import relink_nikon_active as active
from relink_nikon_active import base, pre, sub

EXPECTED = 'f1487fa271af8a696f9256d299be74bdbba27fdd20f8120edd78b4eb1bd8b23a'


RUNNING = 'acf2f5ec2f37f7fea55b6686a2ee1916d84557025080906c1bb28a9614c8a829'


def relink(running=False):
    with patch.object(base, 'relink'):
        active.relink()
    # Same color hold as the control, neither of its address experiments.
    iip = base.OUT/'hw/arm/expeed6_iip.c'
    begin = active.ROW.index(b'        if ((!strcmp')
    end = active.ROW.index(b'        fprintf', begin)
    data = sub(iip.read_bytes(), active.ROW, active.ROW[:begin]+active.ROW[end:])
    site = b'        if (row % IIP_LV_ROWS == IIP_LV_ROWS - 1) {'
    iip.write_bytes(sub(data, site, br'''        extern bool lab_window;
        unsigned edge = (!ch && lab_window) ? 0 : IIP_LV_ROWS - 1;
        if (row % IIP_LV_ROWS == edge) {'''))
    avc = base.OUT/'hw/arm/expeed6_h264.c'
    begin = active.READ.index(b'    if (!strcmp')
    end = active.READ.index(b'    g_autofree', begin)
    data = sub(avc.read_bytes(), active.READ, active.READ[:begin]+active.READ[end:])
    slot = b'static Expeed6H264State *s_h264_master;'
    data = sub(data, slot, slot+b'\nbool lab_window;')
    trace = b'        if (off == 0x440 || off == H264_ENABLE || off == H264_CMD) {'
    condition = br'''        if (off == H264_CMD && (val == 0x800 || val == 0x2000)) {
            lab_window = val == 0x800;
        }
'''
    if running:
        condition = br'''        if (off == 0x440 && (val & 1)) {
            lab_window = true;
        } else if (off == H264_CMD && val == 0x2000) {
            lab_window = false;
        }
'''
    data = sub(data, trace, condition+trace)
    avc.write_bytes(sub(data, b'extern uint32_t active_y, active_c, active_w1;', b'extern uint32_t active_w1;'))
    with patch.multiple(base, FILES=(*base.FILES, pre.series.live.MIPU, pre.HDMI), EXPECTED=RUNNING if running else EXPECTED):
        base.relink()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--running', action='store_true', help='switch only on AVC +440 enable')
    relink(parser.parse_args().running)
