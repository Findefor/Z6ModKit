"""Replay a candidate View Assist setting into local and HDMI command packets.

The saved-setting batch, dependency resolver, callback, full snapshot and
packet instructions share a CPU. Display geometry and buffer addresses are
supplied and held fixed; frame-packet slices omit asynchronous queues. The
English menu resource is not bound to the setting here. No pixels, HDMI
signal, external recorder or card recording are observed.
"""
import argparse
import hashlib
import json
from pathlib import Path

from unicorn import UC_HOOK_CODE

from analyze_frame_producer import BUILDS, CFG, OBJ, PIXELS, POOL, load_master
from check_nikon_joint import CASES, CTL, Replay, require_equal
from compare_hdmi_card import SITES as VIDEO, frame_packet, read_named_fields
from trace_mipu_registration import SITES as REGISTRATION, initialise
from trace_mipu_wait import WaitTrace


SETTING, EFFECTIVE = 0x126f, 0x1689
VECTOR = (0x1b0c, SETTING, EFFECTIVE, 0x126e, 0x12a4, 0x40000113, 0x40000134, 0x40000137)
CALLBACKS = {'C1.70': 0x1033a9da, 'C1.62': 0x1033a066}
INPUTS = {
    'compatible_nlog': CASES['nlog'],
    'compatible_off': CASES['response'],
    'unreported_nlog': CASES['three_samples']._replace(request=1),
    'eight_bit_nlog': CASES['eight_bit']._replace(request=1),
}


def capture_packets(trace, sites, depth):
    # Supply the same FHD rectangle and allocation to each native constructor.
    # Do not replace +46C…+470 or the movie-format bytes from the real snapshot.
    trace.put(CFG, 'BB', 1, 0)
    trace.put(CFG + 0xac, 'I', 4)
    trace.put(CFG + 0xec, '4H', 0, 0, 1920, 1080)
    trace.put(OBJ + 4, 'I', POOL)
    trace.put(POOL, 'I', PIXELS + 1)
    trace.run(sites.surface, OBJ, CFG)
    fields = read_named_fields(trace, sites.diagnostic)
    return fields, [frame_packet(trace, sites, fields, depth, mode) for mode in (0, 2)]


def packet_delta(off, on):
    """Compare every producer and serialized byte, separately for both outlets."""
    require_equal('output counts', (len(off), len(on)), (2, 2))
    result = []
    for expected, zero, one in zip((0, 1), off, on):
        require_equal('output route', (zero[0], one[0]), (expected, expected))
        byte_deltas = []
        for before, after, size in zip(zero[1:], one[1:], (112, 252)):
            require_equal('record sizes', (len(before), len(after)), (size, size))
            byte_deltas.append([i for i, (a, b) in enumerate(zip(before, after)) if a != b])
        result.append(byte_deltas)
    return result


def validate_delta(positive, delta):
    require_equal('local/HDMI packet delta', delta, [[[0x2b], [0xa8]], [[], []]]
                  if positive else [[[], []], [[], []]])


SPAN = 0x3000  # Compared prefix, not a bound on the firmware structure.


def snapshot_delta(positive, snapshots):
    if len(snapshots) != 3 or any(len(s) != SPAN for s in snapshots):
        raise ValueError('incomplete snapshot sequence')
    off, on, restore = snapshots
    if restore != off:
        raise ValueError('snapshot restoration')
    delta = [i for i, (a, b) in enumerate(zip(off, on)) if a != b]
    require_equal('snapshot changes', delta, [0x470] if positive else [])
    return delta


def run_case(build, image, name, *, lib=None, selection=None):
    trace = WaitTrace(image, BUILDS[build][1])
    initialise(trace, REGISTRATION[build])
    if selection is None:
        case = INPUTS[name]
        replay = Replay(build, image, case, cpu=trace.cpu)
    else:
        from check_nikon_ddc import Input, RegisterReplay, verify_output
        from check_nikon_output import apply_output
        from check_nikon_profile import profile_snapshot
        from check_nikon_rgb_route import route
        dimension, depth, tone = selection
        case = Input(depth=depth, request=int(tone == 'nlog'))
        replay = RegisterReplay(build, image, case, lib, cpu=trace.cpu, profile=tone, dimension=dimension)
    v = VIDEO[build]
    row = v.depth_registration + 24
    require_equal('registered setting', replay.word(row), SETTING)
    args = replay.word(row + 8)
    count, keys = replay.word(args), replay.word(args + 4)
    require_equal('argument count', count, len(VECTOR))
    require_equal('registered dependencies', tuple(replay.word(keys + 4*i) for i in range(count)),
                  VECTOR)
    callback = replay.word(row + 16) & ~1
    require_equal('callback', callback, CALLBACKS[build])
    display = replay.replay()
    shape = display['output']
    positive = name == 'compatible_nlog'
    denied = name in ('unreported_nlog', 'eight_bit_nlog')
    expected_live = [int(denied), int(positive), 0]
    hlg = 0
    extra, buffers, routes = {}, [], []
    if selection is not None:
        output = apply_output(replay)
        hlg = int(tone == 'hlg')
        denied = bool(depth)
        positive = not denied and tone in ('nlog', 'hlg')
        expected_live = [depth, int(positive and case.request), int(positive and hlg)]
        extra = dict(request=selection, traffic=replay.device.counts(),
                     saved=[replay.word(replay.cell(k)) for k in (0x126d, 0x126e, 0x12a4)],
                     parsed=replay.parsed, report=replay.reports, sink=display['sink'],
                     picture=output['snapshot'], output_job=[output['mode'], output['job']])
        verify_output(build, extra)
        require_equal('lane state', output['live'], expected_live)
    require_equal('output live depth/tone', shape['live'], expected_live)
    passes, snapshots, descriptions, packets = [], [], [], []

    def observe(*_):
        addr = replay.reg(1)
        passes.append([replay.word(addr + i*4) for i in range(count)])

    hook = trace.cpu.hook_add(UC_HOOK_CODE, observe, begin=callback, end=callback)
    try:
        for index, request in enumerate((0, 1, 0)):
            replay.put(CTL + 0xa00, SETTING)
            replay.put(CTL + 0xa04, request)
            replay.run(0x101005dc, CTL + 0xa00, CTL + 0xa04, 1, 1)
            replay.run(replay.s.dirty, 1, CTL + 0xa00)
            replay.run(replay.s.schedule, CTL + 0x100)
            require_equal('captured rule vector', passes[index],
                          [1, request, int(positive and index == 2), case.request, hlg, int(denied), 0, 0])
            require_equal('saved request', replay.word(replay.cell(SETTING)), request)
            active = int(positive and request)
            require_equal('live gate', replay.word(replay.cell(EFFECTIVE)), active)
            if selection is None:
                snapshot = replay.snapshot_report(CFG)
            else:
                # The builder updates an existing +1864 accumulator even in
                # no-op trials. Use the same empty destination on every pass.
                trace.cpu.mem_write(CFG, bytes(SPAN))
                snapshot = profile_snapshot(replay, CFG)
                require_equal('applied profile', snapshot, output['snapshot'])
                buffers.append(bytes(trace.cpu.mem_read(CFG, SPAN)))
                if dimension == 1 and not depth:
                    _, witness = route(image, build, output, buffers[-1][:0x2ce6], bytes(0x6000))
                    routes.append(witness)
            require_equal('full snapshot gate', replay.word(CFG + 0x470, 1), active)
            require_equal('snapshot depth/tone', snapshot['depth_tone'],
                          [expected_live[0], 0, *expected_live[1:]])
            snapshots.append(snapshot)
            fields, serialized = capture_packets(trace, v, snapshot['depth_tone'][0])
            selector = active * (1 + hlg)
            require_equal('local producer and packet selectors',
                          (serialized[0][1][0x2b], serialized[0][2][0xa8]), (selector, selector))
            if selection is not None:
                require_equal('HDMI HLG field', (serialized[1][1][0x64], serialized[1][2][0xe8]),
                              (expected_live[2], expected_live[2]))
            descriptions.append(fields)
            packets.append(serialized)
    finally:
        trace.cpu.hook_del(hook)
        replay.detach()
    require_equal('rule executions', len(passes), 3)
    require_equal('other snapshot fields', snapshots, [snapshots[0]] * 3)
    require_equal('surface fields', descriptions, [descriptions[0]] * 3)
    require_equal('full packet restoration', packets[2], packets[0])
    delta = packet_delta(packets[0], packets[1])
    validate_delta(positive, delta)
    if selection is not None:
        from trace_card_format import ensure_page
        from trace_display_curves import DISPLAY_BANK, SITES, local_banks
        # Replay the captured packets after the toggle sequence. The existing
        # local consumer starts at a supplied cache miss and clears each bank.
        for start, span in ((DISPLAY_BANK, 0x2000), (0x24040000, 0x3000)):
            for offset in range(0, span, 0x1000):
                ensure_page(trace, start+offset)
        extra['local_selector'] = [pair[0][2][0xa8] for pair in packets]
        extra['hdmi_hlg'] = [pair[1][2][0xe8] for pair in packets]
        banks = [local_banks(trace, SITES[build], v, 0, pair[0][2]) for pair in packets]
        require_equal('local upload counts', list(map(len, banks)), [0, 2*int(positive), 0])
        extra['local_banks'] = banks
        extra['snapshot_span'] = SPAN
        extra['snapshot_delta'] = snapshot_delta(positive, buffers)
        extra['snapshot_sha256'] = [hashlib.sha256(data).hexdigest() for data in buffers]
        if routes:
            require_equal('RGB route restoration and invariance', routes, [routes[0]] * 3)
            extra['rgb_route'] = routes[0]
    return {**extra, 'live_depth_nlog_hlg': expected_live, 'gate': [0, int(positive), 0],
            'vectors': passes, 'surface': descriptions[0], 'delta': delta,
            'packet_sha256': [[hashlib.sha256(packet).hexdigest() for _, _, packet in pair]
                              for pair in packets]}


def compare_banks(rows):
    by_key = {tuple(row['request']): row['local_banks'][1] for row in rows}
    keys = {(d, bit, tone) for d in (1, 2) for bit in (0, 1) for tone in ('off', 'nlog', 'hlg')}
    if set(by_key) != keys or len(rows) != len(keys):
        raise ValueError('incomplete or duplicated assist matrix')
    for (_, bit, tone), hashes in by_key.items():
        require_equal('size-independent local uploads', hashes, by_key[1, bit, tone])
        require_equal('local upload count', len(hashes), 2 if not bit and tone != 'off' else 0)
    base, log = by_key[1, 0, 'nlog']
    other, hlg = by_key[1, 0, 'hlg']
    if base != other or len({base, log, hlg}) != 3:
        raise ValueError('expected common first and distinct second display banks')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--ddc', action='store_true', help='also run the saved 30p DDC matrix')
    args = parser.parse_args()
    if not (args.master_170 or args.master_162):
        parser.error('supply at least one pinned stock EG master')
    if not __debug__:
        parser.error('do not run with -O')
    reports = {}
    for build, path in (('C1.70', args.master_170), ('C1.62', args.master_162)):
        if path is not None:
            image = load_master(path, build)
            reports[build] = {name: run_case(build, image, name) for name in INPUTS}
            if args.ddc:
                from check_nikon_ddc import responder
                from nikon_behavior import load
                from nikon_differentials import transport_cases
                with responder() as lib:
                    reports[build]['ddc'] = [run_case(build, image, None, lib=lib, selection=row['request'])
                                             for row in transport_cases(load(), build)]
                compare_banks(reports[build]['ddc'])
    if args.json:
        print(json.dumps(reports, sort_keys=True))
    else:
        for build, cases in reports.items():
            print(f'{build}: PASS {len(INPUTS)} original 0→1→0 controls; local +2B/+A8 only with '
                  'compatible N-Log; unchanged HDMI command packet')
            if args.ddc:
                print(f"{build}: PASS {len(cases['ddc'])} DDC controls; local gate for 10-bit N-Log/HLG")


if __name__ == '__main__':
    main()
