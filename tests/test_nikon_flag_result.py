"""Synthetic source-log controls; no firmware or guest required."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_nikon_flag_result as study


def fixture(mask=0x50, *, observe_word=True, returned=None, b=0):
    """The request is between link and signal; ready precedes installation."""
    g, s = study.grid, study.source
    build = ("C1.70", "C1.62")[b]
    a5, tcb, tid, flag, slot = study.A5, study.TCB, study.TID, study.FLAG, study.RESULT_SLOT
    sender, sender_id, sp = 0xC2C1FD00, 0x010000CE, 0xC53B0FB0
    obj = study.OBJECT[b]
    sites = {k: v[b] for k, v in g.P.items()}
    lines = ["RT 0", "GT 0 0", f"GR 0 {g.LO} 1 8 0"]
    run, live, word = 0, 0, 0
    counts = dict(R=0, G=0)

    def emit(tag, fields, data, r10=0):
        seq = counts[tag]
        words = " ".join(f"{data.get(k, 0):x}" for k in fields)
        lines.append(f"{'RK' if tag == 'R' else 'GP'} {seq} {run} {words}")
        counts[tag] += 1
        if observe_word:
            new = " ".join(f"{n:x}" for n in (tcb, tid, flag, a5, live, slot, word, slot, r10))
            lines.append(f"MK {tag} {seq} {run} {new}")

    def rk(kind, **fields):
        defaults = dict(pc=s.K[kind] - 0x34 * b if kind in s.K else s.T[kind][b],
                        cpu=int(not run), task=sender, tid=sender_id, state=1,
                        base=flag - 32 * (0x1A5 - 1), count=0x200, sp=sp)
        emit("R", s.FIELDS, defaults | fields, r10=slot if kind == "instant" else 0)

    def gp(pc, **fields):
        defaults = dict(pc=pc, cpu=int(not run), current=sender, sp=sp, tbase=tcb, count=1,
                        waiter=tcb, tid=tid, system_top=slot + 8, flag=flag, id=a5, full=a5,
                        bits=live, state=2, waitid=a5, mask=0x1FF, mode=0x21)
        emit("G", g.FIELDS + g.EXTRA, defaults | fields)

    def write(bits, lr):
        nonlocal live
        gp(study.SITES["set"][b], r0=obj - 32, r1=bits, lr=lr, head=1, payload=2)
        rk("set", r0=obj, r1=bits, lr=lr)
        rk("set_pre", full=a5, r4=flag, r1=a5, bits=live, r6=bits, sp=sp - 0x4C)
        live |= bits
        rk("set_post", full=a5, r4=flag, r1=a5, bits=live, r6=bits, sp=sp - 0x4C)

    gp(sites["post"], code=0x04190042, r5=0x04190042, head=1, payload=2)
    rk("request")
    write(mask, s.T["request"][b] + 25)
    word = mask
    gp(sites["wake"], r0=tcb, r1=mask, r2=slot)
    rk("wake", r0=tcb, r1=mask, r2=slot, r4=flag, full=a5, bits=live, state=2, waitid=a5, mask=0x1ff, mode=0x21)
    gp(sites["wake"] + 4, state=1)
    rk("ready", r4=flag, full=a5, bits=live)
    live = 0
    write(0x10, study.SIGNAL_LR[b])
    lines.extend([f"GE 0 {g.LO + 100} 0", f"GR 1 {g.LO + 100} 0 8 0"])
    run = 1
    rk("install", task=tcb, tid=tid, r4=0, r5=tcb, waitid=a5, mask=0x1ff, mode=0x21)
    gp(sites["run"], current=tcb, sp=slot, r0=mask if returned is None else returned, state=1)
    gp(sites["run"] - 8, current=tcb, sp=slot, r0=obj, r2=slot, state=1)
    rk("test", task=tcb, tid=tid, r4=flag, full=a5, bits=live)
    rk("instant", task=tcb, tid=tid, r3=live, r4=flag, full=a5, bits=live)
    word = live
    live = 0
    rk("result", task=tcb, tid=tid, r4=flag, full=a5, bits=0)
    gp(sites["run"], current=tcb, sp=slot, r0=word, state=1)
    lines.extend([f"GE 1 {g.HI - 1} 0", f"RT {counts['R']}", f"GT 2 {counts['G']}"])
    rr = [[0, g.LO, 1, 8, 0, g.LO + 100, 0], [1, g.LO + 100, 0, 8, 0, g.HI - 1, 0]]
    return lines, build, rr


class FlagResultTest(unittest.TestCase):
    def test_combined_and_request_between_link_and_signal(self):
        for b in (0, 1):
            with self.subTest(build=b):
                report = study.collect(*fixture(b=b))
                self.assertEqual(report["status"], "PASS")
                self.assertEqual(report["first_mask"], "COMBINED")
                self.assertIs(report["order"]["request"]["between_link_and_signal"], True)
                self.assertIs(report["order"]["request_store"]["between_link_and_signal"], True)
                first, second = report["waits"]
                self.assertEqual((first["selected"], first["returned"], first["sampled_store"]),
                                 (0x50, 0x50, 0x50))
                self.assertEqual(first["events"]["return"]["live"], 0x10)
                self.assertEqual(first["slot_stability"], "UNCHANGED_AT_SAMPLES")
                self.assertEqual(first["events"]["ready_gp"]["state"], 1)
                self.assertEqual(second["path"], "INSTANT")
                self.assertEqual(second["events"]["instant"]["slot"]["word"], 0x50)
                self.assertEqual(second["sampled_store"], 0x10)
                self.assertEqual(set(first["observed_origins"]), {"0x10", "0x40"})
                self.assertEqual(second["unknown_origin_bits"], 0)

    def test_old_log_and_unexpected_return_are_not_rejected(self):
        old = study.collect(*fixture(mask=0x40, observe_word=False))
        self.assertEqual((old["status"], old["first_mask"], old["first_missing"]),
                         ("UNKNOWN", "40_FIRST", "first_slot_word_after_store"))
        changed = study.collect(*fixture(mask=0x20, returned=0x80))
        self.assertEqual((changed["status"], changed["first_mask"]), ("PASS", "OTHER"))
        self.assertFalse(changed["waits"][0]["return_matches_store"])

    def test_substituted_identity_and_rr_are_rejected(self):
        lines, build, rr = fixture()
        lines[4] = lines[4].replace("c2c208d0", "c2c208d4")
        report = study.collect(lines, build, rr)
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["reason"], "changed MK task, flag or result slot")

        lines, build, rr = fixture()
        rr[0][5] -= 1
        report = study.collect(lines, build, rr)
        self.assertEqual((report["status"], report["reason"]),
                         ("FAIL", "supplied RR does not match raw log"))

    def test_identity_across_wake_ready_install_and_return(self):
        for tag, pc, field in [
                ("RK", "1011e80c", "waitid"), ("GP", "1011121c", "waitid"),
                ("GP", "10111220", "waitid"), ("GP", "1011121c", "count"),
                ("RK", "101111bc", "r1"), ("RK", "101111c8", "r1"),
                ("GP", "10111220", "sp"), ("GP", "1035c95a", "mode"),
                ("RK", "1011121c", "mask")]:
            lines, build, rr = fixture()
            column = (study.source.FIELDS if tag == "RK" else study.grid.FIELDS).index(field)+3
            i = next(i for i, s in enumerate(lines) if s.startswith(tag+" ") and s.split()[3] == pc)
            words = lines[i].split()
            words[column] = "200" if field == "count" else "10001a6"
            lines[i] = " ".join(words)
            with self.subTest(tag=tag, pc=pc, field=field):
                self.assertEqual(study.collect(lines, build, rr)["status"], "FAIL")

    def test_false_mk_binding_and_partial_mk(self):
        lines, build, rr = fixture()
        lines[4] = lines[4].replace(" G 0 0 ", " G 0 1 ")
        report = study.collect(lines, build, rr)
        self.assertEqual((report["status"], report["reason"]), ("FAIL", "wrong MK parent or field count"))

        lines, build, rr = fixture()
        wake = next(i for i, line in enumerate(lines) if line.startswith("RK ") and " 1011121c " in line)
        del lines[wake + 1]
        report = study.collect(lines, build, rr)
        self.assertEqual((report["status"], report["first_missing"]),
                         ("UNKNOWN", "first_slot_word_after_store"))


if __name__ == "__main__":
    unittest.main()
