"""Public controls for snapshot/slot lifetimes. No boot, marker rendering or ROM required."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_decision_frames as frames


def fixture(count):
    entries = [dict(ns=i+1, ordinal=i+1, pair=[100*i, 100*i+2]) for i in range(count)]
    slots = []
    for g in range(7):
        for j, k in enumerate((3, 1, 2)):
            e = entries[min(3*g+k, count)-1]
            for p, pointer in enumerate(e['pair']):
                slots.append((100+len(slots), g % 2*32+j*4+p, pointer))
    return entries, slots


class TestDecisionFrames(unittest.TestCase):
    def test_order_and_exhaustion_are_not_pixel_reads(self):
        for n, sixth, seventh in [(16, [16]*3, [16]*3), (19, [18, 16, 17], [19]*3),
                                  (21, [18, 16, 17], [21, 19, 20])]:
            entries, slots = fixture(n)
            banks = frames.banks(entries, slots)
            self.assertEqual([[e['ordinal'] for e in g] for g in banks[-2:]], [sixth, seventh])
            for i in range(30, 42):
                t, s, addr = slots[i]
                changed = slots.copy()
                changed[i] = (t, s, addr+1)
                with self.assertRaises(ValueError):
                    frames.banks(entries, changed)

    def test_both_real_slot_writes_and_their_lease(self):
        entries, slots = fixture(21)
        groups = frames.banks(entries, slots)
        read = dict(time=138, slot=32, pair=['6a4', '6a6'], programmed=[[130, 1700], [131, 1702]])
        self.assertEqual(frames.selected(groups, slots, 15, read), (5, entries[17]))
        for bad in (dict(read, pair=['6a4', '6a7']), dict(read, time=131),
                    dict(read, programmed=[[130, 1700], [111, 1702]]), dict(read, slot=0)):
            with self.assertRaises(ValueError):
                frames.selected(groups, slots, 15, bad)
        # An earlier bank can have exactly the requested addresses but its lease is over.
        stale = dict(time=138, slot=0, pair=['c8', 'ca'], programmed=[[100, 200], [101, 202]])
        with self.assertRaises(ValueError):
            frames.selected(groups, slots, 0, stale)

    def test_enqueue_does_not_freeze_pixels(self):
        pair = ['a0590000', 'a078fe00']
        old = dict(time=10, raw_candidate=68, marker=68, pair=pair, planes=['a', 'b'],
                   develop=71, status='matched_scope')
        new = dict(old, time=70, raw_candidate=154, marker=154, develop=157, planes=['c', 'd'])
        read = dict(time=80, latest_raw=155, latest_w1=154, generation=154, writer=1,
                    pair=pair, planes=['c', 'd'], programmed=[[40, 4], [41, 5]])
        entry = dict(ordinal=18, ns=30, descriptor=100)
        jobs = {157: dict(time=50, raw=154)}
        def load(r=read, stop=90):
            return frames.load(15, r, entry, jobs, [old, new], 20, stop)
        result = load()
        self.assertEqual([result[k]['fe'] for k in ('queued', 'slotted', 'consumed')], [68, 68, 154])
        self.assertEqual([result['raw_age'], result['w1_age']], [30, 10])
        self.assertTrue(result['before_stop'])
        self.assertFalse(load(stop=80)['before_stop'])
        self.assertIsNone(load(stop=None)['before_stop'])
        for bad in (dict(read, writer=0), dict(read, planes=['c', 'b']), dict(read, generation=68)):
            with self.assertRaises(ValueError):
                load(bad)
        with self.assertRaises(ValueError):
            frames.snapshot([old, dict(new, pair=[pair[0], 'b0000000'])], pair, 80)
        with self.assertRaises(ValueError):
            frames.snapshot([old], pair, 10)

    def test_unwritten_or_wrapped_not_evidence(self):
        pair = ['a0590000', 'a078fe00']
        self.assertIsNone(frames.snapshot([], pair, 80))
        wrapped = dict(time=20, raw_candidate=324, marker=68, pair=pair, develop=327,
                       status='ambiguous_marker')
        self.assertIsNone(frames.snapshot([wrapped], pair, 80)['fe'])
        entry = dict(ordinal=18, ns=30, descriptor=100)
        read = dict(time=80, latest_raw=165, latest_w1=164, generation=None, writer=None,
                    pair=pair, planes=['a', 'b'], programmed=[[40, 4], [41, 5]])
        with self.assertRaises(ValueError):
            frames.load(15, read, entry, {}, [], 10, 90)

    def test_intermediate_writes_do_not_vanish_when_surface_is_later_replaced(self):
        pair = ['a0590000', 'a078fe00']
        state = dict(ns=10)
        for plane in pair:
            line = f'VF 19 store 80 0 8d000000 {plane} 1520 1508 846 423'
            frames.earlier_planes([line], pair, state, 18)
            with self.assertRaises(ValueError):
                frames.earlier_planes([line], pair, state, 20)
            with self.assertRaises(ValueError):
                frames.earlier_planes([f'PX 1 path 2 3 {plane} 90000000 1024 576 1024 1024'],
                                      pair, state, 20)

    def test_only_pinned_observers_and_scoped_archives(self):
        cfg = dict(build='C1.70', arm='drop', schedule='same_pair')
        for binary in (frames.DECISION, frames.CADENCE, frames.prod.EXPECTED):
            self.assertTrue(frames.observer_matches(dict(cfg, binary=binary)))
        for binary in ('0'*64, frames.INNER, frames.WIRE, frames.OUTER):
            self.assertFalse(frames.observer_matches(dict(cfg, binary=binary)))
        archive = dict(build='C1.62', arm='drop', schedule='single_162', binary=frames.INNER)
        self.assertTrue(frames.observer_matches(archive))
        self.assertFalse(frames.observer_matches(dict(archive, arm='late')))

    def test_preview_can_end_before_a_distinct_fhd_restart(self):
        epochs = [dict(end=4), dict(name='off', t=6, end=12), dict(name='off', t=15)]
        fhd = [dict(time=15, dev=171, stores=[]), dict(time=16, dev=172, stores=[1, 2])]
        frames.smaller_transition(epochs[:2], 8, [], 170)
        frames.smaller_transition(epochs, 8, fhd, 170)
        for t, dev in ((6, 170), (12, 170), (8, 169)):
            with self.assertRaises(ValueError):
                frames.smaller_transition(epochs, t, fhd, dev)
        with self.assertRaises(ValueError):
            frames.smaller_transition(epochs[:2], 8, fhd, 170)
        with self.assertRaises(ValueError):
            frames.smaller_transition(epochs, 8, [], 170)
