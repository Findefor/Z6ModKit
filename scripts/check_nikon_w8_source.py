"""Join job-9 W8 list copies, shadow programming and selected IIP rows."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from check_nikon_cold import require
import check_nikon_fidelity as fidelity
from check_nikon_owner import check, turns
from run_w8_full_movie import MASTERS

# Runtime Thumb sites: pack entry/store, list-copy dispatch/callback, MMIO entry/store.
SITES = {
    'C1.70': (0x102bf788, 0x102bf7a6, 0x102ce544, 0x102cd759, 0x103bf8b4, 0x103bf8d4),
    'C1.62': (0x102bf3d4, 0x102bf3f2, 0x102ce190, 0x102cd3a5, 0x103beb18, 0x103beb38),
}
EG_LOAD = 0x10020000
ALLOCATOR_HASH = '4849028d3aadba65b433e3cc8caae48108d30bd35c6177c2deaa74290c760964'
ALLOCATOR_STORE = {'C1.70': 0x10118914, 'C1.62': 0x101188e0}
BATCH = {'C1.70': (0x10264cfc, 0x102bf070), 'C1.62': (0x10264bc0, 0x102becbc)}
PROBES = {'C1.70': ((41, False), (42, True)), 'C1.62': ((37, False), (38, True), (69, False), (70, True))}
TRAJECTORY = ('build', 'observer', 'inverse', 'initial', 'movie', 'jobs', 'writes', 'reads', 'nals', 'timeline')


def publication(lines, build, turn, *, require_allocator=False):
    _, shadow_pc, copy_pc, callback, _, mmio_pc = SITES[build]
    builder, publish = BATCH[build]
    row_offsets = range(0x2220, 0x2400, 0x40)
    offset = row_offsets[turn['row']]
    selected = (str(turn['w8_set']), f'{offset:x}')
    ns, addr = selected
    for prefix in (f'RP {ns} {addr} ', f'RS set {ns} {addr} '):
        require(sum(line.startswith(prefix) for line in lines) == 1, 'missing or duplicated selected MMIO store')
    batches, publishers, shadow, writes = {}, {}, {}, []
    for i, line in enumerate(lines):
        if line.startswith('RU error'):
            raise ValueError('producer register unavailable')
        if line.startswith('RU '):
            pc, *r = [int(field, 16) for field in line.split()[1:]]
            require(len(r) == 15, 'incomplete producer registers')
            if pc == builder:
                job = r[2]-4
                batches[job] = {}
                # A rebuild may overwrite staging, not shadow already captured.
                active = publishers.get(job)
                if active is not None:
                    active[1].clear()
            elif pc == copy_pc and r[2] == callback:
                copied = batches.get(r[8])
                if copied is not None:
                    copied[r[1]] = (r[0], r[4], i)
            elif pc == publish and r[0] == 9:
                job = r[3]
                publishers[job] = (int(bool(r[1])), batches.pop(job, {}))
                # The builder may start the next batch before these stores drain.
                shadow = {address: item for address, item in shadow.items() if item[0] != job}
            elif pc == shadow_pc and r[0] == 8:
                job = r[1]-0x18
                mirror = r[5]+0x20
                shadow.pop(mirror, None)
                active = publishers.get(job)
                if active is not None and 1 <= r[4] <= 4 and r[5] == r[3]+0x40*(r[4]-1):
                    bank, copies = active
                    staged = r[1] + (r[4]-1)*0x68
                    shadow[mirror] = (job, bank, r[6], staged, copies.pop(staged, None), i)
        elif line.startswith('RW '):
            core, pc, address, width = line.split()[1:]
            writes.append((i, int(core), int(pc, 16), int(address, 16), int(width)))
        if line.startswith('RS set '):
            _, _, ns, addr, size, val = line.split()
            if int(addr, 16) in row_offsets:
                require(size == '4' and i > 0 and
                        lines[i-1].split()[:4] == ['RP', ns, addr, f'{int(val, 16):08x}'],
                        'unpaired W8 row programming')
        if not line.startswith('RP '):
            continue
        _, ns, addr, word, instruction, *regs = line.split()
        if int(addr, 16) not in row_offsets:
            continue
        value, pc = int(word, 16), int(instruction, 16)
        r = [int(field, 16) for field in regs]
        if pc != mmio_pc and (ns, addr) != selected:
            continue
        require(len(r) == 15 and pc == mmio_pc and value == r[5], 'wrong W8 MMIO writer')
        prior = shadow.pop(r[4]+0x20, None)
        active = publishers.get(r[7])
        if active is not None and active[0] == (int(addr, 16)-0x2220)//0x100:
            active[1].pop(r[7]+0x18+0x68*r[1], None)
        if (ns, addr) != selected:
            continue
        row, bank = turn['row'] % 4, turn['row'] // 4
        require(value == turn['w8'] and (r[0], r[1], r[3], r[4], r[6]) ==
                (8, row, 0x20100000 + offset, r[2] + 0x40*row, 9), 'not the job-9 W8 row')
        require(i+1 < len(lines) and lines[i+1] == f'RS set {ns} {offset:x} 4 {value:x}', 'unpaired MMIO')
        require(prior is not None and prior[:3] == (r[7], bank, value) and prior[4] is not None,
                'no matching upstream copy and shadow store in this publication')
        _, _, _, staged, (original, pool, copied_at), stored_at = prior
        require(copied_at < stored_at < i, 'out-of-order publication')
        field = original + 0x2c
        prior_writes = [w for w in writes if w[0] < copied_at and w[3] < field + 4 and field < w[3] + w[4]]
        last_write = prior_writes[-1] if prior_writes else None
        allocator = None
        if require_allocator:
            require(last_write is not None, 'W8 descriptor word was not watched')
            j, core, writer, address, width = last_write
            require((core, writer, address, width) == (0, ALLOCATOR_STORE[build], field, 4),
                    'not the last full allocator store')
            tag, pc, *regs = lines[j-1].split()
            require((tag, pc) == ('RU', f'{writer:08x}') and len(regs) == 15, 'missing allocator value')
            allocation_regs = [int(reg, 16) for reg in regs]
            header = allocation_regs[4]
            require(header+4 == field and allocation_regs[0] == value and value & 1, 'different allocator word')
            allocator = {'pc': writer, 'lr': allocation_regs[14], 'header': header, 'return_pointer': header+8}

        return {'turn': turn['turn'], 'row': turn['row'], 'set_ns': turn['w8_set'], 'value': value,
                'mirror': r[4] + 0x20, 'job': r[7], 'staging_word': staged + 0x2c,
                'descriptor': original, 'descriptor_word': field, 'pool': pool,
                'cpu_overlaps_in_watch': len(prior_writes) if writes else None,
                'last_cpu_overlap': last_write[1:] if last_write else None, 'allocator': allocator,
                'wrote_W1': turn['wrote']}
    raise ValueError('missing selected MMIO store')


def replay(capture, baseline, *, require_allocator=False):
    require(capture.resolve() != baseline.resolve(), 'baseline is the same capture path')
    arm, owner = check(capture, require_reason=True)
    require(owner['host'] == 'PASS', 'host quit failed')
    old = fidelity.capture(baseline)
    require(arm['log_sha256'] != old['log_sha256'], 'baseline is the same capture log')
    require(all(arm[key] == old[key] for key in TRAJECTORY), 'observer changed trajectory')
    config, _, lines = fidelity.envelope(capture/'replay', capture.with_suffix('.log'))
    selection = turns([line.split() for line in lines if line.startswith('RS ')],
                      min(job['time'] for job in arm['jobs'].values()), arm['nals'][-1][0], arm['writes'])
    result = []
    for n, wrote in PROBES[config['build']]:
        row = selection[n-1]
        require(row['turn'] == n and row['wrote'] == wrote, 'different row outcome')
        result.append(publication(lines, config['build'], row, require_allocator=require_allocator and not wrote))
    return {'build': config['build'], 'host': owner['host'], 'rows': result}


def stock_control(build, image):
    """Change one supplied packed word, then suppress its publish flag in a separate arm."""
    from trace_mipu_wait import WaitTrace, word

    require(sha256(image).hexdigest() == MASTERS[build], 'unexpected master')
    start = ALLOCATOR_STORE[build] - EG_LOAD - 8
    signature = image[start:start+20]  # Five A32 instructions, never export the master bytes.
    require(sha256(signature).hexdigest() == ALLOCATOR_HASH and image.count(signature) == 1,
            'allocator signature does not uniquely match the build PC')
    pack, _, _, _, mmio, _ = SITES[build]
    trace = WaitTrace(image, None)
    job, shadow, bank1 = 0x20003000, 0x20004000, 0x20102220
    trace.cpu.mem_map(0x20102000, 0x1000)
    output = []
    for supplied, enabled in ((0xc2d06931, True), (0xedb82c00, True), (0xc2d06931, False)):
        trace.put(job + 0x2c, 'I', supplied)
        trace.put(bank1, 'I', 0x12345678)
        trace.run(pack, 8, job, 1, shadow)
        require(word(trace, shadow+0x20) == supplied and word(trace, shadow+0x120) == 1,
                'packed path did not publish the exact word')
        if not enabled:
            trace.put(shadow+0x120, 'I', 0)
        trace.run(mmio, 0, 0, shadow)
        observed = word(trace, bank1)
        require(observed == (supplied if enabled else 0x12345678), 'unexpected W8 MMIO word')
        output.append({'supplied': supplied, 'enabled': enabled, 'word': observed})
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('--master', type=Path, help='add isolated stock instruction controls')
    parser.add_argument('--require-allocator', action='store_true', help='require in-situ CPU watch plus allocator value')
    args = parser.parse_args()
    report = replay(args.capture, args.baseline, require_allocator=args.require_allocator)
    if args.master:
        report['stock_controls'] = stock_control(report['build'], args.master.read_bytes())
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
