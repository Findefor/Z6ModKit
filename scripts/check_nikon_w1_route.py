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
BATCH = {'C1.70': (0x10264cfc, 0x102bf070), 'C1.62': (0x10264bc0, 0x102becbc)}
TRAJECTORY = ('build', 'observer', 'inverse', 'initial', 'movie', 'jobs', 'writes', 'reads', 'nals', 'timeline')


def publication(lines, build, turn, *, include_pop_index=False):
    """Use the MMIO store at the selected row's last programming time."""
    copy_pc, load_pc, shadow_pc, builder, replenish, queued, returned = SITES[build]
    row_offsets = range(0x2204, 0x2400, 0x40)
    offset = row_offsets[turn['row']]
    selected = (str(turn['programmed']), f'{offset:x}')
    ns, addr = selected
    for prefix in (f'RP {ns} {addr} ', f'RS set {ns} {addr} '):
        require(sum(line.startswith(prefix) for line in lines) == 1, 'missing or duplicated selected MMIO store')
    begin, publish = BATCH[build]
    batches, publishers = {}, {}
    routes, returns, loads, shadow = {}, {}, {}, {}
    for i, line in enumerate(lines):
        if line.startswith('RU error'):
            raise ValueError('producer register unavailable')
        if line.startswith('RU '):
            pc, *r = [int(field, 16) for field in line.split()[1:]]
            require(len(r) == 15, 'incomplete producer registers')
            if pc == begin:
                job = r[2]-4
                batches[job] = {}
                # A rebuild may overwrite staging, not shadow already captured.
                active = publishers.get(job)
                if active is not None:
                    active[1].clear()
                returns.pop(r[13]-0x18, None)
                routes.pop(r[13]-0x28, None)
            elif pc in (queued, replenish):
                route = ('pool+70', r[0]-0x70, i) if pc == queued else ('replenish', r[1], None)
                routes[r[13]] = route
                returns.pop(r[13]+0x10, None)
            elif pc == returned:
                # The pool helper saved four registers, including LR.
                returns[r[13]+0x10] = (routes.pop(r[13], None), r[5], r[4])
            elif pc == builder:
                pointers = batches.get(r[5]-4)
                prior = returns.pop(r[13], None)
                if pointers is not None:
                    field = r[1]+0x734
                    take = prior[0] if prior is not None else None
                    pointers[field] = (r[0], take) if take and prior[1:] == (r[0], take[1]) else None
            elif pc == publish and r[0] == 9:
                job = r[3]
                publishers[job] = (int(bool(r[1])), batches.pop(job, {}))
                loads = {key: item for key, item in loads.items() if key[0] != job}
                shadow = {address: item for address, item in shadow.items() if item[0] != job}
            elif pc in (load_pc, shadow_pc) and r[0] == 1:
                job = r[1]-0x738
                field, address = r[1]+4*r[4], r[6]+4
                key = job, field, address
                active = publishers.get(job)
                if pc == load_pc:
                    loads.pop(key, None)
                    if active is not None and 0 <= r[4] < 4 and r[6] == r[3]+0x40*r[4]:
                        bank, pointers = active
                        prior = pointers.pop(field, None)
                        if prior is not None and prior[0] == r[5]:
                            loads[key] = (bank, prior[0], prior[1], r[13])
                else:
                    shadow.pop(address, None)
                    loaded = loads.pop(key, None)
                    if loaded is not None and loaded[3] == r[13]:
                        bank, object_, take, _ = loaded
                        shadow[address] = (job, bank, r[5], field, object_, take)
        if line.startswith('RS set '):
            _, _, ns, addr, size, val = line.split()
            if int(addr, 16) in row_offsets:
                require(size == '4' and i > 0 and
                        lines[i-1].split()[:4] == ['RP', ns, addr, f'{int(val, 16):08x}'],
                        'unpaired W1 row programming')
        if not line.startswith('RP '):
            continue
        _, ns, addr, word, instruction, *regs = line.split()
        if int(addr, 16) not in row_offsets:
            continue
        value, pc = int(word, 16), int(instruction, 16)
        r = [int(field, 16) for field in regs]
        if pc != copy_pc and (ns, addr) != selected:
            continue
        require(len(r) == 15 and pc == copy_pc and value == r[5], 'wrong MMIO writer')
        prior = shadow.pop(r[4]+4, None)
        active = publishers.get(r[7])
        if active is not None and active[0] == (int(addr, 16)-0x2204)//0x100:
            field = r[7]+0x738+4*r[1]
            active[1].pop(field, None)
            loads.pop((r[7], field, r[4]+4), None)
        if (ns, addr) != selected:
            continue
        row, bank = turn['row'] % 4, turn['row'] // 4
        require(value == turn['y'] and (r[0], r[1], r[3], r[4], r[6]) ==
                (1, row, 0x20100000 + offset, r[2] + 0x40*row, 9), 'wrong job or row')
        require(i+1 < len(lines) and lines[i+1] == f'RS set {ns} {offset:x} 4 {value:x}', 'unpaired MMIO')
        require(prior is not None and prior[:3] == (r[7], bank, value),
                'no matching builder pointer and shadow store in this publication')
        _, _, _, field, object_, take = prior
        result = {'turn': turn['turn'], 'row': turn['row'], 'set_ns': turn['programmed'], 'value': value,
                'mirror': r[4]+4, 'pointer_array_word': field, 'descriptor': object_, 'job': r[7],
                'pool_route': take[:2]}
        if include_pop_index:
            result['pop_index'] = take[2]
        return result
    raise ValueError('missing selected MMIO store')


def replay(capture, baseline, *, require_pool_list=False, include_pop_index=False):
    require(capture.resolve() != baseline.resolve(), 'baseline is the same capture path')
    arm, owner = check(capture, require_reason=True)
    require(owner['host'] == 'PASS', 'host quit failed')
    old = fidelity.capture(baseline)
    require(arm['log_sha256'] != old['log_sha256'], 'baseline is the same capture log')
    require(all(arm[key] == old[key] for key in TRAJECTORY), 'observer changed trajectory')
    config, _, lines = fidelity.envelope(capture / 'replay', capture.with_suffix('.log'))
    index = 46 if config['build'] == 'C1.70' else 16
    sample = next(row for row in owner['published'] if row['sample'] == index)
    before = next(turn for turn in sample['matches'] if turn['ns'] == sample['writer'])
    after = sample['last_turn']
    require(before['wrote'] and after['wrote'] and before['row'] == after['row'] and
            after['turn'] == before['turn'] + 8, 'expected consecutive writes on that row')
    a, b = [publication(lines, config['build'], turn, include_pop_index=include_pop_index)
            for turn in (before, after)]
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
