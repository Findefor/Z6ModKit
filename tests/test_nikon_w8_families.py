import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_nikon_avc_inputs import row_sources
from check_nikon_w8_families import JOB9, SITES, address_class, job9_word, publications


def witness(build, row, value):
    base = JOB9[build]
    offset = 0x2220 + 0x40 * row
    cpu = [8, row % 4, base, 0x20100000+offset, base+0x40*(row % 4), value, 9] + [0]*8
    return dict(row=row, offset=offset, pc=SITES[build][-1], value=value, cpu=cpu)


def row_write(build, ns, row, value, *, job=9):
    store = witness(build, row, value)
    offset, pc = store["offset"], store["pc"]
    store["cpu"][6] = job
    regs = " ".join(f"{r:08x}" for r in store["cpu"])
    return [f"RP {ns} {offset:x} {value:08x} {pc:x} {regs}", f"RS set {ns} {offset:x} 4 {value:x}"]


class W8FamiliesTests(unittest.TestCase):
    def test_zero_store_replaces_actual_row_not_peer_bank(self):
        for build in JOB9:
            with self.subTest(build=build):
                zero = row_write(build, 200, 4, 0)
                # Different earlier words in two banks sourcing the same shadow.
                # Earlier stores are a different job, not the late job-9 publications under test.
                prior = (row_write(build, 100, 4, 0xEF5A6A00, job=6)
                         + row_write(build, 150, 0, 0xED472C00, job=6))
                final = ["RS take 300 0 5 4 0 0 0 0 0"]
                lines = prior + zero + final
                store = row_sources(lines)[300]["W8"]
                report = publications(lines, build)
                self.assertEqual(store["ns"], 200)
                self.assertEqual(report[200]["previous_word"], "ef5a6a00")
                self.assertEqual(report[200]["mmio"], "20102320")
                self.assertEqual(report[200]["family"], "zero")
                with self.assertRaisesRegex(ValueError, "selected row differs"):
                    row_sources(prior + final)

    def test_requires_exact_native_load_operands(self):
        for build in JOB9:
            good = witness(build, 4, 0)
            self.assertEqual(job9_word(good, build), JOB9[build]+0x20)
            for i in range(7):
                with self.subTest(build=build, register=i):
                    forged = good["cpu"].copy()
                    forged[i] ^= 4
                    with self.assertRaisesRegex(ValueError, "publisher operands"):
                        job9_word(dict(good, cpu=forged), build)

    def test_aligning_a_low_word_does_not_make_it_dram(self):
        self.assertEqual(address_class(0), "zero")
        self.assertEqual(address_class(0x046A07DC), "below_dram")
        self.assertEqual(address_class(0x046A07DC & ~0x7F), "below_dram")
        self.assertEqual(address_class(0xC2D0D501), "unaligned_dram")
        self.assertEqual(address_class(0xC2D0D501 & ~0x7F), "eligible_dram")
        self.assertEqual(address_class(0x80000001), "stream")


if __name__ == "__main__":
    unittest.main()
