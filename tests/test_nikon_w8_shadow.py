import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_nikon_w8_families import JOB9, SITES
from check_nikon_w8_shadow import COPY_STORE, shadow_source, verify_copy, watched_writes


def registers(pc, values):
    return f"RU {pc:08x} " + " ".join(f"{v:08x}" for v in values + [0]*(15-len(values)))


class W8ShadowTests(unittest.TestCase):
    def setUp(self):
        self.build = "C1.70"
        self.base = JOB9[self.build]
        self.original, self.staging = 0xC2D0D4F0, 0xC235F378
        self.value = 0xC2D0D501
        _, self.pack, self.copy, self.callback, _, publisher = SITES[self.build]
        self.copy_event = registers(self.copy, [self.original, self.staging-0x2C, self.callback])
        self.pack_event = registers(self.pack, [8, self.staging-0x2C, 4, self.base, 1, self.base, self.value])
        self.shadow_write = f"RW 1 {self.pack:08x} {self.base+0x20:08x} 4"
        self.staging_write = f"RW 1 {COPY_STORE[self.build]:08x} {self.staging:08x} 4"
        self.publisher = "RP 100 2220 "
        self.lines = [self.copy_event, self.staging_write, self.pack_event, self.shadow_write, self.publisher]
        self.take = dict(turn=177, W8=dict(ns=100, offset=0x2220, row=0, pc=publisher, value=self.value,
                                         cpu=[8, 0, self.base, 0x20102220, self.base, self.value, 9,
                                              self.staging-0x44] + [0]*7))

    def bind(self, lines):
        result, before = shadow_source(lines, watched_writes(lines), self.build, 101, self.take)
        verify_copy(lines, before, dict(staging_word=self.staging, descriptor=self.original), self.build)
        return result

    def test_binds_the_actual_copy_and_pack(self):
        self.assertEqual(self.bind(self.lines)["shadow"], "c237817c")

    def test_later_partial_shadow_write_rejects_equal_value(self):
        bad = self.lines[:4] + [f"RW 0 10118914 {self.base+0x21:08x} 1", self.publisher]
        with self.assertRaisesRegex(ValueError, "last shadow writer"):
            self.bind(bad)

    def test_repeated_full_store_cannot_reuse_copy_callback(self):
        for cpu in (0, 1):
            repeat = self.staging_write.replace("RW 1 ", f"RW {cpu} ")
            with self.subTest(cpu=cpu), self.assertRaises(ValueError):
                self.bind(self.lines[:2]+[repeat]+self.lines[2:])

    def test_staging_and_pack_require_observed_cpu(self):
        for i in (1, 3):
            mutated = self.lines.copy()
            mutated[i] = mutated[i].replace("RW 1 ", "RW 0 ")
            with self.subTest(i=i), self.assertRaises(ValueError):
                self.bind(mutated)
        with self.assertRaises(ValueError):
            self.bind(self.lines[1:]+self.lines[:1])

    def test_missing_pack_and_substituted_copy_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "missing pack store operands"):
            self.bind(self.lines[:2] + self.lines[3:])
        wrong = registers(self.copy, [self.original+0x100, self.staging-0x2C, self.callback])
        with self.assertRaisesRegex(ValueError, "last copy callback"):
            self.bind([wrong] + self.lines[1:])


if __name__ == "__main__":
    unittest.main()
