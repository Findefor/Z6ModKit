"""Append the existing read-only codec staging observer to the #99 recorder."""

import inspect
import sys
from unittest.mock import patch

import run_nikon_ddc as ddc
from run_nikon_preroll import KEYS
import run_w8_finalization as finalization


TAGS = ('result', 'stage', 'threshold', 'tail', 'rounded', 'return', 'notice', 'accepted',
        'writer', 'queued', 'request', 'file', 'container', 'stored')


def main(extra_observer=''):
    if len(sys.argv) < 3 or sys.argv[1] != 'capture' or sys.argv[2] not in ddc.full.MASTERS:
        raise SystemExit('expected capture C1.70 or capture C1.62 and the #99 pre-roll arguments')
    index = int(sys.argv[2] == 'C1.62')
    sites = {tag: finalization.SITES[tag][index] for tag in TAGS}
    source = inspect.getsource(finalization.probes).replace('def probes(', 'def observe_staging(', 1)
    source = source.replace("'events.jsonl'", "'stage.jsonl'").replace("'codec.264'", "'stage.264'")
    staging = f'\n{source}\nobserve_staging({sites!r}, None)\n' + extra_observer
    getsource = inspect.getsource

    def observers(obj):
        value = getsource(obj)
        return value+staging if obj is ddc.observe_ddc else value

    with patch.object(inspect, 'getsource', observers), patch.dict(ddc.SCHEDULES, KEYS), patch.dict(ddc.LONG_KEYS, KEYS):
        ddc.main()


if __name__ == '__main__':
    main()
