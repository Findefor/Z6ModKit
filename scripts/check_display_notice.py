"""Check public HDMI notices or repeat the stock slices on local masters."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from check_avc_profile_state import TRACE as PROFILE, validate_slices
from trace_display_notice import CASES, SITES, replay

TRACE = PROFILE.with_name('avc-display-notice.json')
# Observed reset store, connect and disconnect property-packet pointers.
PACKETS = {
    'C1.70': (0x1035d220, 0xc2452070, 0xc24610e8),
    'C1.62': (0x1035c2c8, 0xc244f3c8, 0xc245e440),
}
CONNECTED = {'connected', 'wake3', 'depth1', 'no_request'}
SINGLE = {'depth1': 'eight_bit', 'short': 'short', 'no_request': 'no_request'}


def timeline(build, name):
    """Specify order across queue, state machine, changed packet and later gate."""
    d = SITES[build]
    _, first, last = PACKETS[build]
    yes = name in CONNECTED
    service = ['service', 0, 0]
    events = [['handler', 1, 0], ['handler', 5, 0], ['register', d.callback+1, 0, 2]]

    def report(value):
        packet, code = (d.queue+0x70, 0x2c) if value else (d.queue+0x8c, 0x2d)
        events.extend([['report', 0x42061200, value], ['post', packet, code]])
        if name != 'queued':
            events.extend([['receive', packet, code], ['handler', code, 0]])

    def later(channel, state, mode, gate, effective):
        events.extend([['boundary', channel, state, mode, gate, effective],
                       ['builder'], ['choice', mode, mode]])
        if mode:
            events.extend([['status', 0], ['second', 0]])
        events.append(['fallback', 3])

    if name != 'short':
        report(1)
        if name != 'queued':
            events.append(['guard', 2 if name == 'battery' else 1,
                           {'wake2': 2, 'wake3': 3}.get(name, 1), int(name != 'early'), 1, 1])
    if yes:
        events.extend([['transition', 0, 1], ['transition', 1, 2], service,
                       ['check', 4], service, ['admit', 1], ['submit', 0x3300, 1, 1],
                       ['packet', first, 0x3300, 1], service, ['transition', 2, 3],
                       ['transition', 3, 4], service, ['resolve', first, 1, 0]])
    state = (1, 4, 1) if yes else (0, 0, 0)
    later(*state, 1, 0)
    if name not in SINGLE:
        later(*state, 0, 1)
        report(0)
        if yes:
            events.extend([['transition', 4, 6], service, service, ['submit', 0x3300, 0, 1],
                           ['packet', last, 0x3300, 0], service, ['transition', 6, 7],
                           ['transition', 7, 1], service, ['resolve', last, 0, 1]])
        elif name != 'queued':
            events.extend([['transition', 0, 1], service])
        if name == 'queued':
            later(0, 0, 0, 0, 1)
        else:
            later(2, 1, 0, 0, 1)
    return events


def validate(build, data):
    """Reject missing observations, forced branch claims and a conflated dirty pass."""
    d = SITES[build]
    baseline = json.loads(PROFILE.read_text())[build]
    validate_slices(build, baseline)
    assert set(data) == set(CASES)
    for name, row in data.items():
        expected = deepcopy(baseline[SINGLE.get(name, 'eligible')])
        if name not in SINGLE:
            del expected['parameters'], expected['off']['parameters']
        stores = [[PACKETS[build][0], 0, 0]]
        reads = []
        if name in CONNECTED:
            phases = [expected] if name in SINGLE else [expected, expected['off']]
            for off, phase in enumerate(phases):
                phase['dirty'].insert(0, [0x3300])
                phase['work'].insert(0, [2, 0])
                stores.append([0x10101a8e, off, 1-off])
            reads = [[d.status+2, d.status_cell, 0]] * len(phases)
        assert row == dict(result=expected, timeline=timeline(build, name),
                           stores=stores, reads=reads), (build, name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without -O')
    paths = {'C1.70': args.master_170, 'C1.62': args.master_162}
    saved = {} if args.json and all(paths.values()) else json.loads(TRACE.read_text())
    output = {}
    for build, path in paths.items():
        if path:
            image = path.read_bytes()
            data = {name: replay(image, build, case) for name, case in CASES.items()}
        else:
            data = saved[build]
        validate(build, data)
        output[build] = data
        if not args.json:
            assert data == saved[build]
            print(build, 'stock replay' if path else 'public observations', len(data), 'PASS')
    if args.json:
        print(json.dumps(output, separators=(',', ':')))


if __name__ == '__main__':
    main()
