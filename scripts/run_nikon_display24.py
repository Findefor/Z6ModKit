"""C1.70 only: one saved FHD rate input before boot; unchanged sink and 30p tools."""
import os
import sys
from unittest.mock import patch

import run_nikon_stream as stream


def request(dimension, depth, tone):
    if (dimension, depth, tone) != (1, 10, 'nlog'):
        raise ValueError('not the FHD N-Log input')
    return [(key, 6 if key == 0xc02 else value)
            for key, value in standard(dimension, depth, tone)]


standard = stream.producer.ddc.request


if __name__ == '__main__':
    if (sys.argv[1:3] != ['capture', 'C1.70'] or os.environ['LAB_STREAM'] != 'cfg'
            or sys.argv[6:] != ['--arm', 'drop', '--tone', 'nlog', '--observer', 'rec',
                                '--depth', '10', '--schedule', 'same_pair', '--end-at', '48']):
        raise ValueError('different display rate control')
    with patch.object(stream.producer.ddc, 'request', request):
        stream.main()
