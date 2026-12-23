"""One late HPD assertion after the first REC key; no guest decision altered."""
from pathlib import Path
from unittest.mock import patch

import relink_nikon_w1_series as series
from relink_nikon_w1_series import base

HDMI = 'hw/arm/expeed6_hdmi.c'
EXPECTED = '3741ac2807346777682f74db4d944a81f9111dbbdf58a6caed11ee7b2d12ebe9'


def relink():
    with patch.object(base, 'relink'):
        series.relink()
    data = base.pinned(Path('..') / HDMI, '956fb1a39d5c5977a06594511e4ffcdb3c68134492b7f43c4d8d8e709c746a8e')
    edge = b'timer_mod(timer_new_ms(QEMU_CLOCK_VIRTUAL, lab_edge, s), 22000);'
    if data.count(edge) != 1:
        raise ValueError('ambiguous HPD timer')
    (base.OUT / HDMI).write_bytes(data.replace(edge, edge.replace(b'22000', b'36000')))
    for name, old, new in [(series.live.MIPU, b'g <= 128', b'g <= 600'),
                           ('hw/arm/expeed6_iip.c', b'd <= 131', b'd <= 603')]:
        path = base.OUT / name
        data = path.read_bytes()
        if data.count(old) != 1:
            raise ValueError('ambiguous observation horizon')
        path.write_bytes(data.replace(old, new))
    with patch.multiple(base, FILES=(*base.FILES, series.live.MIPU, HDMI), EXPECTED=EXPECTED):
        base.relink()


if __name__ == '__main__':
    relink()
