from copy import deepcopy
from pathlib import Path
from struct import pack_into, unpack_from
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_tone import REGISTER_BYTES, RGB, WINDOW_BYTES, compare_arms, install_tables


class Registers:
    def __init__(self):
        self.data = bytearray(b'\x11' * REGISTER_BYTES)

    def w8_read(self, offset):
        return unpack_from('<I', self.data, offset)[0]

    def w8_write(self, offset, value):
        pack_into('<I', self.data, offset, value)


class NikonToneTest(unittest.TestCase):
    def test_selects_six_windows_without_copying_other_job_fields(self):
        registers = Registers()
        original = registers.data[:]
        uploaded = bytearray(b'\x22' * REGISTER_BYTES)
        for index, offset in enumerate(RGB):
            uploaded[offset:offset + WINDOW_BYTES] = bytes([index]) * WINDOW_BYTES
            original[offset:offset + WINDOW_BYTES] = bytes([index]) * WINDOW_BYTES
        install_tables(registers, uploaded)
        self.assertEqual(registers.data, original)

    def test_stale_bank_readback_is_not_success(self):
        registers = Registers()
        write = registers.w8_write

        def ignore_second_bank(offset, value):
            if not RGB[1] <= offset < RGB[1] + WINDOW_BYTES:
                write(offset, value)

        registers.w8_write = ignore_second_bank
        with self.assertRaisesRegex(ValueError, 'MIPU table readback'):
            install_tables(registers, bytes(REGISTER_BYTES))

    def test_requires_developed_and_decoded_effect_with_both_controls(self):
        ordinary = dict(raw_sha256='same', mipu_start=0, initial_registers='same', w8_pairs=[],
                        picture=dict(preset_name='STANDARD', converted=[140, 136, 132]),
                        rgb_sha256=['ordinary'] * 6, mipu_y_sha256='base', w1_y_sha256='base',
                        idr_reads=[3], movie=dict(decoded_sha256='base'))
        reference = dict(ordinary, rgb_sha256=['reference'] * 6, mipu_y_sha256='change',
                         w1_y_sha256='change', idr_reads=[3], movie=dict(decoded_sha256='change'))
        second = dict(ordinary, rgb_sha256=['ordinary', 'reference'] * 3)
        neutral = dict(ordinary, picture=dict(preset_name='NEUTRAL', converted=[136, 132, 130]))
        first = dict(reference, rgb_sha256=['reference', 'ordinary'] * 3)
        arms = dict(ordinary=ordinary, reference=reference, bank1_only=second, neutral=neutral,
                    bank0_only=first, restore=deepcopy(ordinary))
        compare_arms(arms)
        for arm, actual in [('reference', 'base'), ('bank1_only', 'change'), ('neutral', 'change'),
                            ('restore', 'change'), ('bank0_only', 'base')]:
            with self.subTest(arm=arm), self.assertRaises(AssertionError):
                changed = deepcopy(arms)
                changed[arm]['movie'] = dict(decoded_sha256=actual)
                compare_arms(changed)


if __name__ == '__main__':
    unittest.main()
