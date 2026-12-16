"""L1: compare shared and private W6 sinks before the closed W3 gate."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
from types import SimpleNamespace

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

from avc_producer_stream import CARD, SIZE
from check_safety_frame_chain import execute
from check_safety_late_event import BASE, BUILDS, MODEL, ipcu, library, load_master
from check_safety_ring import TRACE as RING_TRACE
from check_w8_admission import Boundary
from movie_iip_model import PIN
from safety_frame_chain import Image
from safety_ring import C_OFFSET, CHANNELS, Ring, decode, differences, hashes, read_card, spans


TRACE = RING_TRACE.with_name('safety-surface-lifetime.json')
WIDTH = 1920
LAYOUT = ((0, 1080*WIDTH), (C_OFFSET, 540*WIDTH))
FRAMES = range(20, 23)
LAST_TICK = 12
GATE_PC = {'C1.70': '0x1026b1f2', 'C1.62': '0x1026b0b6'}

# Independent review points. Each offset is relative to the affected plane,
# not to the start of the allocation. Write ordinals restart each turn.
INTERVALS = {
    (9, '20'): ((1021, 2640), (None, None), {2640: (0, 0), 5280: (0, 0)}),
    (10, '21'): ((1021, 2640), ((4261, 838144, 5280, 1976832, 1020), None),
                 {2640: (0, 0), 4260: (0, 0), 4261: (1012, 0), 5280: (1031941, 0)}),
    (11, '21'): (None, (None, (4261, 323072, 4940, 1019392, 680)),
                 {4260: (1031941, 0), 4261: (1031941, 1021), 4940: (1031941, 690549),
                  5280: (1031941, 690549)}),
    (11, '22'): ((1021, 2640), ((5108, 0, 5280, 177152, 173), None),
                 {2640: (0, 0), 5107: (0, 0), 5108: (1020, 0), 5280: (176007, 0)}),
    (12, '22'): (None, ((4261, 620032, 5280, 1758720, 1020), None),
                 {4260: (176007, 0), 4261: (177021, 0), 5280: (1214060, 0)}),
}


def intersection(a, n, b, m):
    lo, hi = max(a, b), min(a+n, b+m)
    return (lo, hi) if lo < hi else None


def snapshot(actual, expected):
    return dict(different=differences(actual, expected), sha256=hashes(actual), slate=decode(actual[0]))


def replay_cuts(base, before, expected, journal, *, private=False):
    """First and last W6 writes per plane, in output-write (not DMA time) order."""
    buffers = [bytearray(b) for b in before]
    own = []
    overlays = [[], []]
    for ordinal, (channel, address, payload) in enumerate(journal, 1):
        for plane, (start, span) in enumerate(LAYOUT):
            region = intersection(base+start, span, address, len(payload))
            if region is None:
                continue
            lo, hi = region
            assert channel in (3, 6), (base, channel, address)
            if channel == 3:
                own.append(ordinal)
            else:
                overlays[plane].append((ordinal, lo-base-start, hi-base-start))

    # Capture the state on both sides of concrete writes, not just turn endpoints.
    cuts = {len(journal)}
    if own:
        cuts.add(own[-1])
    for hits in overlays:
        if hits:
            first, last = hits[0][0], hits[-1][0]
            cuts.update((first-1, first, last))
    samples = {}
    if 0 in cuts:
        samples[0] = snapshot(before, expected)
    for ordinal, (channel, address, payload) in enumerate(journal, 1):
        if not (private and channel == 6):
            for buf, (start, span) in zip(buffers, LAYOUT):
                origin = base+start
                region = intersection(origin, span, address, len(payload))
                if region:
                    lo, hi = region
                    buf[lo-origin:hi-origin] = payload[lo-address:hi-address]
        if ordinal in cuts:
            samples[ordinal] = snapshot(tuple(map(bytes, buffers)), expected)

    return dict(w3=[own[0], own[-1], len(own)] if own else None,
                w6=[dict(first=list(h[0]), last=list(h[-1]), writes=len(h),
                         touched=sum(hi-lo for _, lo, hi in h)) if h else None for h in overlays],
                cuts=[[i, samples[i]] for i in sorted(samples)]), tuple(map(bytes, buffers))


class SurfaceLifetime(Ring):
    isolated = False

    def inspect(self, variant):
        self.pixel_ops = []
        self.evidence = []
        self.sink_ranges = {}
        self.observed_gate = []
        return super().inspect(variant)

    def map_outputs(self, programmed):
        super().map_outputs(programmed)
        self.write_owners = {}
        self.sink_ranges = {}
        for ch in CHANNELS:
            for lo, hi, width in spans(self.win, programmed, (ch,)):
                if ch == 6 and self.isolated:
                    self.sink_ranges[lo] = bytearray(hi-lo)
                for address in range(lo, hi, width):
                    assert (address, width) not in self.write_owners
                    self.write_owners[address, width] = ch
        self.cut_bases = {self.w3_cards[f-12][1] for f in FRAMES if f-12 < len(self.w3_cards)}
        self.cut_bases &= self.previous.keys()
        self.live_cuts = {base: {} for base in self.cut_bases}
        # Map actual output rows to before/after checkpoints. Counts are
        # independent of the order, which the callbacks observe below.
        self.own_left = {base: 1620 for base in self.cut_bases if base == programmed[3]}
        self.alias_left = {}
        self.alias_seen = set()
        for key, ch in self.write_owners.items():
            if ch != 6:
                continue
            address, length = key
            for base in self.cut_bases:
                for plane, (offset, span) in enumerate(LAYOUT):
                    if intersection(base+offset, span, address, length):
                        tag = (base, plane)
                        self.alias_left[tag] = self.alias_left.get(tag, 0) + 1

    def alias_cuts(self, address, payload, ordinal):
        """Take a live sample just before the first matching W6 commit."""
        after = set()
        for (base, plane), remaining in self.alias_left.items():
            offset, span = LAYOUT[plane]
            if not intersection(base+offset, span, address, len(payload)):
                continue
            tag = (base, plane)
            if tag not in self.alias_seen:
                self.live_cuts[base][ordinal-1] = hashes(read_card(self.t, base))
                self.alias_seen.add(tag)
                after.add(base)
            assert remaining > 0
            self.alias_left[tag] -= 1
            if remaining == 1:
                after.add(base)
        return after

    def observe_writes(self, slot, row):
        # This is the only intervention. Do not edit the commanded address
        # or data, program an MMIO row, or suppress the write record.
        d, cpu = self.dev, self.t.cpu
        original = d.trace
        writes = []
        self.journal = []

        def capture(address, payload):
            ch = self.write_owners.get((address, len(payload)))
            assert ch in CHANNELS
            writes.append((address, payload))
            self.journal.append((ch, address, payload))
            ordinal = len(writes)
            after = set()
            if ch == 3 and self.own_left:
                dest = self.bank_row[3]
                self.own_left[dest] -= 1
                if self.own_left[dest] == 0:
                    after.add(dest)
            if ch == 6:
                after = self.alias_cuts(address, payload, ordinal)
            if ch == 6 and self.isolated:
                origin, = (lo for lo, dest in self.sink_ranges.items()
                           if lo <= address and address+len(payload) <= lo+len(dest))
                self.sink_ranges[origin][address-origin:address-origin+len(payload)] = payload
            else:
                cpu.mem_write(address, payload)
            for base in after:
                self.live_cuts[base][ordinal] = hashes(read_card(self.t, base))

        d.trace = SimpleNamespace(cpu=SimpleNamespace(mem_read=cpu.mem_read, mem_write=capture))
        try:
            Image.turn(self, slot, row)
        finally:
            d.trace = original
        assert not any(self.own_left.values()) and not any(self.alias_left.values())
        if self.isolated:
            for origin, dest in self.sink_ranges.items():
                chunks = sorted((address, payload) for ch, address, payload in self.journal
                                if ch == 6 and origin <= address < origin+len(dest))
                assert b''.join(payload for _, payload in chunks) == dest
        return writes

    def audit(self, writes, counts, crop, stamp):
        # Keep Stage 4's full post-turn/ordered readback oracle; filter only
        # writes already committed in separate memory, not those seen by IIP.
        assert counts == [1620, 1620, 1020, 1020] and stamp == self.lv
        assert [(a, v) for _, a, v in self.journal] == writes
        keep = [(a, v) for ch, a, v in self.journal if not self.isolated or ch != 6]
        changed, effects = super().audit(keep, counts, crop, stamp)
        digest = sha256()
        for ch, address, payload in self.journal:
            digest.update(pack('<BII', ch, address, len(payload)))
            digest.update(payload)
        measured = dict(tick=self.lv, selected=self.bank_row[3],
                        w8_crop=hashes(crop), write_sha256=digest.hexdigest(), targets={})
        for frame in FRAMES:
            i = frame-12
            if i >= len(self.w3_cards):
                continue
            _, base = self.w3_cards[i]
            if base not in self.previous:
                continue
            expected = self.shadow[base][1]
            before = self.previous[base]
            cuts, replayed = replay_cuts(base, before, expected, self.journal, private=self.isolated)
            actual = read_card(self.t, base)
            assert replayed == actual, (self.lv, frame)
            self.live_cuts[base][len(writes)] = hashes(actual)
            assert self.live_cuts[base] == {i: view['sha256'] for i, view in cuts['cuts']}
            measured['targets'][str(frame)] = dict(base=base, expected=hashes(expected), **cuts)
        self.evidence.append(measured)
        return changed, effects

    def watch_ring(self, cpu, pc, width, unused):
        super().watch_ring(cpu, pc, width, unused)
        if pc == self.t.s.event_a8+18 and self.subject in FRAMES:
            _, base = self.w3_cards[self.subject-12]
            expected = self.shadow[base][1]
            self.observed_gate.append(dict(frame=self.subject, tick=self.lv, base=base, pc=pc,
                                           view=snapshot(read_card(self.t, base), expected)))

    def measure(self, cpu, access, address, size, value, unused):
        self.pixel_ops.append((self.subject, access, address, size))

    def turn(self, slot, row):
        if self.lv == LAST_TICK:
            assert not self.pixel_ops and not self.data and not any(self.avc.inputs)
            raise Boundary(dict(turns=self.lv_log, output=self.evidence, gates=self.observed_gate,
                                pixel_cpu_accesses=len(self.pixel_ops)))
        super().turn(slot, row)
        # Snapshot which CPU accesses occur from the first observed outputs
        # onward. Host callback reads/writes are not ARM bus accesses.
        if self.lv == 3:
            # One bound covers the first fourteen contiguous W3 slots (F12–25).
            # It is based on the fixture's published allocation, not on camera RAM.
            self.t.cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, self.measure,
                                begin=CARD, end=CARD+14*SIZE-1)


def run(data, build):
    with library(MODEL/'expeed6_h264.c') as h264, ipcu.library(MODEL/'expeed6_dsp.c') as peer:
        class PrivateW6(SurfaceLifetime):
            isolated = True

        shared = execute(data, build, SurfaceLifetime, 'early', h264, peer)
        separate = execute(data, build, PrivateW6, 'early', h264, peer)
    return dict(build=build, sha256=BUILDS[build][0], load_base=hex(BASE), pin=PIN,
                shared=shared, separate=separate)


def validate(result):
    build = result['build']
    assert (result['sha256'], result['load_base'], result['pin']) == (BUILDS[build][0], hex(BASE), PIN)
    shared, separate = (result[k] for k in ('shared', 'separate'))
    ring = json.loads(RING_TRACE.read_text())[build]['cases']['early']['turns'][:LAST_TICK-2]
    assert shared['turns'] == ring
    # Omit only W3 byte-change, cross-window damage and gate payload from
    # equality; everything else (including transfer counts) must match.
    omit = {11, 13, 17}
    for a, b in zip(ring, separate['turns']):
        assert len(a) == len(b)
        assert all(x == y for i, (x, y) in enumerate(zip(a, b)) if i not in omit)
        assert not b[13] and b[17] == [a[17][0], True, a[17][0]]
    assert shared['pixel_cpu_accesses'] == separate['pixel_cpu_accesses'] == 0
    for mode in (shared, separate):
        assert [r[0] for r in mode['turns']] == list(range(3, LAST_TICK+1))
        assert [r['tick'] for r in mode['output']] == list(range(3, LAST_TICK+1))
    expected = {}
    seen = set()
    for a, b in zip(shared['output'], separate['output']):
        assert {k: v for k, v in a.items() if k != 'targets'} == {k: v for k, v in b.items() if k != 'targets'}
        assert a['targets'].keys() == b['targets'].keys()
        assert a['selected'] == ring[a['tick']-3][2]
        assert len(bytes.fromhex(a['write_sha256'])) == 32
        for frame, aa in a['targets'].items():
            bb = b['targets'][frame]
            key = (a['tick'], frame)
            own, foreign, delta = INTERVALS[key]
            seen.add(key)
            assert {k: v for k, v in aa.items() if k != 'cuts'} == {k: v for k, v in bb.items() if k != 'cuts'}
            assert aa['base'] == ring[int(frame)-14][2]
            assert aa['w3'] == ([*own, 1620] if own else None)
            assert len(aa['w6']) == 2
            for measured, planned in zip(aa['w6'], foreign):
                if planned is None:
                    assert measured is None
                    continue
                first, lo, last, hi, count = planned
                assert measured == dict(first=[first, lo, lo+1024], last=[last, hi-1024, hi],
                                        writes=count, touched=count*1024)
            assert [i for i, _ in aa['cuts']] == [i for i, _ in bb['cuts']] == list(delta)
            assert {i: tuple(s['different']) for i, s in aa['cuts']} == delta
            assert all(s['different'] == [0, 0] and s['sha256'] == bb['expected']
                       for _, s in bb['cuts'])
            # The last gate alone does not establish when the slate was lost.
            # T11's first overlapping W6 row starts at F22 luma offset zero.
            slate = int(frame) - 11
            assert all(shot['slate'] == slate for _, shot in bb['cuts'])
            for ordinal, shot in aa['cuts']:
                erased = frame == '22' and (a['tick'], ordinal) >= (11, 5108)
                assert shot['slate'] == (None if erased else slate)
                assert len(shot['sha256']) == len(aa['expected']) == 2
                assert all(len(bytes.fromhex(digest)) == 32 for digest in shot['sha256'])
                assert [n == 0 for n in shot['different']] == [
                    x == y for x, y in zip(shot['sha256'], aa['expected'])]
            if own:
                assert frame not in expected and a['w8_crop'] == aa['expected']
            else:
                prev, _ = expected[frame]
                assert aa['base'] == prev['base'] and aa['expected'] == prev['expected']
                assert aa['cuts'][0][1] == prev['cuts'][-1][1]
            expected[frame] = (aa, bb)
    assert seen == INTERVALS.keys()
    for arm, mode in enumerate((shared, separate)):
        assert [g['frame'] for g in mode['gates']] == list(FRAMES)
        for g in mode['gates']:
            frame = g['frame']
            witness = expected[str(frame)][arm]
            assert g == dict(frame=frame, tick=frame-10, base=witness['base'],
                             pc=GATE_PC[build], view=witness['cuts'][-1][1])
    assert [g['view']['slate'] for g in shared['gates']] == [9, 10, None]
    assert [g['view']['slate'] for g in separate['gates']] == [9, 10, 11]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check-trace', action='store_true')
    mode.add_argument('--trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    data = load_master(args.master, args.build)
    result = run(data, args.build)
    validate(result)
    if args.check_trace and result != json.loads(TRACE.read_text())[args.build]:
        raise SystemExit('changed evidence: inspect --trace before updating')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{args.build} PASS: paired modeled sinks; closed gate, no camera or AVC')


if __name__ == '__main__':
    main()
