"""Separate normal writer release from a closure-only pop."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from check_nikon_writer_closure import observed_rows, queue_identity, disposition, timing_inputs
from run_nikon_writer_closure import LAYOUT


def sample():
    items = {seq: [seq, [0, 0, 937], [[0xF0000000+100*seq+i, 16, 0, 0] for i in range(count)]]
             for seq, count in zip(range(1, 10, 2), [15]*4+[3])}
    callers = dict(submitted=0x123, close_flush=0x125)
    rows, requests, native = [], [], []
    for i, (seq, (number, header, spans)) in enumerate(items.items()):
        time = 10*i
        item = [number, header, spans]
        native.append([header[1:], spans])
        rows.extend([('offer', time, [seq, [header, spans]]), ('queued', time+1, [[i, item]])])
        if i < 4:
            rows.extend([('peek0A', time+2, [1, item]), ('type', time+3, item), ('video', time+4, item)])
            requests.append(time+5)
        caller = callers['submitted'] if i < 4 else callers['close_flush']
        rows.append(('pop', time+6, [1, caller, item, []]))
    rows.append(('fs_close', 100, []))
    return rows, requests, native, callers


class WriterClosureTests(unittest.TestCase):
    def measure(self, rows, requests, native, callers):
        return disposition(rows, *queue_identity(rows, native), requests, callers)

    def test_tail_pop_is_not_file_delivery(self):
        outcome = self.measure(*sample())
        self.assertEqual(outcome['unsubmitted'], 9)
        self.assertEqual([x['fs_request_ns'] for x in outcome['groups'][:4]], [5, 15, 25, 35])
        self.assertNotIn('peek_ns', outcome['groups'][-1])
        self.assertEqual(outcome['groups'][-1]['return_pc'], 0x125)

    def test_rejects_mismatched_caller_routing_or_residency(self):
        for changed in ('wrong-caller', 'wrong-payload', 'still-resident', 'extra-submission', 'gone-before-pop', 'unexpected-route'):
            rows, requests, native, callers = sample()
            index = next(i for i, r in enumerate(rows) if r[0] == 'pop' and r[2][2][0] == 9)
            tag, ns, (code, caller, item, slots) = rows[index]
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                if changed == 'wrong-caller':
                    rows[index] = (tag, ns, [code, callers['submitted'], item, slots])
                elif changed == 'wrong-payload':
                    swapped = copy.deepcopy(item)
                    swapped[2][0][0] += 1
                    rows[index] = (tag, ns, [code, caller, swapped, slots])
                elif changed == 'still-resident':
                    rows[index] = (tag, ns, [code, caller, item, [[4, item]]])
                elif changed == 'extra-submission':
                    requests.append(ns-1)
                elif changed == 'gone-before-pop':
                    rows.pop(index)
                else:
                    rows.insert(index, ('route0', ns-1, [9, 9]))
                self.measure(rows, requests, native, callers)

    def test_tail_cannot_disappear_in_a_previous_pop_snapshot(self):
        rows, requests, native, callers = sample()
        pos = next(i for i, r in enumerate(rows) if r[0] == 'pop' and r[2][2][0] == 7)
        _, _, (ok, caller, seven, _) = rows[pos]
        tail = rows[pos+2][2]
        rows[pos:pos+3] = [rows[pos+1], ('queued', 41, [[3, seven], *tail]),
                           ('pop', 42, [ok, caller, seven, tail])]
        self.measure(rows, requests, native, callers)
        rows[pos+2][2][-1] = []
        with self.assertRaisesRegex(ValueError, 'ring snapshot'):
            self.measure(rows, requests, native, callers)

    def test_live_summary_must_match_each_timing_source(self):
        lines = ['TP 10 stop 1 11 0', 'TP 12 raw 1', 'TP 18 sync 0 0 0 0',
                 'LV take 18 0 1 6 hash', 'TP 30 stop 1 22 0']
        cfg = dict(build='C1.70', quit_resets=[], sites=dict(accepted=11, finished=22))
        r = dict(build='C1.70', host='BLOCKED', times=dict(accepted=10, finished=30),
                 frames=[dict(sync_ns=18, raw_ns=12, source_fe=1)],
                 coverage=dict(active=1, active_not_selected=[], drain=[], first_sync_delay_ns=8))
        timing_inputs(lines, cfg, r)
        for key, wrong in [('host', 'PASS'), ('build', 'C1.62'), ('times', dict(accepted=9, finished=30)),
                           ('coverage', {}), ('frames', [dict(raw_ns=13, sync_ns=18, source_fe=1)])]:
            with self.assertRaises(ValueError):
                timing_inputs(lines, cfg, dict(r, **{key: wrong}))

    def test_probe_events_require_original_stop_order(self):
        offer = LAYOUT['C1.70'][1]['offer']
        pop = LAYOUT['C1.70'][1]['pop']
        lines = [f'TP 10 stop 0 {offer} 0', f'TP 15 stop 0 {pop} 0']
        self.assertEqual(observed_rows(lines, [['offer', []], ['pop', []]], 'C1.70'),
                         [('offer', 10, []), ('pop', 15, [])])
        with self.assertRaises(ValueError):
            observed_rows(lines, [['pop', []], ['offer', []]], 'C1.70')
