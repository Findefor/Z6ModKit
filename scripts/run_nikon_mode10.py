"""Replay stock FHD30 input; double_162 names the existing three-key sequence, not a build."""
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
    schedule = sys.argv[-3]
    saved = int(os.environ['SAVED_OUTPUT'])
    rate = int(os.environ['FHD_INPUT'])
    if ((lane, schedule) not in {('cfg', 'double_162'), ('cfg', 'same_pair'),
                                 ('wire', 'single_162'), ('wire', 'resume')} or
            sys.argv[1] != 'capture' or os.environ['LAB_STREAM'] != lane or
            sys.argv[6:] != ['--arm', 'drop', '--tone', 'nlog', '--observer', 'rec',
                             '--depth', '10', '--schedule', schedule, '--end-at', '48'] or
            rate != 4 or saved != 0):
        raise ValueError('different contrast')
    source = fhd.standard
    settings = inputs(source(1, 10, 'nlog'), saved)
    with patch.object(stream.producer.ddc, 'request', return_value=settings):
        stream.main()
