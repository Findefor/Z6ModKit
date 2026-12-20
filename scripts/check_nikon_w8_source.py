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
    offset = 0x2220 + 0x40 * turn['row']
    copied, shadow, writes = {}, {}, []
    for i, line in enumerate(lines):
        if line.startswith('RU error'):
            raise ValueError('producer register unavailable')
        if line.startswith(f'RU {builder:08x} '):
            copied.clear()
        elif line.startswith(f'RU {publish:08x} '):
            shadow.clear()
        elif line.startswith(f'RU {copy_pc:08x} '):
            r = [int(field, 16) for field in line.split()[2:]]
            require(len(r) == 15, 'incomplete descriptor copy')
            if r[2] == callback:
                copied[r[1]] = (r[0], r[4], i)
        elif line.startswith(f'RU {shadow_pc:08x} '):
            r = [int(field, 16) for field in line.split()[2:]]
            require(len(r) == 15 and r[4] >= 1, 'incomplete packed W8 store')
            if r[0] == 8:
                staged = r[1] + (r[4] - 1) * 0x68
                shadow[r[5] + 0x20] = (r[6], staged, copied.get(staged), i)
        elif line.startswith('RW '):
            core, pc, address, width = line.split()[1:]
            writes.append((i, int(core), int(pc, 16), int(address, 16), int(width)))
        if not line.startswith(f'RP {turn["w8_set"]} {offset:x} '):
            continue
        value, pc, *r = [int(field, 16) for field in line.split()[3:]]
        require(len(r) == 15 and pc == mmio_pc and value == r[5] == turn['w8'], 'wrong W8 MMIO writer')
        row = turn['row'] % 4
        require((r[0], r[1], r[3], r[4], r[6]) == (8, row, 0x20100000 + offset, r[2] + 0x40*row, 9),
                'not the job-9 W8 row')
        require(lines[i+1] == f'RS set {turn["w8_set"]} {offset:x} 4 {value:x}', 'unpaired MMIO')
        prior = shadow.get(r[4] + 0x20)
        require(prior is not None and prior[0] == value and prior[2] is not None,
                'no matching upstream copy and shadow store')
        _, staged, (original, pool, copied_at), stored_at = prior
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
    arm, owner = check(capture, require_reason=True)
    require(owner['host'] == 'PASS', 'host quit failed')
    old = fidelity.capture(baseline)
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
