"""One user input between clips via the live guest mapping, never a color callback."""
import os
from unittest.mock import patch

import run_nikon_stream as stream


def pair_source(original):
    marker = "                if self.tag.endswith('_message'):"
    code = original()
    if code.count(marker) != 1:
        raise ValueError('unexpected observer')
    # One existing phase-7 stop after the first writer close. The byte is
    # inside the synthetic spacer, not the EG module or a configuration.
    setting = """                if self.tag == 'phase' and state['phase'] == 7 and not switch43:
                    address = 0x1001f100
                    before = mem(address, 1)
                    if before != 1:
                        raise ValueError('unexpected switch state')
                    cpu.write_memory(address, bytes(1))
                    switch43.append([address, before, mem(address, 1)])
                    state['choice43'] = switch43[0]
"""
    return 'switch43 = []\n'+code.replace(marker, setting+marker)


def main():
    if os.environ.get('LAB_SESSION43') != 'M1' or os.environ.get('LAB_EVERY43'):
        raise ValueError('requires the regular guest M1 and base encoder')
    stop = os.environ.get('LAB_SECOND_STOP', '45')
    if stop not in ('45', '44.92', '44.42'):
        raise ValueError('unknown second key')
    start = '41.50' if stop == '44.42' else '42'
    schedule = f'v@20,r@35,r@38,r@{start},r@{stop}'
    producer = stream.producer
    original = producer.source
    with patch.object(producer, 'source', lambda: pair_source(original)), \
            patch.dict(producer.ddc.SCHEDULES, after_wide=schedule), \
            patch.dict(producer.ddc.LONG_KEYS, after_wide=schedule):
        stream.main()


if __name__ == '__main__':
    main()
