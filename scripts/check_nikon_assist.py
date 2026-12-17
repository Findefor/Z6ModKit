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


def run_case(build, image, name):
    trace = WaitTrace(image, BUILDS[build][1])
    initialise(trace, REGISTRATION[build])
    case = INPUTS[name]
    replay = Replay(build, image, case, cpu=trace.cpu)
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
    shape = replay.replay()['output']
    positive = name == 'compatible_nlog'
    denied = name in ('unreported_nlog', 'eight_bit_nlog')
    expected_live = [int(denied), int(positive), 0]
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
                          [1, request, int(positive and index == 2), case.request, 0, int(denied), 0, 0])
            require_equal('saved request', replay.word(replay.cell(SETTING)), request)
            active = int(positive and request)
            require_equal('live gate', replay.word(replay.cell(EFFECTIVE)), active)
            snapshot = replay.snapshot_report(CFG)
            require_equal('full snapshot gate', replay.word(CFG + 0x470, 1), active)
            require_equal('snapshot depth/tone', snapshot['depth_tone'],
                          [expected_live[0], 0, expected_live[1], 0])
            snapshots.append(snapshot)
            fields, serialized = capture_packets(trace, v, snapshot['depth_tone'][0])
            require_equal('local producer and packet selectors',
                          (serialized[0][1][0x2b], serialized[0][2][0xa8]), (active, active))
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
    return {'live_depth_nlog_hlg': expected_live, 'gate': [0, int(positive), 0],
            'vectors': passes, 'surface': descriptions[0], 'delta': delta,
            'packet_sha256': [[hashlib.sha256(packet).hexdigest() for _, _, packet in pair]
                              for pair in packets]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    parser.add_argument('--json', action='store_true')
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
    if args.json:
        print(json.dumps(reports, sort_keys=True))
    else:
        for build, cases in reports.items():
            print(f'{build}: PASS {len(cases)} 0→1→0 controls; local +2B/+A8 only with '
                  'compatible N-Log; unchanged HDMI command packet')


if __name__ == '__main__':
    main()
