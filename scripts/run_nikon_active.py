"""Cold capture for an active-stream diagnostic ELF (no input movie or route)."""
import os
from unittest.mock import patch

from run_nikon_live import ddc, KEYS, ENDS


def configure(mode):
    if mode not in ('off', 'color', 'w8', 'route', 'handoff'):
        raise ValueError('set LAB_ACTIVE for this diagnostic ELF')
    ddc.EXTENDED_ENDS.update(live300=ENDS['live300'])
    for k in ('preroll_early', 'live300'):
        ddc.SCHEDULES[k] = ddc.LONG_KEYS[k] = KEYS[k]


if __name__ == '__main__':
    configure(os.environ.get('LAB_ACTIVE'))
    with patch.dict(os.environ, LAB_QMP_BARRIER='1'):
        ddc.main()
