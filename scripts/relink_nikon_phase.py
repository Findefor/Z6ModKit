"""Vary only the initial free-running AVC deadline, never a buffer address."""
import os
from unittest.mock import patch

import relink_nikon_active as active
import relink_nikon_handoff as bound
from relink_nikon_active import base, pre, sub

HASH = {'color': '78927c7a17fbbd495e3124c382bb52277c8274de935b4289dc7821de50473716',
        'handoff': '409de2ff70b0d45255a434f5d8492f1567b1cd430ac47002e6f8d628fcc0edcf'}


def relink(mode):
    variant = {'color': active, 'handoff': bound}[mode]
    with patch.object(base, 'relink'):
        variant.relink()
    avc = base.OUT/'hw/arm/expeed6_h264.c'
    avc.write_bytes(sub(avc.read_bytes(), b'int skew = getenv("LAB_LATE_CLOCK") ? 38 : 0;',
                        b'int skew = getenv("LAB_EARLY") ? -2 : 2;'))
    with patch.multiple(base, FILES=(*base.FILES, pre.series.live.MIPU, pre.HDMI), EXPECTED=HASH[mode]):
        base.relink()


if __name__ == '__main__':
    relink(os.environ['LAB_ACTIVE'])
