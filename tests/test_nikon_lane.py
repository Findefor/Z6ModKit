import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_lane import CALLERS, POOL, SITES, events, trace


def fixture(build, recording=True, depth=0):
    s = SITES[build]
    lr, ret = CALLERS[build]
    lines = ['TP 10 start']

    def add(tag, *args):
        cpu = int(tag in ('callback', 'pack', 'commit'))
        prefix = str(len(lines)+100 if tag == 'bus' else cpu)
        lines.append('LN '+tag+' '+prefix+' '+' '.join(format(n, 'x') for n in args))

    def packet(enable, mask, site, old, new):
        entry = s.enable if enable else s.disable
        add('callback', enable, 0x4000, mask)
        add('packet', enable, 0x5000, entry | 1, mask)
        add('update', entry+(0xc1 if enable else 0x53), mask, enable)
        add('template', site, s.template, mask, enable, old, new)
        if mask == 2:
            add('stored', s.template, new)

    def format_change(flags, pitch):
        wide = pitch == 3024
        sig = (flags, 0, depth, 0x4040104, 1080)
        obj = 0x6000
        y = 0x100000
        c = y + pitch*1130
        add('copy', 0x10ac, s.template, 0x428, flags)
        add('copied', 0x10ac, flags)
        for site in (13, 14):
            add('snapshot', site, 0x1000, *sig)
        # Reuse of the same address for a new epoch is intentional.
        for src, dst in ((0x1000, 0x2000), (0x2000, 0x1000)):
            add('bridge', 29, dst, src, 0x2f90, *sig)
            add('bridge', 30, dst, src, 0x9000, *sig)
        if flags == 1 or wide:
            add('pool', 0x3000, 11 if wide else 10, 0x1000, flags, depth, sig[3])
        add('gate', obj, 26, 0x1000, 0, flags, depth, sig[3])
        d = (pitch << 16 | (0x201 if wide else 2), 2014 << 16 | pitch, 0x7de046a, 0x4046a, 4, y, c)
        add('desc', 17, obj+24, 26, *d)
        add('transfer', 21, obj, 0x7000, POOL[build].copy | 1, d[0], y, c)
        add('desc', 18, 0x7018, 0x3000, *d)
        add('pack', 0x8000, 0x3000)
        words = (0x9010001 if wide else 0x9000201, 0x15500, 0, 0, pitch, pitch, 0, 0, 0x46a07de, 0, c-y, 0, 0)
        add('commit', 0x8000, 0x20100000, *words)
        add('bus', *words)

    add('api', 1, ret+0x72, 1, 0, 0)
    add('request', ret+0x78, 1, 1, 0x9010)
    add('decision', 0, 1, 1, 0x9000)
    packet(1, 1, 8, 0, 1)
    add('api', 0, ret+0x3c, 0, 1, 0)
    packet(0, 2, 10, 1, 1)
    add('request', lr, 1, 1, 0x8810)
    add('decision', 1, 1, 1, 0x8800)
    add('wait', 27, 2, 0, 0x8800, lr)
    if recording:
        format_change(1, 2016)
    add('wait', 28, 1, 0, 0x8800, lr)
    add('issue', 0, 1, 0, 0x8800)
    add('api', 1, ret, 0, 1, 0)
    packet(1, 2, 9, 1, 5)
    format_change(5, 2016 if depth else 3024)
    return lines


class Lane(unittest.TestCase):
    def test_scoped_contrasts(self):
        for build in CALLERS:
            for recording, depth, expected in ((True, 0, [2016, 3024]), (False, 0, [3024]), (True, 1, [2016, 2016])):
                run = trace(events(fixture(build, recording, depth)), build, recording, depth)
                self.assertEqual([r['pitch'] for r in run['channels']], expected)

    def test_drop_each_witness(self):
        lines = fixture('C1.70')
        for n in range(1, len(lines)):
            with self.subTest(line=n), self.assertRaises(ValueError):
                trace(events(lines[:n]+lines[n+1:]), 'C1.70', True, 0)

    def test_wrong_owner_or_value(self):
        lines = fixture('C1.70')
        for tag, field in [('api', 4), ('wait', 6), ('packet', 5), ('callback', 2), ('template', 4),
                           ('stored', 4), ('copy', 3), ('snapshot', 5), ('bridge', 5), ('pool', 4),
                           ('gate', 7), ('transfer', 2), ('transfer', 3), ('desc', 4), ('desc', 6),
                           ('pack', 4), ('commit', 3), ('bus', 8), ('bus', 13)]:
            changed = lines.copy()
            i = max(i for i, line in enumerate(lines) if line.startswith('LN '+tag+' '))
            fields = lines[i].split()
            fields[field] = format(int(fields[field], 16) ^ 1, 'x')
            changed[i] = ' '.join(fields)
            with self.subTest(tag=tag, field=field), self.assertRaises(ValueError):
                trace(events(changed), 'C1.70', True, 0)

    def test_mixed_clock_or_guest(self):
        lines = fixture('C1.62')
        for mix in (lines+['TP 1 reset'], lines+['LN fault 0'], lines+lines):
            with self.assertRaises(ValueError):
                trace(events(mix), 'C1.62', True, 0)
        with self.assertRaises(ValueError):
            trace(events(lines), 'C1.70', True, 0)
