from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_saved_format import verify_case, record_location


class NikonSavedFormatTest(unittest.TestCase):
    def test_journal_requires_the_entire_cell_inside_one_record(self):
        records = [(0x1000, 0x20, 0), (0x1020, 0x10, 0)]
        self.assertEqual(record_location(0x101c, 4, records), (0, 0x1c))
        self.assertEqual(record_location(0x1020, 4, records), (1, 0))
        self.assertIsNone(record_location(0x101f, 4, records))
        self.assertIsNone(record_location(0x1030, 4, records))

    def test_provenance_rejects_stale_uhd_format_or_direct_runtime_substitution(self):
        observed = [(0x161e, 2, 0x1032c43c), (0x1624, 0, 0x1032cf88), (0x1620, 4, 0x1032c5de)]
        verify_case('C1.70', 'uhd30', (2, 4, 0), (0, 2, 4), observed)
        with self.assertRaises(AssertionError):
            verify_case('C1.70', 'uhd30', (2, 4, 2), (2, 2, 4), observed)
        with self.assertRaises(AssertionError):
            verify_case('C1.70', 'uhd30', (2, 4, 0), (0, 2, 4), [])


if __name__ == '__main__':
    unittest.main()
