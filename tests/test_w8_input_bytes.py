"""Public mutation tests for the C1.70 bus observer."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_w8_input_bytes as inputs


class InputBytes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = json.loads(inputs.TRACE.read_text())

    def test_reference(self):
        inputs.validate(self.evidence)

    def test_bad_frontend_or_movie_identity(self):
        for key, value in [('movie', '0'*64), ('access', [15, 8, 3435200, 1]),
                           ('access', [15, 2, 3435200, 0]), ('access', [15, 8, 0, 0]),
                           ('source', '8448dc00'), ('renders', 0), ('w1', 0)]:
            v = deepcopy(self.evidence)
            v['good'][key] = value
            with self.subTest(field=key), self.assertRaises(AssertionError):
                inputs.validate(v)

    def test_equal_totals_do_not_identify_the_writer(self):
        for suite, src, dst in [('good', 0, 1), ('mixed', 2, 0), ('mixed', 3, 5)]:
            v = deepcopy(self.evidence)
            counts = v[suite]['linked'][0]['bytes']
            counts[src] -= 1
            counts[dst] += 1
            with self.subTest(suite=suite, src=src), self.assertRaises(AssertionError):
                inputs.validate(v)

    def test_do_not_collapse_turns_or_treat_a_cache_hit_as_direct(self):
        for key, value in [('turn', 11), ('develop', 23), ('cached', False),
                           ('base', 'ed2aec00'), ('consumers', [0, 5343538, 0, 0, 0])]:
            v = deepcopy(self.evidence)
            v['requested']['linked'][1][key] = value
            with self.subTest(field=key), self.assertRaises(AssertionError):
                inputs.validate(v)

    def test_cannot_relabel_direct_turn_as_another_cache_hit(self):
        v = deepcopy(self.evidence)
        e = v['mixed']['linked'][3]
        e['cached'] = True
        e['consumers'] = [0, 64, 0, 5343474, 0]
        e['bytes'][7] = 432
        with self.assertRaises(AssertionError):
            inputs.validate(v)

    def test_reject_incomplete_or_failed_transactions(self):
        row = ['BY', 'mem', '11', '13', 'edb82c00', '5343106', *(['0']*6), '432', '0',
               '0', '64', '0', '5343474', '0', inputs.DRY, inputs.CACHED]
        self.assertTrue(inputs.memory(row)['cached'])
        for index in (5, 13, 17):
            bad = row.copy()
            bad[index] = '1'
            with self.assertRaises(AssertionError):
                inputs.memory(bad)
