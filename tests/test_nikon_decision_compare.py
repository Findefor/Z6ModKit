"""Public trace binding controls. No guest, module bytes or firmware inputs."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import trace_nikon_decision as decision


def fixture(s):
    old, new = 0xc3000000, 0xc3003000
    d = bytearray(0x17c)
    d[0x88:0x8c] = old.to_bytes(4, 'little')
    block = bytes(decision.LENGTH).hex()
    result = []
    for pc in (s.partial, s.partial+4, s.compare, s.entry, s.compare+4, s.exits[1]):
        regs = [old, new, 0, 0, s.dispatcher+128, s.dispatcher, 0, new, 0, 0, 0, 0, 0,
                0xc0051000, s.compare+5] + [0]*25
        if pc in (s.compare+4, s.partial+4):
            regs[0] = 0
        result.append(f'DC36 {pc:x} 0 '+' '.join(f'{v:x}' for v in regs))
        if pc in s.snapshots:
            result.append(f'CF36 {pc:x} {old:x} {new:x} {d.hex()} {block} {block}')
    return result


class TestComparison(unittest.TestCase):
    def test_binding_and_pointer_reuse(self):
        for s in decision.SITES.values():
            lines = fixture(s)
            groups = list(decision.calls(lines+lines, s))
            self.assertEqual(len(groups), 2)
            for i, rows in enumerate(groups):
                samples, body = decision.bind(rows, s)
                self.assertEqual(samples[0].line, len(lines)*i+1)
                self.assertEqual(body[0].pc, s.entry)
                self.assertEqual(len(samples), 4)

    def test_skipped_or_mixed_call(self):
        for s in decision.SITES.values():
            lines = fixture(s)
            for i in range(len(lines)):
                with self.subTest(removed=i), self.assertRaises(ValueError):
                    for rows in decision.calls(lines[:i]+lines[i+1:], s):
                        decision.bind(rows, s)
            for index, old, new in ((1, 'c3003000', 'c3000000'),  # aliased
                                    (5, 'c3003000', 'c3006000'),  # unrelated CFG
                                    (5, '000000c3', '010000c3'),  # wrong H+8
                                    (6, f'{s.compare+5:x}', '0'),  # other caller
                                    (6, 'c0051000', 'c0052000'),  # wrong stack
                                    (7, 'c3003000', 'c3006000')):  # unrelated return
                bad = lines.copy()
                bad[index] = bad[index].replace(old, new)
                with self.subTest(row=index, field=old), self.assertRaises(ValueError):
                    for rows in decision.calls(bad, s):
                        decision.bind(rows, s)

    def test_other_call_site_is_not_a_pair(self):
        for s in decision.SITES.values():
            lines = fixture(s)
            alternate = lines[6].replace(f'{s.compare+5:x}', f'{s.partial-0x45:x}')
            self.assertEqual(list(decision.calls([alternate], s)), [])
            with self.assertRaises(ValueError):
                list(decision.calls([lines[6]], s))
            with self.assertRaises(ValueError):
                decision.bind(next(decision.calls(lines[:6]+[alternate]+lines[7:], s)), s)

    def test_split_guest(self):
        for s in decision.SITES.values():
            lines = fixture(s)
            with self.assertRaises(ValueError):
                list(decision.calls(lines[:4]+['Case: record']+lines[4:], s))

    def test_same_address_different_history(self):
        for s in decision.SITES.values():
            lines = fixture(s)
            first, second = decision.calls(lines+lines, s)
            decision.check_successor(first, second, s, True)
            last = first[-2]
            different = decision.replace_byte(last.snap.prior, 0xd4, 6)
            first[-2] = last._replace(snap=last.snap._replace(prior=different))
            with self.assertRaises(ValueError):
                decision.check_successor(first, second, s, True)

    def test_partial_transfer_boundaries(self):
        src = bytes([0xcd])*decision.LENGTH
        dst = bytes([0x12])*decision.LENGTH
        merged = decision.transferred(dst, src)
        for i in (0x40, 0xac, 0xaf, 0xb4, 0xd4, 0xf3, 0x105, 0x108, 0x123, 0x3fb, 0x467, 0x4e2):
            self.assertEqual(merged[i], src[i])
        for i in (0x41, 0xb0, 0xb3, 0x109, 0x124, 0x3fc, 0x468, 0x46c, 0x46e, 0x4e3, 0x2be8):
            self.assertEqual(merged[i], dst[i])
        with self.assertRaises(ValueError):
            decision.transferred(dst[:-1], src)

    def test_unpinned_master(self):
        for build in decision.SITES:
            with self.assertRaises(ValueError):
                decision.static_check(b'', build)
