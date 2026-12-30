from hashlib import sha256
import json
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_avc46_layout as layout


class Layout(unittest.TestCase):
    def setUp(self):
        y, c = layout.CARD, layout.CARD+layout.GAP
        self.bounds = [(y, c), (c, y+layout.SLOT)]
        self.packet = list(struct.unpack('<7I', struct.pack(
            '<BB9H2I', 2, 0, 1920, 1920, 1920, 1088, 1920, 1080, 0, 0, 0, y, c)))
        self.pop = [0x4380780, y, 1920, c, 1920]

    def test_alignment_operands_not_just_output_addresses(self):
        y, c = self.packet[5:]
        self.assertEqual(list(layout.card_slot(0, y+511, y, c+255, c)), self.bounds)
        for args in ((0, y+510, y, c+255, c), (0, y+511, y, c+254, c),
                     (1, y+511, y, c+255, c)):
            with self.assertRaisesRegex(ValueError, 'alignment'):
                layout.card_slot(*args)

    def test_exact_bounds_and_last_rows(self):
        (y, ly, ey), (c, lc, ec) = layout.planes(self.packet, self.bounds, self.pop)
        self.assertEqual((ly-y, ey-y, c-ey), (1079*1920, 2073600, 23040))
        self.assertEqual((lc-c, ec-y, self.bounds[1][1]-ec), (539*1920, 3133440, 247808))
        self.assertEqual(layout.interval(c, 0, 544, 1920, 1920, self.bounds[1])[2]-y, 3141120)
        self.assertEqual(layout.interval(8, 4, 2, 16, 10, (8, 38)), (12, 28, 38))

    def test_each_plane_has_its_own_bound(self):
        for i, size in enumerate((2073600, 1036800)):
            bounds = self.bounds[:]
            lo = bounds[i][0]
            bounds[i] = (lo, lo+size-1)
            with self.assertRaisesRegex(ValueError, 'outside'):
                layout.planes(self.packet, bounds, self.pop)

    def test_reversed_independent_allocations_one_shift(self):
        y, c = 0x90000000, 0x60000000
        self.packet[3] |= 8 << 16
        self.packet[5:] = y, c
        pop = [0x4380780, y+8, 1920, c+8, 1920]
        bounds = [(y, y+2073608), (c, c+1036808)]
        layout.planes(self.packet, bounds, pop)
        for k in (1, 3):
            for delta in (-8, 8):
                bad = pop[:]
                bad[k] += delta
                with self.assertRaisesRegex(ValueError, 'adapter'):
                    layout.planes(self.packet, bounds, bad)

    def test_swap_and_pitch(self):
        for j in (0, 1):
            packet = self.packet[:]
            packet[j] += (1 << 16) if j == 0 else 1
            with self.assertRaisesRegex(ValueError, 'layout'):
                layout.planes(packet, self.bounds, self.pop)
        self.pop[1], self.pop[3] = self.pop[3], self.pop[1]
        with self.assertRaisesRegex(ValueError, 'adapter'):
            layout.planes(self.packet, self.bounds, self.pop)
        self.packet[5:] = reversed(self.packet[5:])
        with self.assertRaisesRegex(ValueError, 'outside'):
            layout.planes(self.packet, self.bounds, self.pop)

    def test_alias_or_short_work_area(self):
        def check(base, size):
            layout.distinct(layout.CARD+layout.SLOT*2, base, size,
                            (base+layout.WORK, base+2*layout.WORK))

        check(0x80000000, 0x8ff000)
        for base, size in ((layout.CARD, 0x8ff000), (layout.CARD-layout.WORK, 0x8ff000),
                           (0x80000000, 0x8fefff)):
            with self.assertRaises(ValueError):
                check(base, size)

    def test_owner_identity_and_setup_registers(self):
        base, y, obj = 0x80000000, layout.CARD, 0x10000
        setup = (base+layout.WORK, base+2*layout.WORK)
        ordered = [('lookup', y, layout.SLOT, 240, 0),
                   ('store', obj, y), ('seed', obj, 0, layout.SLOT)]
        hooks = dict(buffers46=[[3, base, 0x8ff000]],
                     split46=[[base, setup[0], layout.WORK, 3*layout.WORK, 0, 2*layout.WORK]],
                     store46=[[0x404, setup[0]], [0x408, setup[1]]],
                     pool46=[[240*layout.SLOT, 0, 0, 0, 0x2c, 0, 0, 240]],
                     lookup46=[[0, layout.SMALL+k*0x36000, 0, layout.SMALL, 0x36000, 6]
                               for k in range(6)])
        args = (hooks, [dict(constructed=1)], setup)
        self.assertEqual(layout.allocation(*args, ordered)['seeded'], 1)
        with self.assertRaisesRegex(ValueError, 'owner'):
            layout.allocation(*args, ordered[:2]+[('seed', obj+4, 0, layout.SLOT)])
        hooks['store46'].pop()
        with self.assertRaisesRegex(ValueError, 'setup'):
            layout.allocation(*args, ordered)

    def test_foreign_event_or_owner_generation(self):
        events = [['start', 1], ['owner', 5], ['joined', 0]]
        seal = sha256(b'["start", 1]\n["owner", 5]\n["joined", 0]\n').hexdigest()
        cfg = json.dumps(dict(build='C1.70', case='record', master=layout.rom.BUILDS['C1.70'][0],
                              final={'events.jsonl': seal}))
        layout.bind_session(cfg, events, 'C1.70')
        events[1][1] += 1
        with self.assertRaisesRegex(ValueError, 'foreign'):
            layout.bind_session(cfg, events, 'C1.70')

    def test_two_banks_and_missing_evidence(self):
        lines, owners, pairs = [], [], []
        for j in range(6):
            obj = 0x20000000 + 128*j
            y = layout.CARD + j*layout.SLOT
            c = y + layout.GAP
            pairs.append((y, c))
            packet = self.packet[:5] + [y, c]
            lines.extend([f'LE {j} 0 19 103098b6 {c:x} {c+255:x} {y:x} 1 {obj:x} 0 0 {y+511:x} 0 0 0',
                          f'TP {j} stop 1 0 0'])
            owners.append(['owner', 0, obj+24, 1, 0, 0, 0, packet, packet+[0]])
            regs = [0]*15
            regs[4], regs[7] = 1, j % 3
            data = [*regs, 0x30, 5, 0x4380780, y, 1920, c, 1920]
            lines.append('SC35 104a473a 1 0 0 0 0 '+' '.join(f'{v:x}' for v in data))
        for bank in (0, 1):
            for slot, rank in enumerate((2, 0, 1)):
                for plane, value in enumerate(pairs[3*bank+rank]):
                    lines.append(f'TP 20 slot 1084 {32*bank+4*slot+plane} {value}')
        y, c = pairs[2]
        lines.extend([f'PX 2 path 4 1 {y:x} {c:x} 1920 1080 1920 1920',
                      f'PX 2 w1 4 8 0 {y:x} {c:x} 0 0 2073600 1036800',
                      f'TP 3000000 sync 0 0 {y} 8207', f'PX 3 read 0 0 {y:x} {c:x} 0 0',
                      'TP 4000000 sync 1 1 0 8207'])
        self.assertEqual(layout.clip(lines, owners, 'C1.70')['bank_groups'], 2)
        for k in (0, 1, 2, 19, -2, -1):
            damaged = lines[:]
            del damaged[k]
            with self.assertRaises(ValueError):
                layout.clip(damaged, owners, 'C1.70')
        owners[0][2] = owners[1][2]
        with self.assertRaisesRegex(ValueError, 'owner'):
            layout.clip(lines, owners, 'C1.70')
