from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_bank_index import ORDINARY, check_controls, expected_bank1_index


class NikonBankIndexTest(unittest.TestCase):
    def test_uint8_increment_precedes_saturation(self):
        self.assertEqual([expected_bank1_index(value) for value in (0, 1, 5, 6, 254, 255)],
                         [1, 2, 6, 6, 6, 0])

    def test_equal_payload_does_not_replace_address_controls(self):
        baseline = dict(bank0_sha256=ORDINARY, bank1_sha256=ORDINARY, source_addresses=['a', 'b'])
        positive = dict(baseline, bank1_sha256='changed', source_addresses=['a', 'c'])
        saturated = dict(baseline, source_addresses=['a', 'd'])
        wrapped = dict(baseline, source_addresses=['a', 'a'])
        rows = {'0': baseline, '1': positive, '5': saturated, '6': saturated,
                'ff': wrapped, 'adjacent': baseline}
        check_controls(rows)
        for name, key, value in (('1', 'bank1_sha256', ORDINARY), ('6', 'source_addresses', ['a', 'b']),
                                 ('ff', 'source_addresses', ['a', 'b']),
                                 ('adjacent', 'source_addresses', ['a', 'd'])):
            with self.subTest(case=name), self.assertRaises(AssertionError):
                changed = deepcopy(rows)
                changed[name] = dict(changed[name], **{key: value})
                check_controls(changed)


if __name__ == '__main__':
    unittest.main()
