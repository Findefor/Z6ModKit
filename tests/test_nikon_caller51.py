from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_caller51 as caller


class CallerTest(unittest.TestCase):
    def setUp(self):
        self.bases = (0xedb82c00, 0xef5a6a00)
        self.pairs = [(y, y+caller.GAP) for y in self.bases] * 2
        self.record = dict(bank=0, row=3, seq=76, w8=hex(self.bases[1]),
                           c=hex(self.pairs[1][1]))

    def verify(self, **changes):
        args = dict(words=caller.WINDOW, row=0x22c0, take=self.bases[1],
                    pairs=self.pairs, selected=self.record)
        caller.verify_window(**{**args, **changes})

    def test_row_start_and_window_argument_are_distinct(self):
        for build, index, record, desc in [
                ('C1.70', 2, '0xc235f41c', '0xc235f434'),
                ('C1.70', 3, '0xc235f484', '0xc235f49c'),
                ('C1.62', 1, '0xc235c774', '0xc235c78c'),
                ('C1.62', 3, '0xc235c844', '0xc235c85c')]:
            self.assertEqual(caller.row_addresses(build, index), dict(record=record, descriptor=desc))
        with self.assertRaises(ValueError):
            caller.row_addresses('C1.70', 4)

    def test_selected_not_first(self):
        self.verify()
        for change in (dict(take=self.bases[0]), dict(row=0x23c0),
                       dict(selected={**self.record, 'seq': 75}),
                       dict(selected={**self.record, 'c': hex(self.pairs[0][1])})):
            with self.assertRaises(ValueError):
                self.verify(**change)

    def test_window_does_not_take_absolute_addresses(self):
        for index, value in ((0, 0x09000201), (1, 0), (9, self.bases[1]),
                             (10, self.pairs[1][1]), (10, caller.GAP-1)):
            words = list(caller.WINDOW)
            words[index] = value
            with self.assertRaisesRegex(ValueError, 'channel 8 words'):
                self.verify(words=words)

    def test_wrong_master(self):
        with self.assertRaisesRegex(ValueError, 'EG master'):
            caller.static('C1.70', bytes(0x1000))

    def test_setup_preserves_crop_before_mipu_clear(self):
        desc, window = 0xc235f364, 0xc2bbc558
        rom = dict(descriptor=hex(desc), window=hex(window))
        y, c = self.pairs[0]
        words = [0xbd00201, 0x7de0bd0, 0x7de046a, 0x4046a, 4, y, c]
        sample = [10, 0, desc, window, *words]
        event = (10, 0, (desc, window))
        delta = (11, 0, (0, caller.GAP, y, 3024, window, desc))
        caller.check_call(rom, list(map(hex, words)), sample, event, delta)
        for index, value in ((1, 1), (2, desc+104), (3, window+64), (7, 0x46a), (8, 0)):
            changed = sample.copy()
            changed[index] = value
            with self.assertRaises(ValueError):
                caller.check_call(rom, list(map(hex, words)), changed, event, delta)
