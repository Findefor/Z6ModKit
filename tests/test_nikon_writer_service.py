"""Small public controls for the native writer gate ledger."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_writer_service as service


class Service(unittest.TestCase):
    def setUp(self):
        rows, groups = [], []
        for i in range(4):
            t = (i+1)*100
            groups.append(dict(enqueue_ns=t, peek_ns=t+10, fs_request_ns=t+20, pop_ns=t+50))
            rows.extend([('dispatch', t+1, [1, 200, 0x104A84C9]), ('mode', t+2, [0]),
                         ('counts', t+3, [1, 1, 0, 10, 1, 0, 0]), ('result', t+4, [1, 20, 1, 0, 0]),
                         ('select', t+5, []), ('audio', t+22, [1, 42, 17]),
                         ('submit', t+23, [1024, 4, 0, 24024]), ('returned', t+24, [0])])
        groups.append(dict(enqueue_ns=500, pop_ns=1110))
        for i in range(60):
            t = 500 + i*10
            rows.extend([('dispatch', t+1, [1, 200, 0x104A84C9]), ('mode', t+2, [0]),
                         ('counts', t+3, [1, 0, 0, 10, 1, 0, 0]),
                         ('wait', t+4, [0, 20, 257, i, 0])])
            if i == 59:
                rows.append(('signal', t+5, [0, 20, 257, 60, 1]))
            rows.extend([('result', t+6, [0, 20, 257, i+1, int(i == 59)]),
                         ('closing', t+7, [int(i == 59), 1, 0, 0, 0, 0, i+1])])
        rows.extend([('latch', 1098, [1, 1, 0, 0, 0, 0, 60]), ('release', 1099, []),
                     ('fs', 1120, [])])
        self.rows, self.groups = rows, groups

    def audit(self, rows):
        return service.readiness(rows, self.groups, 10, 20, 'C1.70', 1130)

    def test_gate_and_close_mutations(self):
        self.assertEqual(self.audit(self.rows)['counts'], {'1/1': 4, '1/0': 60})
        for name, pos in [('dispatch', 2), ('counts', 0), ('counts', 1), ('result', 0),
                          ('audio', 1), ('submit', 3), ('returned', 0), ('wait', 3),
                          ('signal', 4), ('closing', 0), ('latch', 3)]:
            rows = deepcopy(self.rows)
            next(v for tag, _, v in rows if tag == name)[pos] ^= 1
            with self.subTest(name=name, pos=pos), self.assertRaises(ValueError):
                self.audit(rows)
        for tag in ('wait', 'signal', 'select', 'latch', 'release', 'fs'):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                self.audit([row for row in self.rows if row[0] != tag])

    def test_timing(self):
        arm, done = 'XQD wait 41000000 2 8020', 'XQD done 41008020 2'
        self.assertEqual(service.xqd_timing([arm, done], 8), [(41000000000, 41008020000)])
        for rows in ([arm], [done, arm], [arm, arm, done], [arm, done[:-1]+'1']):
            with self.assertRaises(ValueError):
                service.xqd_timing(rows, 8)
        with self.assertRaises(ValueError):
            service.xqd_timing([arm, done], 0)

    def test_post_close_flush_requires_empty_lanes(self):
        checks = [('dispatch', 1201, [0, 0, 0x104A84FD]), ('flush', 1202, [])]
        rows = [('pop', 1210+i, [0, caller, None, []]) for i, caller in enumerate((90, 100, 110))]
        self.assertEqual(service.followup(checks.copy(), rows, 1200, 100, 'C1.70'), 1)
        for missing in (checks[1:], checks[:1], []):
            with self.assertRaises(ValueError):
                service.followup(missing, rows, 1200, 100, 'C1.70')
        for change in ([1, 100, None, []], [0, 90, None, []], [0, 100, None, [[4, 9]]]):
            altered = rows.copy()
            altered[1] = ('pop', 1211, change)
            with self.assertRaises(ValueError):
                service.followup(checks.copy(), altered, 1200, 100, 'C1.70')

    def test_pc_order(self):
        pcs = service.sites('C1.70')
        lines = [f'TP 10 stop 1 {pcs["dispatch"]} 0', f'TP 20 stop 1 {pcs["mode"]} 0']
        events = [('dispatch', [1, 200, 0x104A84C9]), ('mode', [0])]
        self.assertEqual(service.service_rows(lines, events, 'C1.70')[0][1], 10)
        for bad in (lines[1:], lines[::-1], [lines[0], lines[1].replace('TP 20', 'TP 10')]):
            with self.assertRaises(ValueError):
                service.service_rows(bad, events, 'C1.70')
