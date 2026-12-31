import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import check_nikon_w849 as w


class TestW8(unittest.TestCase):
    def setUp(self):
        self.build = "C1.70"
        self.job = w.SERIES[self.build][4]
        self.array = self.job+0x18
        self.shadow = w.SHADOW[self.build]
        self.word = 0xc2d37869
        self.obj = 0xc2d37858
        self.callback = self.point(1, (self.obj, self.array, w.SITES[self.build][3], 0,
                                      w.POOL[self.build], self.array, 0, 0, self.job, 9,
                                      0, 0, 0, 0, w.SITES[self.build][2]+3))
        self.load = self.point(10, (8, self.array, 4, self.shadow, 1, self.shadow, self.word))
        self.item = self.point(12, (8, 0, self.shadow, 0x20102220, self.shadow, self.word,
                                    9, self.job, 0, 0))

    def point(self, line, regs):
        return w.Point(line, line, 1, "fc", regs+(0,)*(15-len(regs)))

    def path(self, load, fe=41):
        w.check_path(self.build, fe, self.callback, load, self.item, (1, 0x20102220, self.word))

    def test_record_clock_without_renumbering_lines(self):
        lines = [
            "Case: C1.70 defaults", "TP 5 iip 0 0", "Case: C1.70 record",
            "BY fe 11 13 15 1 3435200 0",
            "R47 set 34000000000 22a0 4 edb82c00",
            "R47 cpu 1 103bf8d4 201022a0 4",
            "TP 34000000001 iip 0 0",
            "R47 take 34000000001 0 11 0 2280 2001c7e0 84000 13 0 0 0 0 0 0 0 0 edb82c00",
        ]
        trace = w.Trace(self.build, lines)
        row = trace.rows[11]
        self.assertEqual((row["tick"], row["take"], row["epoch"]["line"]), (1, 8, 5))
        self.assertEqual(trace.ticks, [7])

    def test_shift_and_bank(self):
        self.path(self.load)
        shifted = self.load._replace(r=(8, self.array+4)+self.load.r[2:])
        with self.assertRaisesRegex(ValueError, "array"):
            self.path(shifted)
        with self.assertRaisesRegex(ValueError, "bank"):
            self.path(self.load, 45)

    def test_foreign_allocation(self):
        trace = w.Trace.__new__(w.Trace)
        trace.build = self.build
        writer = w.Access(3, 3, 0, w.ALLOCATOR_STORE[self.build], self.obj+0x2c, 4, self.word)
        regs = (self.word, 0, 0, 0, self.obj+0x28)
        start = self.point(2, regs)._replace(cpu=0)
        finish = self.point(4, (self.obj+0x30,)+regs[1:])._replace(cpu=0)
        trace.points = {"sheap49": [start], "wallocret49": [finish]}
        trace.allocator(writer, writer.addr, self.word)
        trace.points["wallocret49"] = [finish._replace(r=finish.r[:13]+(4, 0))]
        with self.assertRaisesRegex(ValueError, "allocator return"):
            trace.allocator(writer, writer.addr, self.word)

    def test_late_byte(self):
        trace = w.Trace.__new__(w.Trace)
        trace.build = self.build
        source, dst, shadow = self.obj+0x2c, self.array+0x2c, self.shadow+0x20
        trace.reads = {source: [w.Access(5, 5, 1, 1, source, 4, self.word)]}
        trace.writes = {source: [w.Access(2, 2, 1, 2, source, 4, self.word)],
                        dst: [w.Access(6, 6, 1, 3, dst, 4, self.word)],
                        shadow: [w.Access(11, 11, 1, w.SITES[self.build][1], shadow, 4, self.word)]}
        move = self.point(4, ())
        ret = self.point(7, ())
        trace.memory(self.callback, move, ret, self.load, self.item, self.word)
        trace.writes[dst].append(w.Access(8, 8, 0, 1, dst+3, 1, self.word >> 24))
        with self.assertRaisesRegex(ValueError, "record overlap"):
            trace.memory(self.callback, move, ret, self.load, self.item, self.word)


if __name__ == "__main__":
    unittest.main()
