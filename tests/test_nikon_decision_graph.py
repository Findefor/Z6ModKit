"""Public counterexamples: no game of matching a mode, address, or timestamp alone."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_decision_graph as graph


def recorded(pc, clock, regs, reg, task=0, cmd=0, stack=None):
    row = dict(t=clock, cpu=0, regs=regs+[pc], phase=0)
    values = [pc, 0, *regs, 0, *(stack or [0]*24)]
    dc = 'DC36 '+' '.join(format(v, 'x') for v in values)
    dh = 'DH36 %x 15000000 0 0 c4440000 0 0 %x %x %x 0 5' % (pc, task, cmd, reg)
    return row, ['TP %d stop 0 %d 0' % (clock, pc), dc, dh]


class Graph(unittest.TestCase):
    def test_rate_is_a_byte_in_this_copy(self):
        state = dict(index=0, pc=0x10355808)
        line = 'SC36 10355808 c23b8e94 7800006 c3c5a114 7800006'
        def verify(text):
            return graph.sample_rate(['', '', text], state, 0xc23b8e94, 0xc3c5a114)
        self.assertEqual(verify(line), (6, 6))
        for token in ('10355808', 'c23b8e94', 'c3c5a114'):
            with self.assertRaises(ValueError):
                verify(line.replace(token, '0'))

    def test_wrong_mapper_index(self):
        def call(index, args, link=0):
            return dict(index=index, regs=args+[0]*11+[link], stack=[0, 0, 1, 2, 4])
        a = call(1, [1, 6, 0xc5100000])
        b = call(2, a['regs'][:3], 0x10632c43)
        c = call(3, [2, 6, 0xc5100000])
        d = call(4, c['regs'][:3])
        self.assertTrue(graph.converted(a, b, c, d, 0x10632c3e))
        for reg in range(3):
            d['regs'][reg] ^= 1
            self.assertFalse(graph.converted(a, b, c, d, 0x10632c3e))
            d['regs'][reg] ^= 1

    def test_equal_slot_after_new_init(self):
        init, a = recorded(0x102bd486, 7, [9, 0xc3001000]+[0]*13, 0)
        post, b = recorded(0x102bf070, 8, [9, 0, 0, 0xc3001000]+[0]*11, 1)
        _, refresh = recorded(0x1026a456, 9, [21]+[0]*14, 1)
        def count(lines):
            return graph.continuous(lines, [init, post], 'C1.70', dict(init=7, publish=8), len(lines))
        self.assertEqual(count(a+b+refresh), 2)
        _, duplicate = recorded(0x102bd486, 12, init['regs'][:15], 1)
        for extra in (duplicate, a, refresh[:-1], [*refresh[:-1], a[-1]], [*refresh[:-1], b[-1]]):
            with self.assertRaises((ValueError, IndexError)):
                count(a+b+extra+refresh)

    def test_same_task_bytes_not_target(self):
        regs = [0]*15
        regs[0], regs[13] = 0xc3200000, 0xc5001050
        last, lines = recorded(0x10315a2c, 7, regs, 1)
        stack = [0]*24
        stack[9:11] = [0x103d3045, regs[0]]
        stack[19] = 0x10321f1b
        stack[12] = stack[20] = 21
        release = dict(task=[4, 21, 2, 21], phase=0, cpu=0, registered=1)
        def inspect(before):
            data = list(lines)
            for k, tag in enumerate(('post34', 'take34', 'mode34', 'teardown34')):
                r = [0]*15
                r[13] = 0xc5001000
                if k == 0:
                    r[:2] = [0xc237a754, 0x8000]
                elif k == 1:
                    r[4] = 0x8000
                elif k == 2:
                    r[:2] = [21, 1]
                data.extend(recorded(graph.prod.TASK[tag][0], 10+k, r, 1,
                                     0x150400 if k else 0x150200, 0x1502, before)[1])
            return graph.command(data, 'C1.70', last, dict(release, index=len(data)), 21)
        self.assertEqual(inspect(stack)['target'], 21)
        for j in (9, 10, 12, 19, 20):
            changed = stack.copy()
            changed[j] ^= 4
            with self.assertRaises(ValueError):
                inspect(changed)

    def test_replay_needs_same_full_run(self):
        a = dict(binary=graph.prod.EXPECTED, final={'events': 'first'})
        b = dict(a, binary=graph.EXPECTED)
        control = (a, None, ['Case: record', 'TP 19', 'end'], [])
        def matched(cfg, stamp):
            return graph.same_boot_conditions(control, (cfg, None, ['Case: record', 'DC36 0', stamp, 'end'], []))
        self.assertEqual(matched(b, 'TP 19'), 3)
        with self.assertRaises(ValueError):
            matched(b, 'TP 20')
        with self.assertRaises(ValueError):
            matched(dict(b, final={'events': 'other'}), 'TP 19')

    def test_time_is_not_enough(self):
        row, lines = recorded(0x10315a2c, 7, [0xc3802000]+[0]*14, 1)
        self.assertEqual(graph.anchor(lines, row)['regs'][0], 0xc3802000)
        for changed in (lines[1].replace('c3802000', 'c3813000'), lines[1].replace('2c 0 ', '2c 1 ')):
            with self.assertRaises(ValueError):
                graph.anchor([lines[0], changed, lines[2]], row)
