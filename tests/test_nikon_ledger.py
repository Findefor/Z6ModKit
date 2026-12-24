"""Mutation controls on synthetic pool, shadow and descriptor witnesses."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_ledger as ledger


def event(pos, kind, regs, cpu=1):
    return ledger.Event(pos, pos*2, cpu, kind, ledger.sites('C1.70')[kind],
                        [regs.get(i, 0) for i in range(11)])


class Ledger(unittest.TestCase):
    def test_pool_lifetime_binds_node_header_and_object(self):
        base = 0xc235ea40
        insert = event(1, 0, {4: 5, 5: base+0x90, 6: 7})
        drop = event(2, 2, {4: base+0x90, 5: 5})
        pop = event(3, 3, {4: 5, 5: 7, 6: base+0x90, 9: 16})
        self.assertEqual(ledger.lists([insert, drop, pop], base), {3: insert})
        for rows in ([drop, pop], [insert, pop], [insert, pop, drop],
                     [insert, drop, event(2, 1, {4: 5, 5: base+16, 6: 7}), pop],
                     [insert, event(2, 2, {4: base+0x90, 5: 5}, 0), pop]):
            with self.assertRaises(ValueError):
                ledger.lists(rows, base)

    def test_final_operand_not_just_aligned_word(self):
        src = event(8, 12, {})
        for kind, regs in ((5, {4: 0x100, 0: 37}), (6, {0: 0x100, 1: 37}), (18, {4: 0x128, 0: 37})):
            e = event(3, kind, regs)
            tag = dict(seq=7, cpu=1, pc=e.pc, address=0x12c, width=4)
            self.assertTrue(ledger.source_writer({6: e}, src, tag, 0x100, 37, 'C1.70'))
            for change in (dict(seq=8), dict(cpu=0), dict(width=1), dict(address=0x12d)):
                with self.assertRaises(ValueError):
                    ledger.source_writer({6: e}, src, dict(tag, **change), 0x100, 37, 'C1.70')
            with self.assertRaises(ValueError):
                ledger.source_writer({6: e}, src, tag, 0x100, 38, 'C1.70')

    def test_stamp_is_local_and_full(self):
        e = event(1, 13, {})
        line = 'LS 2 120 1 1 103098b6 120 4'
        def check(s):
            return ledger.stamp([s], e, 0x120, expected=0x103098b6)
        self.assertEqual(check(line)['seq'], 1)
        for t in (line[:-1]+'1', line.replace('120 1', '124 1'), line.replace(' 2 ', ' 3 '),
                  line.replace(' 1 1 ', ' 3 1 '), line.replace(' 1 1 ', ' 1 0 ')):
            with self.assertRaises(ValueError):
                check(t)

    def test_original_shape_cannot_be_a_pc_only_store(self):
        shape = event(3, 5, {0: 37, 4: 0x100})
        src = event(7, 1, {})
        tag = dict(seq=shape.seq+1, cpu=shape.cpu, pc=shape.pc, address=0x12c, width=4)

        def writer(stamp):
            return ledger.source_writer({shape.seq: shape}, src, stamp, 0x100, 37,
                                        'C1.70', original=shape)

        self.assertEqual(writer(tag), 'stream')
        for pc in (0x101170c4, 0x103086a2, 0x10308bb4, 0x10309136):
            with self.assertRaisesRegex(ValueError, 'original W8 writer'):
                writer(dict(tag, pc=pc))
            self.assertTrue(writer(dict(tag, pc=pc, seq=12)).endswith('_pc_only'))

    def test_pc_only_does_not_claim_registers(self):
        tag = dict(seq=9, cpu=0, pc=0x10117090, address=0x12c, width=4)
        src = event(8, 12, {})
        self.assertEqual(ledger.source_writer({}, src, tag, 0x100, 0, 'C1.62'), 'unlink_pc_only')
        with self.assertRaises(ValueError):
            ledger.source_writer({}, src, tag, 0x100, 0, 'C1.70')

    def test_partial_strd_is_not_a_whole_word(self):
        tag = dict(seq=9, cpu=0, pc=0x10308ac2, address=0x12c, width=4)
        src = event(8, 12, {})
        self.assertEqual(ledger.source_writer({}, src, tag, 0x100, 0, 'C1.62'), 'overlap_pc_only')
        for change in (dict(address=0x12b), dict(width=2), dict(width=8)):
            with self.assertRaises(ValueError):
                ledger.source_writer({}, src, dict(tag, **change), 0x100, 0, 'C1.62')


    def test_release_activation_is_local_to_this_call(self):
        for build, child_lr in (('C1.70', 0x102ce6c5), ('C1.62', 0x102ce311)):
            def valid(cpu):
                def site(pos, kind, r0, r4, sp, lr):
                    e = event(pos, kind, {0: r0, 4: r4, 9: sp, 10: lr}, cpu)
                    e.pc = ledger.sites(build)[kind]
                    return e
                end = ledger.sites(build)[10] | 1
                return dict(frame=44, release=site(1, 9, 33, 44, 80, 0),
                            child=site(2, 4, 22, 33, 72, child_lr),
                            free=site(3, 4, 33, 44, 80, end),
                            clear=site(4, 10, 0, 44, 80, end))
            for cpu in (0, 1):
                ledger.release_context(valid(cpu), build)
            c = valid(1)
            c['free'].cpu = c['clear'].cpu = 0
            with self.assertRaisesRegex(ValueError, 'context'):
                ledger.release_context(c, build)
            for key in ('release', 'child', 'free', 'clear'):
                for field in ('cpu', 'stack', 'frame', 'r8'):
                    with self.subTest(build=build, key=key, field=field):
                        c = valid(1)
                        if field == 'cpu':
                            c[key].cpu = 0
                        else:
                            c[key].r[dict(stack=9, frame=4, r8=8)[field]] += 8
                        with self.assertRaisesRegex(ValueError, 'context'):
                            ledger.release_context(c, build)
            for key in ('child', 'free', 'clear'):
                c = valid(0)
                c[key].r[10] ^= 2
                with self.assertRaises(ValueError):
                    ledger.release_context(c, build)
            c = valid(0)
            del c['child']
            with self.assertRaises(ValueError):
                ledger.release_context(c, build)
