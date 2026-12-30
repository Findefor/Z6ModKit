"""Synthetic AVC controls: no firmware, scene or captured payloads."""
from collections import deque
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_packet_order as order


def fixture(count=60):
    """Emit identity-order builder records, including two programmed but unread tails."""
    batches = deque()
    lines = []
    digest = '0'*64
    clock = 0

    def emit(tag, fields):
        nonlocal clock
        clock += 1
        lines.append(f'{tag} {clock} {fields}')

    def program(g):
        bank = g % 2
        records = []
        batches.append((len(lines)-1, bank, records))
        for j in range(3):
            q = g*3+j+1
            y = q*0x400000
            pair = [y, y+0x1ffe00]
            records.append(dict(q=q, frame=q, factory=q, work=1, refresh=0, cfg=1,
                                ordinal=q, descriptor=1, packet=(), submit=0, guard=0,
                                enqueue=0, pair=pair))
            for k, address in enumerate(pair):
                emit('TP', f'slot 1084 {bank*32+4*j+k} {address}')

    program(0)
    program(1)
    for g in range(count//3):
        bank = g % 2
        for j in range(3):
            n = g*3+j
            y = (n+1)*0x400000
            head = (g+bank)*3+1
            emit('TP', f'sync {n} 0 {head*0x400000} 8207')
            lines.extend([f'DI {clock} {n} {bank*32+4*j} {y:x} {y+0x1ffe00:x} {digest}',
                          f'VF {clock} nal {n} 1 1 {digest}'])
        mask = 0x10000 << bank
        emit('OW', f'status {n+1} {mask}')
        emit('OW', f'ack {n+1} {mask} {mask}')
        program(g+2)
    emit('TP', f'sync {count} 1 0 8207')
    return lines, batches


class PacketOrder(unittest.TestCase):
    def test_measured_crossing_inside_drain(self):
        for edge in (1, 3):
            group = [dict(t=2*i, phase=3 if i < edge else 4) for i in range(6)]
            normalized = order.span(group, [2*edge-1])
            self.assertEqual([r['phase'] for r in normalized], [4]*5)
            self.assertEqual([r['phase'] for r in group], [3]*edge+[4]*(6-edge))
            for bad in ([], [2*edge], [2*edge+1], [1, 5]):
                with self.assertRaises(ValueError):
                    order.span(group, bad)

    def test_not_assigned_by_formula(self):
        for count in (60, 75):
            records = order.loads(*fixture(count), expected=count)
            self.assertEqual([r['q'] for r in records], list(range(1, count+1)))
            with self.assertRaisesRegex(ValueError, 'rotation counterexample'):
                order.check_formula(records)

    def test_whole_descriptor_only(self):
        popped = [dict(pair=[1, 2]), dict(pair=[3, 4]), dict(pair=[5, 6])]
        data = [3110400, 3, 4, 3110400, 5, 6, 3110400, 1, 2]
        self.assertEqual(order.match_descriptors(popped, data), [popped[1], popped[2], popped[0]])
        data[2], data[5] = data[5], data[2]
        with self.assertRaisesRegex(ValueError, 'foreign builder pair'):
            order.match_descriptors(popped, data)
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            order.match_descriptors([popped[0], popped[0], popped[1]], data)

    def test_broken_chains(self):
        for prefix, replacement, error in (
                ('TP 2 ', 'TP 2 slot 1084 1 99', 'wrong program'),
                ('DI 13 ', None, 'foreign VCL'),
                ('VF 13 ', None, 'misordered sync'),
                ('OW 17 ', 'OW 17 ack 3 65536 131072', 'wrong W1C'),
                ('OW 17 ', None, 'interrupted bank'),
                ('TP 18 ', 'TP 18 slot 1084 32 29360128', 'live bank')):
            lines, batches = fixture()
            k = next(i for i, s in enumerate(lines) if s.startswith(prefix))
            if replacement is None:
                del lines[k]
            else:
                lines[k] = replacement
            with self.subTest(prefix=prefix), self.assertRaisesRegex(ValueError, error):
                order.loads(lines, batches)
        with self.assertRaisesRegex(ValueError, 'unexpected builder calls'):
            order.loads(*fixture(75))
