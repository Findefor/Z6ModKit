from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_session_origin as origin


class SessionOrigin(unittest.TestCase):
    def test_partial_is_not_restore(self):
        for s in origin.decision.SITES.values():
            cfg = 0xc3c5a040
            bulk = (0, 0, 0, 0, cfg+0xac)
            data = bytes(0x46c)+origin.OFF
            snapshot = origin.decision.Snapshot(origin.launch.HISTORY, cfg, bytes(0x17c), data, data)
            rows = {pc: ((0,), snapshot) for pc in s.snapshots}
            origin.compare(s, cfg, bulk, rows)
            with self.assertRaises(ValueError):
                origin.compare(s, cfg, bulk, {**rows, s.partial+4: ((1,), snapshot)})
            with self.assertRaises(ValueError):
                origin.compare(s, cfg, bulk, {**rows, s.compare: ((0,), snapshot._replace(
                    prior=data[:-2]+bytes([1, 0])))})
            with self.assertRaises(ValueError):
                origin.compare(s, cfg, (1, *bulk[1:]), rows)

    def test_both_loads_require_post_value_and_owner(self):
        for build, p in origin.SITES.items():
            for seq, pc, reg in ((4, p.narrow, 'r1'), (6, p.wide, 'r2')):
                cfg = 0xc3c5a040
                before = origin.Probe(seq, pc, 0, 0xc2d0cf80, 1, cfg, 0x10001, 1,
                                      1, 0x4380780, cfg, 0, 0, 0, 0)
                after = before._replace(seq=seq+1, pc=pc+4, **{reg: 1})
                origin.paired(before, after, build)
                for bad in (after._replace(ordinal=2), after._replace(cfg=cfg+0x3000),
                            after._replace(pc=pc+2), after._replace(**{reg: 0})):
                    with self.assertRaises(ValueError):
                        origin.paired(before, bad, build)

    def test_copy_and_bulk_are_not_interchangeable(self):
        for build, p in origin.SITES.items():
            cfg = 0xc3c5a040
            copy = origin.Probe(10, p.copy+28, 0, 0, 0, cfg, 0, 0, 0, 0, cfg,
                                origin.launch.HISTORY, 0x2f90, 0, 1)
            final = copy._replace(seq=11, pc=copy.pc+4, word=1, lr=copy.pc+5)
            origin.paired(copy, final, build)
            with self.assertRaises(ValueError):
                origin.paired(copy, final._replace(word=0x10001), build)
            bulk = copy._replace(seq=8, pc=p.store, r0=0, word=0x10001)
            after = bulk._replace(seq=9, pc=p.store+4, word=1)
            origin.paired(bulk, after, build)
            with self.assertRaises(ValueError):
                origin.paired(bulk, after._replace(word=0x10001), build)

    def test_incomplete_probe_cannot_count_as_read(self):
        for build, p in origin.SITES.items():
            dc = f"DC36 {p.narrow:x} 0 c3c5a040 1 1 0 0 c2d0cf80 " + "0 " * 9
            fw = f"FW43 4 {p.narrow:x} 0 c2d0cf80 1 c3c5a040 10001 1 1 4380780 c3c5a040 1 1 0 0"
            for lines in ([dc], [fw], [dc, fw], [dc, fw.replace('10001', '1'), dc]):
                with self.assertRaises(ValueError):
                    list(origin.probes(lines, build))
