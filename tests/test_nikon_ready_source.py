"""Small public CPU1 controls: no guest, firmware or disk images."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_nikon_ready_source as source


def point(kind, i, task=100, **values):
    defaults = dict.fromkeys(source.FIELDS, 0)
    defaults.update(pc=source.K[kind] if kind in source.K else source.T[kind][0],
                    task=task, tid=task+1, state=1, sp=0x1000, base=0x10000, count=512,
                    r4=0x10000+421*32, full=source.NESTED)
    defaults.update(values)
    return source.Point(i, i, kind, **defaults)


def sequence(instant=False, interrupt=False):
    items = []
    def add(kind, **kwargs):
        items.append(point(kind, len(items)+1, **kwargs))

    def signal():
        add("set", task=200, sp=0x104c, r1=16, r0=800)
        if interrupt:
            add("set", task=200, sp=0xf80, r1=0x8000, r0=900)
        add("set_pre", task=200, r1=source.NESTED, r6=16)
        add("set_post", task=200, r1=source.NESTED, r6=16, bits=16)

    if instant:
        signal()
    add("wait", r0=source.NESTED, r1=16, r2=1, r3=500, stack=0xffffffff)
    add("test", r1=100, r6=1, r7=16, bits=16 if instant else 0)
    if instant:
        add("instant", r3=16)
        add("result", r6=1, r7=16, bits=16)
    else:
        add("park", r1=0xffffffff)
        add("result", state=2, waitid=source.NESTED, mode=1, mask=16, r6=1, r7=16)
        signal()
        add("wake", task=200, state=2, r0=100, r1=16, r2=500, bits=16,
            waitid=source.NESTED, mask=16, mode=1)
        add("ready", task=200, bits=16)
        add("install", waitid=source.NESTED)
    add("ret", lr=source.T["ret"][0]+1)
    add("wrap", r0=1)
    add("clear", r0=800, r1=16, sp=0x103c)
    add("clear_pre", r1=source.NESTED, r6=0xffffffef, bits=16)
    add("clear_post", r1=source.NESTED, r6=0xffffffef)
    return items


def evaluate(items):
    rr = [[i, i*10, 0, 0, 0, i*10+5] for i in range(len(items)+3)]
    audit = source.Audit(items, rr)
    return audit.wait(audit.one("wait"), 0, 100)


class SourceControls(unittest.TestCase):
    def test_instant_and_park_are_not_equivalent(self):
        hit, empty = evaluate(sequence(True))
        parked, parts = evaluate(sequence())
        self.assertTrue(hit["immediate"])
        self.assertEqual(empty, [])
        self.assertFalse(parked["immediate"])
        self.assertEqual([i[2] for i in parts], ["wait", "ready"])
        self.assertEqual(hit["flags"], [16, 16, 0, 16, 16, 0])
        self.assertEqual(parked["flags"], [0, 0, 0, 16, 16, 0])
        self.assertEqual((hit["kernel_rc"], hit["wrapper_rc"]), (0, 1))

    def test_interrupted_setter_uses_stack_not_last_tcb(self):
        out, _ = evaluate(sequence(interrupt=True))
        self.assertEqual(out["timeline"]["setter"]["line"], 5)
        broken = sequence(interrupt=True)
        broken[4] = broken[4]._replace(sp=0x1080)
        with self.assertRaises(ValueError):
            evaluate(broken)

    def test_no_missing_or_duplicate_evidence(self):
        for kind in ("park", "wake", "ready", "install", "ret", "wrap", "clear_post", "set_pre"):
            rows = sequence()
            changed = next(r for r in rows if r.kind == kind)
            for bad in ([p for p in rows if p != changed], rows+[changed]):
                with self.subTest(kind=kind), self.assertRaises(ValueError):
                    evaluate(bad)

    def test_wrong_task_generation_result_and_clear(self):
        for kind, field, value in (("wait", "stack", 100), ("wait", "r2", 0x21),
                                   ("test", "full", source.NESTED+65536), ("result", "state", 1),
                                   ("wake", "mask", 32), ("wake", "r2", 501), ("wake", "r0", 200),
                                   ("install", "tid", 102), ("ret", "r0", 1), ("wrap", "r0", 0),
                                   ("set_post", "bits", 0), ("clear_post", "bits", 16),
                                   ("clear", "r0", 801), ("park", "r4", 0x10000)):
            items = [r._replace(**{field: value}) if r.kind == kind else r for r in sequence()]
            with self.subTest(kind=kind, field=field), self.assertRaises(ValueError):
                evaluate(items)

    def test_relocated_flag_slot_rejected(self):
        for sites in ({"park"}, {"wake"}, {"ready"}, {"wake", "ready"}):
            with self.subTest(sites=sites), self.assertRaises(ValueError):
                evaluate([p._replace(r4=p.r4+4096, base=p.base+4096) if p.kind in sites else p
                          for p in sequence()])

    def test_changed_table_count_rejected(self):
        for site in ("park", "result", "wake", "ready"):
            with self.subTest(site=site), self.assertRaises(ValueError):
                evaluate([p._replace(count=p.count+1) if p.kind == site else p for p in sequence()])

    def test_immediate_hit_and_both_write_edges_share_identity(self):
        for kind in ("instant", "set_pre", "set_post", "clear_pre", "clear_post"):
            for edits in (dict(count=513), dict(base=0x11000, r4=0x144a0)):
                with self.subTest(kind=kind, edits=edits), self.assertRaises(ValueError):
                    evaluate([p._replace(**edits) if p.kind == kind else p for p in sequence(True)])

    def test_false_instant(self):
        with self.assertRaises(ValueError):
            evaluate([r._replace(bits=0) if r.kind == "test" else r for r in sequence(True)])

    def test_bounds_no_double_charge(self):
        parts = [(20, 40, "wait"), (55, 59, "ready"), (63, 65, "run")]
        self.assertEqual(source.allocation(10, 70, parts),
                         dict(wait=20, ready=4, run=2, residual=34, window=60))
        for bad in ((30, 50, "run"), (2, 4, "run"), (66, 72, "wait")):
            with self.assertRaises(ValueError):
                source.allocation(10, 70, parts+[bad])

    def test_totals_cpu_build_and_dispatch(self):
        p = point("wait", 0)
        line = "RK 0 0 "+" ".join(f"{n:x}" for n in p[3:])
        lines = ["RT 0", "GR 0", line, "GE 0", "RT 1"]
        rr = [[0, 0, 0]]
        self.assertEqual(source.parse(lines, rr, 0)[0].task, p.task)
        for bad, build in ((lines[:-1], 0), (lines, 1), (lines[:3]+lines[2:], 0),
                           (lines[:2]+[line.replace(" 0 64 ", " 1 64 ")]+lines[3:], 0)):
            with self.assertRaises(ValueError):
                source.parse(bad, rr, build)

    def test_projection_does_not_remove_parent_drift(self):
        def parent(level, tag, event):
            return (dict(inputs=dict(timer_grid="same"), log=tag, level=level, files={}, rr_sha256="r"),
                    [event], None, dict(inputs={}))
        left = parent("waits", "a", "GP parent")
        source.compare(left, parent("source", "b", "GP parent"))
        for bad in (left, parent("source", "b", "GP other")):
            with self.assertRaises(ValueError):
                source.compare(left, bad)
