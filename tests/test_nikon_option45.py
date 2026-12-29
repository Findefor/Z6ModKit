"""Synthetic controls for stock option event routing, without private firmware."""
from pathlib import Path
from struct import pack
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import nikon_option45 as option


def event_map(stock, callback, target, *, first=False):
    stay, back = stock.stay, stock.stay + 1
    cancel = stock.cancel | 1
    data = [
        (0x255, 0x11, 0, stay),
        (0x256, 0x13, 0, stay),
        (0x257, cancel, 0, back),
        (0x258, callback | 1, 0, target),
        (0x271, 0, 0x15, stay),
        (0x272, cancel, 0x17, 1 if first else back),
        (0x27e, callback | 1, 0, target),
        (0x2d0, 0, 0, back),
        (0x31b, 0, 0, stay),
    ]
    image = b''.join(pack('<4I', *entry) for entry in data)
    return option.events(image, option.BASE, len(data), stay)


class MovieOption(unittest.TestCase):
    def test_choice_cancel_and_focus(self):
        for build, stock in option.STOCK.items():
            with self.subTest(build=build):
                first = event_map(stock, stock.open_child, 0xfe, first=True)
                option.check_events(first, stock, stock.open_child, 0xfe, first=True)
                with self.assertRaisesRegex(ValueError, 'alternate left'):
                    option.check_events(first, stock, stock.open_child, 0xfe)
                back = stock.stay + 1
                for callback in (stock.on, stock.off):
                    mapping = event_map(stock, callback, back)
                    option.check_events(mapping, stock, callback, back)
                    with self.assertRaisesRegex(ValueError, 'left changes choice'):
                        option.check_events(mapping | {0x257: mapping[0x27e]},
                                            stock, callback, back)
                    with self.assertRaisesRegex(ValueError, 'open/confirm'):
                        option.check_events(mapping, stock, stock.on if callback == stock.off
                                            else stock.off, back)

    def test_wrong_build_return_and_missing_terminator(self):
        old, new = option.STOCK['C1.62'], option.STOCK['C1.70']
        mapping = event_map(old, old.on, old.stay + 1)
        with self.assertRaisesRegex(ValueError, 'open/confirm'):
            option.check_events(mapping, old._replace(stay=new.stay), old.on, new.stay + 1)
        with self.assertRaisesRegex(ValueError, 'event terminator'):
            option.events(pack('<4I', 0x27e, 0, 0, old.stay), option.BASE, 1, old.stay)

    def test_untrusted_or_truncated_image(self):
        with self.assertRaisesRegex(ValueError, 'unknown module'):
            option.verify(b'', 'C1.70')
        with self.assertRaisesRegex(ValueError, 'outside module'):
            option.words(b'1234', option.BASE-4)
        with self.assertRaisesRegex(ValueError, 'outside module'):
            option.words(b'1234', option.BASE, 2)


if __name__ == '__main__':
    unittest.main()
