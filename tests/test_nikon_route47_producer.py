from hashlib import sha256
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_route47_producer as check


class Producer(unittest.TestCase):
    def test_fifo_rejects_recycled_node(self):
        def event(pos, kind, count, node):
            regs = [count, count, 0, 0, node, 88, 88]
            if kind == 2:
                regs[4:6] = [88, node]
            return SimpleNamespace(pos=pos, kind=kind, r=regs)

        a, b = event(0, 0, 1, 21), event(1, 0, 2, 22)
        drop, pop = event(2, 2, 1, 21), event(3, 3, 0, 21)
        check.fifo([a, b, drop, pop], 88, {3: a})
        with self.assertRaisesRegex(ValueError, 'wrong removal episode'):
            check.fifo([a, b, drop, pop], 88, {3: b})
        with self.assertRaisesRegex(ValueError, 'wrong queue head'):
            check.fifo([a, b, event(2, 2, 1, 22), pop], 88, {3: b})

    def test_phase_not_constant_across_builds(self):
        for first in (6, 7, 8):
            packets = {q: dict(factory=q+8, slot=q+8-first) for q in range(1, 21)}
            check.slot_phase(packets, first)
            packets[18]['slot'] += 1
            with self.assertRaisesRegex(ValueError, 'slot phase'):
                check.slot_phase(packets, first)

    def test_writer_after_clear_not_after_copy(self):
        probe = 'FC 0 clear47 1000 0 0 0 0'+' 0'*10
        raw = ['LE 20', probe, 'LE 22', 'LE 30', probe]
        m = SimpleNamespace(clear=SimpleNamespace(pos=0), copy=SimpleNamespace(pos=3))
        stamp = dict(pc=0x10309136, address=0x1014, seq=21, cpu=0)
        self.assertEqual(check.source_operand(raw, m, stamp, 0, 'C1.70')['data'], 0)
        for key, wrong in [('pc', 0x103088fe), ('address', 0x1010), ('seq', 25), ('cpu', 1)]:
            with self.assertRaises(ValueError):
                check.source_operand(raw, m, dict(stamp, **{key: wrong}), 0, 'C1.70')
        with self.assertRaisesRegex(ValueError, 'missing or competing'):
            check.source_operand(['LE 20', 'LE 21', 'LE 22', 'LE 30', probe], m, stamp, 0, 'C1.70')

    def test_alternate_descriptor_is_not_the_original_generation(self):
        m = SimpleNamespace(clear=SimpleNamespace(pos=0), copy=SimpleNamespace(pos=3))
        stamp = dict(pc=0x10308ce4, address=0x102c, seq=22, cpu=0)
        row = 'LE 21 0 6 10308ce4 1000 eb097200'+' 0'*9
        raw = ['LE 20', row, 'LE 22', 'LE 30']
        self.assertEqual(check.source_operand(raw, m, stamp, 0xeb097200, 'C1.70')['data'], 0xeb097200)
        for replacement in (row.replace('1000', '2000'), row.replace('LE 21', 'LE 19'),
                            row.replace('eb097200', 'edb82c00')):
            with self.assertRaisesRegex(ValueError, 'wrong alternate'):
                check.source_operand(['LE 20', replacement, 'LE 22', 'LE 30'],
                                     m, stamp, 0xeb097200, 'C1.70')

    def test_descriptor_entry_requires_correct_build_and_destination(self):
        m = SimpleNamespace(clear=SimpleNamespace(pos=0), copy=SimpleNamespace(pos=3))
        stamp = dict(pc=0x103086ac, address=0x1014, seq=21, cpu=0)
        raw = ['LE 20', 'FC 0 desc47 1000'+' 0'*14, 'LE 22', 'LE 30']
        self.assertEqual(check.source_operand(raw, m, stamp, 0, 'C1.62')['witness'], 'desc47')
        for bad in (dict(stamp, address=0x102c), dict(stamp, pc=0x103088fe)):
            with self.assertRaisesRegex(ValueError, 'missing or competing'):
                check.source_operand(raw, m, bad, 0, 'C1.62')
        with self.assertRaisesRegex(ValueError, 'unknown source writer'):
            check.source_operand(raw, m, stamp, 0, 'C1.70')

    def test_strd_companion_word(self):
        m = SimpleNamespace(clear=SimpleNamespace(pos=0), copy=SimpleNamespace(pos=3))
        stamp = dict(pc=0x10308ac2, address=0x1014, seq=22, cpu=0)
        raw = ['LE 20', 'FC 0 initB47 16 22 0 0 0 0 1010'+' 0'*8, 'LE 22', 'LE 30']
        self.assertEqual(check.source_operand(raw, m, stamp, 0x22, 'C1.62')['data'], 0x22)
        with self.assertRaisesRegex(ValueError, 'different source operand'):
            check.source_operand(raw, m, stamp, 0x16, 'C1.62')

    def test_actual_mmio(self):
        raw = ['LE', 'R47 set 200 2320 4 0', 'R47 cpu 1 103bf8d4 20102320 4']
        event = SimpleNamespace(pos=0, cpu=1, pc=0x103bf8d4, r=[8, 0, 0, 0x20102320, 0, 0])
        self.assertEqual(check.cpu_store(raw, event), 200)
        for before, after in [('2320', '2304'), (' 4 0', ' 4 1'), ('bf8d4', 'bf8d6')]:
            with self.assertRaisesRegex(ValueError, 'different MMIO'):
                check.cpu_store([s.replace(before, after) for s in raw], event)

    def test_late_write_is_not_a_producer(self):
        pair = [0x9107e000, 0x9127de00]
        planes = [sha256(bytes(n)).hexdigest() for n in (check.INPUTS.SIZE, check.INPUTS.SIZE//2)]
        packet = {18: dict(bank_slot=32, pair=tuple(pair), enqueue=2, ack=9)}
        owners = [None]*15+[dict(q=18, actual=[16])]
        read = dict(slot=32, pair=[f'{p:x}' for p in pair], programmed=[[3, pair[0]], [4, pair[1]]],
                    time=8, writer=None, planes=planes)
        write = dict(time=10, pair=read['pair'], develop=30, bus=dict(turn=27), planes=planes)
        self.assertTrue(check.read_proof(packet, owners, [write], {15: read})['zero'])
        with self.assertRaisesRegex(ValueError, 'late W1'):
            check.read_proof(packet, owners, [write], {15: dict(read, writer=0)})
        self.assertFalse(check.read_proof(packet, owners, [dict(write, time=7)],
                                          {15: dict(read, writer=0)})['zero'])
        with self.assertRaisesRegex(ValueError, 'partial alias'):
            moved = dict(write, time=7, pair=[read['pair'][0], '9127de10'])
            check.read_proof(packet, owners, [moved], {15: dict(read, writer=0)})


if __name__ == '__main__':
    unittest.main()
