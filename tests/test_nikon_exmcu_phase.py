"""Small public controls for the post-receipt causal discriminator."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_exmcu_phase import (Probe, SITES, Trace, delivery42, equivalent, sixth_call, sixth_decision,
                                     state_order, stock_transitions)
from nikon_exmcu_fifo import ledger


def transitions(items):
    return [Probe(i, SITES['table'][0], 0, new, event, 0, 0, 99, 0, 0, old, 0, 0, event, 0)
            for i, event, old, new in items]


class PhaseTest(unittest.TestCase):
    def test_event_and_rom_lookup_are_distinct_checks(self):
        for b, build in enumerate(('C1.70', 'C1.62')):
            trace = Trace(build, [])
            pc = trace.pc['table']
            base = (0x1190A57C, 0x118F1CC4)[b]
            obj = (0xC1868A70, 0xC18685F0)[b]
            row = Probe(0, pc, 0, 14, 8, base, 0, obj, 0, 0, 9, 0, 0, 8, obj+128)
            # Sparse byte source: 20 * state + event, not event * 20 + state.
            offset = base-0x10020000+188
            image = bytearray(offset+1)
            image[offset] = 14
            trace.rows[pc] = [row]
            self.assertEqual(stock_transitions(trace, image), 1)
            for bad in (row._replace(r2=0), row._replace(r0=6), row._replace(r7=6),
                        row._replace(cb=16), row._replace(arg=0)):
                trace.rows[pc] = [row, bad]
                with self.assertRaises(ValueError):
                    stock_transitions(trace, image)
            trace.rows[pc] = [row]
            image[offset] = 6
            with self.assertRaises(ValueError):
                stock_transitions(trace, image)

    def counted(self, b, frames):
        # Renumber after insertion: only the native binding may reject.
        lines = ['XQ total 0 0', 'z6ii: EMU_PAUSE_AT: pausing at virtual 10000 ms']
        for i, (name, args) in enumerate(frames):
            values = dict.fromkeys(Probe._fields[2:], 0)
            values.update(args)
            lines.append(f'XP {i} {SITES[name][b]:x} '+' '.join(f'{v:x}' for v in values.values()))
        lines += [f'XQ total 0 {len(frames)}', 'z6ii: EMU_PAUSE_AT: pausing at virtual 48000 ms']
        ledger(lines, [])
        return Trace(('C1.70', 'C1.62')[b], lines)

    def test_second_post_after_six_is_not_a_unique_delivery(self):
        for b in (0, 1):
            cb, code = SITES['receive'][b]+1, 0x04190042
            post = ('queue42', dict(r0=(0xC21DE2C0, 0xC21DB680)[b], r1=88, r4=88, r5=code, r6=cb))
            rows = [post, ('number', dict(r0=6)), ('table', dict(r7=6, r0=6, r1=8)),
                    ('deliver', dict(r0=code, r5=cb, sp=100)),
                    ('receive', dict(r0=code, lr=SITES['deliver'][b]+3, sp=100))]
            def check(data):
                tr = self.counted(b, data)
                return delivery42(tr, 0, 1, 3, tr.one('receive', 0, 10))
            self.assertEqual([r.line for r in check(rows)], [2, 5])
            tr = self.counted(b, [post]+rows)
            with self.assertRaisesRegex(ValueError, 'AMBIGUOUS'):
                delivery42(tr, 2, 2, 4, tr.one('receive', 0, 12))
            for index in (3, 4):
                with self.assertRaisesRegex(ValueError, 'AMBIGUOUS'):
                    check(rows[:index]+[post]+rows[index:])
            with self.assertRaises(ValueError):
                check(rows[:-1]+[('receive', dict(rows[-1][1], sp=101))])

    def test_stage6_invocation_survives_preemption_not_another_dispatch(self):
        for b in (0, 1):
            lr, obj = SITES['get'][b]+3, (0xC1868A70, 0xC18685F0)[b]
            def step(name, value, delta):
                return name, dict(r0=value, r1=obj, sp=1024-delta, lr=lr)
            rows = [step('number', 6, 24), step('six', 6, 0), step('six_mode', 0, 8),
                    step('event8', 8, 0), step('transition', 8, 0)]
            other = [('get', dict(sp=2048, r0=111, cb=91, arg=0x700)),
                     ('stage', dict(sp=2048, r0=111, r1=91, lr=lr)),
                     ('number', dict(sp=2024, r0=7, lr=lr))]
            def check(data):
                return sixth_call(self.counted(b, data), 2, 16)
            check(rows)
            check(rows[:2]+[('set', dict(sp=2048)), ('upper', dict(cpu=1, sp=4096))]+rows[2:])
            decision = ('table', dict(sp=976, r4=obj, r1=8))
            for inserted in ([], other):
                tr = self.counted(b, rows+inserted+[decision])
                entry = sixth_call(tr, 2, 16)[1]
                if inserted:
                    with self.assertRaises(ValueError):
                        sixth_decision(tr, entry, 16)
                else:
                    sixth_decision(tr, entry, 16)
            for index in range(1, 5):
                with self.assertRaises(ValueError):
                    check(rows[:index]+other+rows[index:])
                with self.assertRaises(ValueError):
                    check(rows[:index]+[(rows[index][0], dict(rows[index][1], sp=2048))]+rows[index+1:])

    def test_delivery_not_presence(self):
        positive = transitions([(1, 17, 9, 6), (4, 12, 6, 8), (5, 16, 8, 9), (8, 8, 9, 14)])
        late = transitions([(1, 17, 9, 6), (8, 8, 6, 6), (10, 12, 6, 8)])
        self.assertEqual(state_order(positive, 7, 3, True)[-1], (8, 9, 14))
        self.assertEqual(state_order(late, 7, 9, False)[1], (8, 6, 6))
        for rows, delivery, closed in [(positive, 8, True), (late, 3, False), (late, 9, True),
                                       (late[::2], 9, False), (positive[1:], 3, True),
                                       (positive[:2]+positive[3:], 3, True)]:
            with self.assertRaises(ValueError):
                state_order(rows, 7, delivery, closed)
        for altered in (dict(cpu=1), dict(r4=123), dict(r7=6), dict(cb=10)):
            with self.assertRaises(ValueError):
                state_order(positive[:-1]+[positive[-1]._replace(**altered)], 7, 3, True)

    def test_queue_requires_ack_stack_payload_and_actual_dispatch(self):
        for b, build in enumerate(('C1.70', 'C1.62')):
            queue = (0xC23D9F14, 0xC23D7274)[b]
            cb = SITES['stage'][b]+1
            def row(name, **args):
                values = dict.fromkeys(Probe._fields[2:], 0)
                values.update(args)
                return 'XP 0 %x ' % SITES[name][b] + ' '.join('%x' % n for n in values.values())
            rows = [row('post', r0=cb, r1=444, r2=2, lr=33),
                    row('put', r0=queue, r1=7, sp=7, r2=92, r4=cb, r5=2, r6=444, cb=cb, arg=1024),
                    row('ack', r0=1, sp=7, r4=cb, r5=2),
                    row('set', r0=queue-44, r1=1, sp=7, r4=cb, r5=2),
                    row('get', cb=cb, r1=cb, arg=1024)]
            def replay(data):
                return Trace(build, data).job(-1, len(data), 0, cb, 1024, 2, 33)
            self.assertEqual([r.line for r in replay(rows)], [1, 4])
            for i in range(len(rows)):
                with self.assertRaises(ValueError):
                    replay(rows[:i]+rows[i+1:])
            for index, field, value in [(1, 'r6', 445), (1, 'r0', 0), (1, 'arg', 0x500),
                                        (2, 'sp', 8), (2, 'r0', 0), (3, 'r1', 2),
                                        (4, 'cpu', 1), (4, 'r1', cb+2), (4, 'arg', 0)]:
                data = rows.copy()
                fields = data[index].split()
                fields[Probe._fields.index(field)+1] = '%x' % value
                data[index] = ' '.join(fields)
                with self.assertRaises(ValueError):
                    replay(data)
            for data in [rows+[rows[-1]], rows[:2]+rows[3:]+rows[2:3]]:
                with self.assertRaises(ValueError):
                    replay(data)

    def test_control_projection_preserves_original_mov_stop_and_sync(self):
        def sample(binary, trace, mov=123):
            return dict(log=binary, inputs=dict(binary=binary),
                        hpd_phase=dict(avc={}, close=mov)), trace, dict(events=456)
        baseline = sample('old', ['TP stop', 'TP sync'])
        observed = sample('new', ['XP 0', 'TP stop', 'HC sync 0', 'TP sync'])
        equivalent(baseline, observed)
        for wrong in [baseline, sample('new', ['TP stop']), sample('new', baseline[1], 0),
                      sample('new', ['TP sync', 'TP stop']), (*observed[:2], dict(events=999))]:
            with self.assertRaises(ValueError):
                equivalent(baseline, wrong)


if __name__ == '__main__':
    unittest.main()
