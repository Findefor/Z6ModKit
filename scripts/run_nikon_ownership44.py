"""Stage-43 observer plus a passive lifetime probe. No new guest/model code."""
from hashlib import sha256
import os
from pathlib import Path
from unittest.mock import patch

import run_nikon_session_pair as pair
import run_nikon_stream as stream


PLUGIN = 'f705ad540e9dbf20dfb6a759db9b0331ab50c3f5516a235f8beb32c62acfac4d'


def main():
    lane = os.environ['LAB_LANE']
    plugin = Path('/observer.so')
    if lane not in ('170', '162') or sha256(plugin.read_bytes()).hexdigest() != PLUGIN:
        raise ValueError('unknown probe or lane')
    if os.environ['LAB_SESSION43'] != 'M1':
        raise ValueError('requires the stage-43 guest function')
    paired = os.environ.get('LAB_SECOND_STOP') == '44.92'
    if not paired:
        if os.environ.get('LAB_EVERY43') != '1' or 'LAB_SECOND_STOP' in os.environ:
            raise ValueError('requires the per-input AVC and single clip')
        schedule = 'v@20,r@35,r@38.50'
        stream.producer.ddc.SCHEDULES['after_wide'] = schedule
        stream.producer.ddc.LONG_KEYS['after_wide'] = schedule

    class Observer(stream.producer.ddc.ProcessWitness):
        def Popen(self, cmd, *args, **kwargs):
            if isinstance(cmd, list) and '-qmp' in cmd and Path.cwd().name == 'record':
                cmd = [cmd[0], '-plugin', f'{plugin},build=C1.{lane[1:]}', *cmd[1:]]
            return super().Popen(cmd, *args, **kwargs)

    with patch.object(stream.producer.ddc, 'ProcessWitness', Observer):
        if paired:
            pair.main()
        else:
            stream.main()


if __name__ == '__main__':
    main()
