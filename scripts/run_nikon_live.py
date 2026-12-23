"""Diagnostic live recording schedules, with a six-second closing window."""
import os
from unittest.mock import patch

import run_nikon_ddc as ddc
from run_nikon_preroll import KEYS as BASE

KEYS = dict(preroll_early=BASE['preroll_early'],
            live300='v@20,r@35,r@39,r@49.968',
            live360='v@20,r@35,r@39,r@51.97',
            live_twice='v@20,r@35,r@39,r@41.96,r@46,r@48.96')
ENDS = dict(live300=56, live360=58, live_twice=56)

if __name__ == '__main__':
    ddc.EXTENDED_ENDS.update(ENDS)
    ddc.SCHEDULES.update(KEYS)
    ddc.LONG_KEYS.update(KEYS)
    with patch.dict(os.environ, LAB_QMP_BARRIER='1'):
        ddc.main()
