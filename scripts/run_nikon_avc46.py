"""First clip of the guest menu sequence; change one button, not guest state."""
import os
from pathlib import Path
from unittest.mock import patch

import run_nikon_menu as menu


def schedule(choice, original=menu.schedule):
    if choice not in ('On', 'Off'):
        raise ValueError('need On or Off')
    keys, times, _ = original('triple')
    keys = keys.split(',r@42,')[0]
    if choice == 'Off':
        keys = keys.replace('up@29.8,', 'right@29.8,')
    return keys, tuple(t for t in times if t < 42), 42


def main():
    ddc = menu.stream.producer.ddc

    class Witness(ddc.ProcessWitness):
        def Popen(self, cmd, *args, **kwargs):
            if isinstance(cmd, list) and '-qmp' in cmd and Path.cwd().name == 'record':
                lane = os.environ['LAB_LANE']
                cmd = [cmd[0], '-plugin', f'/observer.so,build=C1.{lane[1:]}',
                       '-trace', 'enable=memory_region_ops_write',
                       '-trace', 'enable=memory_region_ops_read', *cmd[1:]]
            return super().Popen(cmd, *args, **kwargs)

    with patch.object(menu, 'schedule', schedule), patch.object(ddc, 'ProcessWitness', Witness):
        menu.main()


if __name__ == '__main__':
    main()
