"""Join job-9 W1 shadow stores, IIP writes and the separate AVC receipt."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from check_nikon_cold import require
from check_nikon_owner import check
import check_nikon_fidelity as fidelity
from run_w8_full_movie import MASTERS

# Runtime Thumb sites: MMIO publisher; pointer load and shadow store;
# builder index write; replenish, nonempty-list pop, and common return.
SITES = {
    'C1.70': (0x103bf8d4, 0x102bf7ce, 0x102bf7d0, 0x10264e98, 0x102ce452, 0x102ce45a, 0x102ce466),
    'C1.62': (0x103beb38, 0x102bf41a, 0x102bf41c, 0x10264d5c, 0x102ce09e, 0x102ce0a6, 0x102ce0b2),
}
TRAJECTORY = ('build', 'observer', 'inverse', 'initial', 'movie', 'jobs', 'writes', 'reads', 'nals', 'timeline')


def publication(lines, build, turn):
    """Use the MMIO store at the selected row's last programming time."""
    copy_pc, load_pc, shadow_pc, builder, replenish, queued, returned = SITES[build]
    offset = 0x2204 + 0x40 * turn['row']
    pointers, shadow = {}, {}
    route = None
    last_load = None
    last_return = None
    for i, line in enumerate(lines):
        if line.startswith('RU error'):
            raise ValueError('producer register unavailable')
        if line.startswith('RU '):
            pc, *r = [int(field, 16) for field in line.split()[1:]]
            require(len(r) == 15, 'incomplete producer registers')
            if pc in (queued, replenish):
                route = ('pool+70', r[0]-0x70) if pc == queued else ('replenish', r[1])
            elif pc == returned:
                last_return = (route, r[5], r[4])
                route = None
            elif pc == builder:
                take = None
                if last_return is not None:
                    require(last_return[1] == r[0] and last_return[0] is not None and
                            last_return[0][1] == last_return[2], 'pointer not returned by observed pool route')
                    take = last_return[0]
                pointers[r[1]+0x734] = (r[0], take)
                last_return = None
            elif pc == load_pc and r[0] == 1:
                last_load = (r[1]+4*r[4], r[5], r[6])
            elif pc == shadow_pc and r[0] == 1:
                field = r[1]+4*r[4]
                require(last_load is not None and (last_load[0], last_load[2]) == (field, r[6]),
                        'missing immediate descriptor load')
                object_ = last_load[1]
                prior = pointers.get(field)
                if prior is not None:
                    require(prior[0] == object_, 'different staged W1 pointer')
                shadow[r[6]+4] = (r[5], field, object_, prior)
                last_load = None
        if not line.startswith(f'RP {turn["programmed"]} {offset:x} '):
            continue
        value, pc, *r = [int(field, 16) for field in line.split()[3:]]
        require(len(r) == 15 and pc == copy_pc and value == r[5] == turn['y'], 'wrong MMIO writer')
        row = turn['row'] % 4
        require((r[0], r[1], r[3], r[4], r[6]) == (1, row, 0x20100000 + offset,
                r[2] + 0x40*row, 9), 'wrong job or row')
        require(lines[i+1] == f'RS set {turn["programmed"]} {offset:x} 4 {value:x}', 'unpaired MMIO')
        prior = shadow.get(r[4]+4)
        require(prior is not None and prior[0] == value and prior[3] is not None,
                'no matching builder pointer and shadow store')
        _, field, object_, (_, take) = prior
        return {'turn': turn['turn'], 'row': turn['row'], 'set_ns': turn['programmed'], 'value': value,
                'mirror': r[4]+4, 'pointer_array_word': field, 'descriptor': object_, 'job': r[7],
                'pool_route': take}
    raise ValueError('missing selected MMIO store')


def replay(capture, baseline, *, require_pool_list=False):
    arm, owner = check(capture, require_reason=True)
    require(owner['host'] == 'PASS', 'host quit failed')
    old = fidelity.capture(baseline)
    require(all(arm[key] == old[key] for key in TRAJECTORY), 'observer changed trajectory')
    config, _, lines = fidelity.envelope(capture / 'replay', capture.with_suffix('.log'))
    index = 46 if config['build'] == 'C1.70' else 16
    sample = next(row for row in owner['published'] if row['sample'] == index)
    before = next(turn for turn in sample['matches'] if turn['ns'] == sample['writer'])
    after = sample['last_turn']
    require(before['wrote'] and after['wrote'] and before['row'] == after['row'] and
            after['turn'] == before['turn'] + 8, 'expected consecutive writes on that row')
    a, b = [publication(lines, config['build'], turn) for turn in (before, after)]
    require(a['value'] == sample['pair'][0] != b['value'] and a['mirror'] == b['mirror'] and
            a['job'] == b['job'] and a['pointer_array_word'] == b['pointer_array_word'] and
            a['descriptor'] + 0x18 == sample['descriptor'] and a['descriptor'] != b['descriptor'],
            'different row route or no distinct descriptor assignment')
    if require_pool_list:
        require(a['pool_route'] is not None and a['pool_route'] == b['pool_route'] and
                a['pool_route'][0] == 'pool+70', 'not two measured takes from the same +70 list')
    require(before['ns'] < sample['enqueue'] < b['set_ns'] < after['ns'] < sample['read'],
            'route change was not between input copy and AVC read')
    return {'build': config['build'], 'host': owner['host'], 'before': a, 'after': b,
            'sample': sample['sample'], 'generation': sample['generation'], 'codec_pair': sample['pair']}


def stock_control(build, image):
    """Counterfactual only: replace the supplied pointer, not guest scheduling."""
    from trace_mipu_wait import WaitTrace, word

    require(sha256(image).hexdigest() == MASTERS[build], 'unexpected master')
    copy, load, *_ = SITES[build]
    trace = WaitTrace(image, None)
    pointers, shadow, first, second = 0x20003000, 0x20004000, 0x20005000, 0x20006000
    values = (0x8e9cc000, 0x950fc000)
    for box, value in zip((first, second), values):
        trace.put(box+0x2c, 'I', value)
    trace.cpu.mem_map(0x20102000, 0x1000)
    target = 0x201023c4
    output = []
    for earlier, selected, expected in ((0, first, values[0]), (0, second, values[1]),
                                        (second, first, values[0])):
        trace.put(pointers, '4I', earlier, 0, 0, selected)
        trace.run(load-0x14, 1, pointers, 4, shadow)
        trace.run(copy-0x20, 0, 1, shadow)
        value = word(trace, target)
        require(value == expected, 'fourth row did not follow only its own pointer')
        output.append({'alternate_first': bool(earlier), 'alternate_fourth': selected == second, 'word': value})
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('--master', type=Path, help='add isolated stock instruction controls')
    parser.add_argument('--require-pool-list', action='store_true', help='require the observed +70 path')
    args = parser.parse_args()
    report = replay(args.capture, args.baseline, require_pool_list=args.require_pool_list)
    if args.master:
        report['stock_controls'] = stock_control(report['build'], args.master.read_bytes())
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
