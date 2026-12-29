from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_menu_ownership as audit
from check_nikon_input_gap import packet


class Scope(unittest.TestCase):
    def setUp(self):
        self.raw = ['Case: C1.70 record', 'TP 1 sync 0', 'LE 1', 'FC 2', 'TP 2 raw 1',
                    'LS 3', 'RU 4', 'TP 3 sync 0', '  VTIME-END']
        self.section = ['TP 2 raw 1', 'TP 3 sync 0', '  VTIME-END']
        self.history = self.raw[:1]+self.section
        self.measure = audit.Observer('C1.70', self.raw, None)

    def test_exact_section_and_history(self):
        audit.bind_section(self.measure, self.section, self.history)
        for altered in (self.section[:-1]+['wrong'], self.section+['extra']):
            with self.assertRaises(ValueError):
                audit.bind_section(self.measure, altered, self.raw[:1]+altered)
        with self.assertRaises(ValueError):
            audit.bind_section(self.measure, self.section, ['wrong']+self.section)

    def test_interrupted_or_partial_ledger(self):
        with patch.object(audit.quartet.supply, 'verify_master'):
            for raw in (self.raw[:-1], [s for s in self.raw if not s.startswith('RU ')]):
                with self.assertRaises(ValueError):
                    audit.observe(raw, 'C1.70', b'')
            plain = [s for s in self.raw if not s.startswith(audit.PASSIVE)]
            self.assertIsNone(audit.observe(plain, 'C1.70', b'').evidence)

    def test_missing_and_displaced_copy(self):
        self.assertEqual(audit.assessment([])['ownership'], 'BLOCKED')
        unknown = audit.verdict(None)
        self.assertEqual(audit.assessment([unknown])['ownership'], 'BLOCKED')
        owner = dict(ack=20, next_rotation=21, w8=None)
        self.assertEqual(audit.verdict(owner)['copy'], 'BLOCKED')
        owner['w8'] = dict(disposition='intact', same_word=True, same_store=True, selected=True)
        self.assertEqual(audit.assessment([audit.verdict(owner)])['ownership'], 'PASS')
        for field in ('same_word', 'same_store', 'selected'):
            broken = dict(owner, w8=dict(owner['w8'], **{field: False}))
            result = audit.assessment([audit.verdict(broken), unknown])
            self.assertEqual(result, dict(status='BLOCKED', ownership='FAIL'))
        owner['next_rotation'] = None
        self.assertEqual(audit.verdict(owner)['w1_rotation'], 'BLOCKED')
        owner['next_rotation'] = 20
        self.assertEqual(audit.verdict(owner)['w1_rotation'], 'FAIL')


class Fifo(unittest.TestCase):
    def setUp(self):
        self.entries, self.hits = {}, []
        ring = [0]*150
        groups = [[3]+[1]*9+[0], [3]+[2]*9+[0]]
        for k in range(1, 4):
            pair = [0x80000000+k*0x400000, 0x801ffe00+k*0x400000]
            entry = dict(q=k, ordinal=k, pair=pair, ring=ring+[k-1, 0], groups=groups)
            self.entries[2*k-1] = entry
            ring[5*k:5*k+5] = packet(entry)
            regs = [0]*15
            regs[2], regs[3], regs[14] = 0xc1d41ca8, k, 0x104a43e7
            self.hits.append(dict(tag='offer', pos=2*k, cpu=1, regs=regs))
        for k in range(3):
            regs = [0]*15
            regs[4], regs[7], regs[13], regs[14] = 1, k, 100, 0x103deb65
            self.hits.append(dict(tag='pop', pos=7+k, cpu=1, regs=regs, ptr=148,
                                  data=packet(self.entries[2*k+1])))
        data = [v for k in (5, 1, 3) for v in [3110400, *self.entries[k]['pair']]]
        regs = [3110400, 1920, 3, 104]+[0]*9+[100, 0]
        self.hits.append(dict(tag='encode', pos=10, cpu=1, regs=regs, data=data, ptr=104))

    def verify(self):
        with patch.object(audit, 'witnesses', return_value=self.hits), patch.object(
                audit, 'controller', return_value=[0, 0, 0]):
            return audit.bind_builders([], self.entries, 0)

    def test_old_banks_do_not_supply_the_builder(self):
        batches, races, initial = self.verify()
        self.assertEqual([e['q'] for e in batches[0][2]], [3, 1, 2])
        self.assertEqual(races, [])
        self.assertEqual(initial, self.entries[1]['groups'])
        self.hits[-1]['data'][2] += 1
        with self.assertRaisesRegex(ValueError, 'builder pair'):
            self.verify()

    def test_truncated_pop_and_partial_pair(self):
        self.hits[-2]['data'][3] ^= 1
        with self.assertRaisesRegex(ValueError, 'out-of-order'):
            self.verify()
        self.hits.pop(-2)
        with self.assertRaises(ValueError):
            self.verify()

    def test_partial_pop_requires_matching_following_witness(self):
        # Move the first pop between the second offer and the third offer.
        self.hits[3]['pos'] = 6
        self.hits[2]['pos'] = 7
        self.hits[2]['regs'][1] = 1
        self.entries[5]['ring'][5:9] = [0]*4
        self.entries[5]['ring'][-1] = 1
        self.assertEqual(self.verify()[1], [dict(q=3, pop=1, cleared=4)])
        self.entries[5]['ring'][9] = 123
        with self.assertRaisesRegex(ValueError, 'popped words'):
            self.verify()


if __name__ == '__main__':
    unittest.main()
