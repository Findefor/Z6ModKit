"""Join HDMI Off/Standard with the native upper movie request, without media.

The host runs scoped startup windows, supplies a movie-mode transition and
schedules the original subscriber. The original slot classifier and request
are not bypassed. Withholding a property-task turn is a negative control,
not a supported camera operation or a successful START.
"""
import argparse
import hashlib
import json
from pathlib import Path
from typing import NamedTuple

from unicorn.arm_const import UC_ARM_REG_R6 as R6

from analyze_frame_producer import BUILDS, STACK, STOP
from avc_w8_property import PROPERTY_EVENT_LITERAL, PROPERTY_TASK, SITES as PROPERTY
from avc_w8_restart import SITES as START
from check_nikon_joint import CASES, CTL, END, Replay, require_equal
from check_nikon_output import apply_output
from check_nikon_profile import apply_saved_profile, profile_snapshot, validate_profile
from movie_mode2_upper import SITES as UPPER
from run_w8_full_movie import PC as MOVIE
from trace_avc_service import SERVICE
from trace_card_avc import VIDEO, prepare_mutex_pool, source_probe
from trace_mipu_registration import initialise
from trace_mipu_wait import (LR, R0, R1, R2, R3, R4, REGISTRATION, SITES as WAIT, NativeFlags,
                             WaitTrace, code_hooks, registers, watch_writes, word)


class Sites(NamedTuple):
    mode_tail: int
    read_mask: int
    no_slot: int
    no_record_ready: int
    tested_mode: int
    no_mode_mask: int
    inhibit_a8: int


SITES = {
    'C1.70': Sites(0x103efd5a, 0x1026c7e6, 0x10459c36, 0x10459cc2, 0x10459cfa, 0x10459d50, 0x10459da0),
    'C1.62': Sites(0x103f147e, 0x1026c6aa, 0x10458d62, 0x10458dee, 0x10458e26, 0x10458e7c, 0x10458ecc),
}
CONTROLS = ('no_mode', 'queued', 'delivered', 'eight_bit', 'no_lane', 'lane_disabled', 'eight_no_lane')
EIGHT_BIT = {'eight_bit', 'eight_no_lane'}
NO_LANE = {'no_lane', 'eight_no_lane'}
FORMAT_SNAPSHOT = END + 0x8000
RETURN_BYTE = END + 0x300


def probe(image, build, case, *, display_factory=None):
    if hashlib.sha256(image).hexdigest() != BUILDS[build][0]:
        raise ValueError(f'{build}: wrong EG master')
    s, p, upper, start = SITES[build], PROPERTY[build], UPPER[build], START[build]
    movie = {name: pcs[int(build == 'C1.62')] for name, pcs in MOVIE.items()}
    t = WaitTrace(image, BUILDS[build][1])
    initialise(t, REGISTRATION[build])
    if display_factory is None:
        g = Replay(build, image, CASES['eight_bit' if case in EIGHT_BIT else 'response'], cpu=t.cpu)
    else:
        g = display_factory(build, image, t.cpu)
    try:
        display = g.replay()
        require_equal('reported sink', display['state'], 1)
        if display_factory is None:
            apply_saved_profile(g, 'STANDARD')
        apply_output(g, mask=0 if case in NO_LANE else 2, disable=case == 'lane_disabled')
    finally:
        g.detach()
    flags = NativeFlags(t, WAIT[build], capacity=32)
    prepare_mutex_pool(t, flags, build, 32, 0x200c0000)
    snapshot = word(t, start.snapshot_literal)
    notices, decisions, admission, accepted, queued = [], [], [], [], []
    mode_tests = []
    derived = []

    def call(pc, *args, stop=END):
        return g.run(pc, *args, stop=stop, stack=STACK)

    def observe(cpu, pc, _width, _):
        a, b = registers(cpu, R0, R1)
        if pc == start.parameter_receiver:
            count = word(t, b+4)
            assert a == 0x043f0000 and 0 < count <= 46
            notices.append([list(t.unpack(b+8+8*i, '2I')) for i in range(count)])
        elif pc == movie['admit']:
            rec, pair = registers(cpu, R4, R6)
            admission.append(dict(pair=list(t.unpack(pair, '2I')), ready=word(t, rec+0x1c),
                                  slot=t.unpack(rec+0x48, 'B')[0], free=t.unpack(rec+0x50, 'Q')[0],
                                  inhibit=word(t, rec+0xa8)))
        elif pc == movie['start']:
            accepted.append(a)
        elif pc == s.tested_mode:
            mode_tests.append(a)
        elif pc == 0x101005dc:
            for i in range(g.reg(2)):
                if word(t, a+4*i) == 0x1906:
                    derived.append([(cpu.reg_read(LR) & ~1)-4, word(t, b+4*i)])
        elif pc == 0x10100ee0:
            if word(t, a) == 0x1906:
                queued.append([word(t, a), word(t, a+0x800), word(t, a+0x1000)])
        else:
            decisions.append(pc)

    def drain():
        handle = word(t, word(t, PROPERTY_EVENT_LITERAL))
        if not flags.bits(handle):
            return
        call(PROPERTY_TASK, stop=0x101002d4)
        for _ in range(5):
            if not flags.bits(handle):
                break
            t.advance(0x101002d4, 0x101002ca, thumb=True)
            t.advance(0x101002ca, 0x101002d4, thumb=True)
        assert not flags.bits(handle)

    def movie_key(value):
        # Host supplies only key 4: selector, 168C and notice are firmware outputs.
        g.put(CTL+0x800, 4)
        g.put(CTL+0x804, value)
        call(0x101005dc, CTL+0x800, CTL+0x804, 1, 1)
        call(g.s.dirty, 1, CTL+0x800)
        call(g.s.schedule, CTL+0x100)
        drain()

    probes = (start.parameter_receiver, movie['gate'], movie['admit'], movie['start'],
              0x101005dc, 0x10100ee0, s.tested_mode, s.no_slot, s.no_record_ready, s.no_mode_mask, s.inhibit_a8)
    fields = ((snapshot+0x35, 1), (snapshot+0x18c, 1), (snapshot+0x168, 4))
    with source_probe(t), code_hooks(t, dict.fromkeys(probes, observe)), watch_writes(t, fields) as writes:
        call(upper.constructor, stop=SERVICE[build].task_start)
        call(upper.constructor+0x28, stop=upper.constructor+0x46)
        for pc in (p.locks, p.dimensions, 0x10100b44, 0x10101044):
            call(pc)
        # Create the real command event. Replay already made its free-list.
        call(0x10100350, stop=0x10100358)
        t.put(STACK, '4I', 0, 0, 0, STOP | 1)
        call(p.subscribe, stop=p.subscribe+0x10)
        channel, callback, keys, count = registers(t.cpu, R0, R1, R2, R3)
        assert (channel, callback, count) == (0x04180000, start.parameter_receiver | 1, 46)
        assert {0x168c, 0x1906, 0x1b0c} <= set(t.unpack(keys, '46I'))
        t.advance(p.subscribe+0x10, STOP, thumb=True)
        assert g.reg(0) == 0x100
        for pc in (p.bitmaps, p.publish_ops, p.bind_ops):
            call(pc)

        movie_key(0)
        for i, pc in enumerate(p.selectors):
            # Include the original first report's eight-key cache fill.
            call(pc-28 if i == 0 else pc, stop=pc+(10 if i == 0 else 6))
        call(p.caller-0x40, stop=p.caller+8)
        drain()
        movie_key(1)
        # This transition normalizes quality; resubmit the same saved format
        # batch and keep the live property and profile readback in this CPU.
        g.apply_format_request()
        drain()
        if case != 'no_mode':
            call(s.mode_tail)
            if case != 'queued':
                drain()
        params = profile_snapshot(g, FORMAT_SNAPSHOT)
        mode = call(VIDEO[build].mode_selector, FORMAT_SNAPSHOT)
        job = call(VIDEO[build].job_selector, mode)
        mask = call(s.read_mask, 0x40000100)
        snapshot_state = [g.word(snapshot+0x35, 1), g.word(snapshot+0x18c, 1), g.word(snapshot+0x168)]
        live = [call(0x10100490, key) for key in (4, 0x168c, 0x1b0c, 0x1906)]
        event = word(t, word(t, PROPERTY_EVENT_LITERAL))
        before_request = flags.bits(event)
        g.put(RETURN_BYTE, 0xa5, 1)  # distinguish a guest zero from untouched scratch
        call(movie['request'], RETURN_BYTE)
    return dict(picture=params, mask=mask, snapshot=snapshot_state, live=live, notices=notices,
                pending=before_request, decisions=decisions, admission=admission,
                queued=queued, accepted=accepted, result=g.word(RETURN_BYTE, 1),
                mode_test=mode_tests, derived=derived, output_job=[mode, job],
                stores=[[pc, address-snapshot, width, old, new] for pc, address, width, old, new in writes])


def validate_admission(build, case, row):
    s = SITES[build]
    old = int(build == 'C1.62')
    mode, delivery = case != 'no_mode', case not in ('no_mode', 'queued')
    expected_decisions = [MOVIE['gate'][old], s.no_slot]
    if not mode:
        expected_decisions.append(s.no_mode_mask)
    if delivery:
        expected_decisions.append(s.inhibit_a8)
    stores = [[START[build].valid_store, 0x18c, 1, 0, 1], [MOVIE['snapshot'][old], 0x35, 1, 0, 1]]
    if delivery:
        stores.append([(0x1045b1e4, 0x1045a310)[old], 0x168, 4, 0, 1])
    notices = [[[0x168c, 0]], [[0x1b0c, 1]], [[0x168c, 1]]]
    if delivery:
        notices.append([[0x1906, 1]])
    expected = dict(mask=2 * mode, snapshot=[1, 1, int(delivery)], live=[1, 1, 1, int(mode)], notices=notices,
                    pending=2 if case == 'queued' else 0, decisions=expected_decisions, stores=stores,
                    admission=[dict(pair=[0, 1 if case == 'queued' else 0x80000001],
                                    ready=1, slot=0, free=0, inhibit=int(delivery))],
                    derived=[[(0x103d4ec0, 0x103d4090)[old], 1]] if mode else [],
                    queued=[[0x1906, 1, 1]] if mode else [], accepted=[], result=0, mode_test=[int(mode)])
    for key, value in expected.items():
        require_equal(key, row[key], value)


def validate(build, case, row):
    validate_admission(build, case, row)
    validate_profile(build, 'STANDARD', True, row['picture'])
    require_equal('format tuple', row['picture']['format'], [0, 1, 4])
    lane = case not in NO_LANE and case != 'lane_disabled'
    require_equal('HDMI snapshot flags', row['picture']['flags'], 4 if lane else 0)
    expected_mode = 6 if case in EIGHT_BIT else 7
    require_equal('mode and job query', row['output_job'], [expected_mode, 9] if lane else [29, 6])
    require_equal('depth and tone', row['picture']['depth_tone'], [int(case in EIGHT_BIT), 0, 0, 0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for version in ('162', '170'):
        parser.add_argument(f'--master-{version}', type=Path, help='extracted stock EG master')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not (args.master_170 or args.master_162):
        parser.error('supply at least one pinned stock EG master')
    if not __debug__:
        parser.error('do not run with -O')
    rows = {}
    for build, path in (('C1.70', args.master_170), ('C1.62', args.master_162)):
        if path is None:
            continue
        image = path.read_bytes()
        rows[build] = {}
        for case in CONTROLS:
            row = probe(image, build, case)
            validate(build, case, row)
            rows[build][case] = row
    if args.json:
        print(json.dumps(rows, sort_keys=True))
    else:
        for build in rows:
            print(f'{build}: PASS {len(CONTROLS)} upper refusal controls; no successful upper START')


if __name__ == '__main__':
    main()
