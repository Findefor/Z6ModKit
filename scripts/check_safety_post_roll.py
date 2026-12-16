"""A successful IIP evaluation need not imply even one committed byte."""
import argparse
import json
from pathlib import Path
import re

import check_w8_row_selection as live

TRACE = live.TRACE.with_name('safety-post-roll.json')
NOTE = re.compile(r"^\S+: warning: z6ii: the IIP model writes (\d+) bytes at (0x[\da-f]+) "
                  r"at (\d+\.\d{3}) s, inside the RTOS's own memory .*refused .*$")


def output(fields, take, warning):
    stamp, turn, address = take
    assert list(map(int, fields[2:8])) == [stamp, 1, turn, 0, 4, 0]
    lo, hi = (int(s, 16) for s in fields[8:10])
    size, failed = map(int, fields[10:])
    assert failed == 0
    if size:
        assert not warning and size == 884736 and lo == address and hi-lo == 1528832
    else:
        assert lo == hi == 0 and warning
        assert warning == (1024, address, f'{stamp/1e9:.3f}')
    return size


def analyze(block):
    rows = block.splitlines()
    last = max(i for i, line in enumerate(rows) if re.match(r'^PX \d+ raw ', line))
    nal = [line.split() for line in rows if line.startswith('RS nal ')]
    end = int(nal[-1][2])
    floor_ns = int(rows[last].split()[1])*1_000_000
    assert 0 < end < floor_ns <= 34_000_000_000
    bounds = [(i, s.strip()) for i, s in enumerate(rows) if s.strip().startswith('VTIME-')]
    assert [s for _, s in bounds] == ['VTIME-AT 10', 'VTIME-AT 34', 'VTIME-END']
    assert bounds[2][0] == bounds[1][0]+1 and 'Traceback' not in block
    assert not any(s.startswith(('RS ', 'PX ', 'BY ')) or 'the IIP model writes' in s
                   for s in rows[bounds[1][0]:])
    settings, takes, calls, flagged, refused = {}, {}, {}, [], []
    warning = None
    for pos, line in enumerate(rows):
        if line.startswith('RS set '):
            live.program(settings, line.split())
        if pos <= last:
            assert 'the IIP model writes' not in line
            continue
        # VTIME labels are printed by the host after the observations.
        # Position before the label cannot date an otherwise unreported turn.
        if line.startswith('RS '):
            stamp = int(line.split()[2])
            assert floor_ns <= stamp <= 34_000_000_000, 'post-roll RS clock'
            floor_ns = stamp
        elif line.startswith('PX '):
            ms = int(line.split()[1])
            assert floor_ns//1_000_000 <= ms <= 34_000, 'post-roll PX clock'
            floor_ns = max(floor_ns, ms*1_000_000)
        if warning:
            assert line.startswith('RS out ')
        if line.startswith('RS take '):
            r = line.split()
            if r[3] != '1':
                continue
            t, n, k = int(r[2]), int(r[4]), int(r[5])
            assert n == len(takes)+1 and k == (n-1) % 8
            set_ns, word = settings[k, 4]
            assert word == r[8] and set_ns < t and t > (takes[n-1][0] if n > 1 else end)
            address = int(word, 16)
            takes[n] = (t, n, address)
            if 0xc1800000 <= address < 0xc6100000:
                flagged.append([n, word, set_ns, t])
        elif 'the IIP model writes' in line:
            match = NOTE.fullmatch(line)
            assert match
            warning = int(match[1]), int(match[2], 16), match[3]
        elif line.startswith('RS out '):
            r = line.split()
            if (r[3], r[6]) != ('1', '4'):
                assert not warning
                continue
            turn = len(takes)
            assert turn not in calls
            calls[turn] = output(r, takes[turn], warning)
            if warning:
                refused.append([turn, warning[0], *map(int, r[7:])])
                warning = None
    assert not warning
    return dict(last_nal_ns=end, turns=len(takes), programmed=flagged,
                completed=[k for k, count in calls.items() if count], refused=refused)


def validate(report):
    assert set(report) == set(live.CASES)
    counts = dict(good=(1, 14), complement=(0, 13), mixed=(5, 14),
                  unshifted=(1, 11), check162=(2, 14), base162=(2, 13))
    for name, run in report.items():
        assert run['turns'] == (126 if name in ('unshifted', 'base162') else 127)
        flagged = run['programmed']
        ok = run['completed']
        assert (len(flagged), len(ok)) == counts[name]
        for group in ([a[0] for a in flagged], ok):
            assert group == sorted(set(group)) and all(0 < k <= run['turns'] for k in group)
        for turn, word, write, take in flagged:
            assert 0xc1800000 <= int(word, 16) < 0xc6100000
            assert turn not in ok and run['last_nal_ns'] < write < take
        if name == 'mixed':
            assert run['refused'] == [[39, 1024, 0, 0, 0, 0, 0]]
            assert [39, 'c2d2db80', 30201718928, 30471216192] in flagged
            assert 37 in ok and 125 in ok and run['last_nal_ns'] == 28353153640
        else:
            assert not run['refused']


def capture(root, name):
    record, _ = live.capture(root, name)
    assert record == json.loads(live.TRACE.read_text())[name]
    case = 'ordinary' if name == 'mixed' else 'plain'
    _, block = (root/(name+'.log')).read_text().split(f"Case: {record['build']} {case}\n")
    return analyze(block)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('enable assertions')
    result = ({k: capture(args.root, k) for k in live.CASES}
              if args.root else json.loads(TRACE.read_text()))
    validate(result)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        assert result == json.loads(TRACE.read_text())
        for name, r in result.items():
            print(name, 'PASS', len(r['completed']), 'nonempty W4 outputs,', len(r['refused']), 'empty refusals')
