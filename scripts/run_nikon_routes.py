"""Run one standard cold recipe with a persistent input, never a live setter."""
import os
import sys
from unittest.mock import patch

import run_nikon_stream as stream
import run_nikon_display24 as fhd


def inputs(defaults, saved):
    # 0x0100 is group 1, index 0. Explicitly include zero in both controls.
    if saved not in (0, 1, 2) or 0x100 in dict(defaults):
        raise ValueError('unexpected saved selector')
    return defaults + [(0x100, saved)]


if __name__ == '__main__':
    build = sys.argv[2]
    lane = {'C1.70': 'cfg', 'C1.62': 'wire'}[build]
    schedule = 'same_pair' if lane == 'cfg' else 'single_162'
    saved = int(os.environ['SAVED_OUTPUT'])
    rate = int(os.environ['FHD_INPUT'])
    if (sys.argv[1] != 'capture' or os.environ['LAB_STREAM'] != lane or
            sys.argv[6:] != ['--arm', 'drop', '--tone', 'nlog', '--observer', 'rec',
                             '--depth', '10', '--schedule', schedule, '--end-at', '48'] or
            (rate == 6 and (build != 'C1.70' or saved != 0)) or rate not in (4, 6)):
        raise ValueError('different contrast')
    source = fhd.request if rate == 6 else fhd.standard
    settings = inputs(source(1, 10, 'nlog'), saved)
    with patch.object(stream.producer.ddc, 'request', return_value=settings):
        stream.main()
