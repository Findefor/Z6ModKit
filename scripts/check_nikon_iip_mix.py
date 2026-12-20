"""Audit the IIP source and AVC destination as two independent selections in one guest."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import numpy as np

from check_nikon_avc_inputs import ROW_COUNT, row_sources, verify_timers
from check_nikon_cold import require
import check_nikon_fidelity as fidelity
import check_nikon_late_rec as late
import check_nikon_lineage as lineage
import check_nikon_w8_transition as transition
from run_w8_full_movie import MASTERS

CONTROL_LOG = {
    ('C1.70', 'after_wide'): '0f864b1ec707c4236283d32c19622d37abba032383f50585cf4ab7595430ecfe',
    ('C1.62', 'after_wide'): '19180ea4059d6ebe7f868f9279ea57ac23c27ac02576775e2e54b86b7873295e',
    ('C1.70', 'simultaneous'): '5898e8bae30065aaf66e12d0081d07264b811747fc2973673c98172375bae206',
    ('C1.62', 'simultaneous'): '83c0169568ef880aa068f0a93a9d865497ae2caff912b27d0d3b40b357135a91',
}
MIXED = {
    ('C1.70', 'after_wide'): (16, 31, 76),
    ('C1.62', 'after_wide'): (16, 76),
    ('C1.70', 'simultaneous'): (31, 46),
    ('C1.62', 'simultaneous'): (46,),
}
OLDER = {
    ('C1.62', 'after_wide'): {31: (55, 144)},
    ('C1.62', 'simultaneous'): {1: (48, 56), 61: (108, 116)},
}
WIDTH, HEIGHT, PITCH = 2014, 1130, 3024
ROWS = HEIGHT * 3 // 2
IIP_MMIO_BASE = 0x20100000
# Only these paired late recording windows, not the other preview jobs.
SHADOW_BASE = {'C1.70': 0xC237815C, 'C1.62': 0xC23754DC}
PUBLISH_PC = {'C1.70': 0x103BF8D4, 'C1.62': 0x103BEB38}


def file_hash(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def check_publication(take, build):
    for win in (1, 8):
        source = take[f'W{win}']
        require(source is not None, 'missing relevant row store')
        regs = source['cpu']
        require(source['pc'] == PUBLISH_PC[build] and regs[0] == win
                and regs[1] == take['row'] % 4 and regs[2] == SHADOW_BASE[build]
                and regs[4] == regs[2]+0x40*regs[1]
                and regs[3] == IIP_MMIO_BASE+source['offset'] and regs[5] == source['value'],
                'unexpected row publisher or operands')


def chosen_row(takes, w, build):
    take = takes.get(w['time'])
    require(take and take['turn'] == w['bus']['turn'] and take['W8'] and take['W1']
            and take['W8']['value'] == int(w['bus']['base'], 16)
            and take['W1']['value'] == int(w['pair'][0], 16), 'unbound native row selection')
    check_publication(take, build)
    return take


def frequency(reads, base, size):
    delta = np.zeros(size+1, dtype=np.int32)
    offsets = reads['addr']-base
    np.add.at(delta, offsets, 1)
    np.add.at(delta, offsets+reads['size'], -1)
    return np.cumsum(delta, dtype=np.int32)[:-1]


def changed_support(prior, reads, base, pitch):
    """Describe the disproven last observer, not the writer that changed its bytes."""
    size = pitch*ROWS
    selected = reads[(reads['kind'] & lineage.CHANGED) != 0]
    if not len(selected):
        return None
    freq = frequency(selected, base, size)
    points = np.flatnonzero(freq)
    tags = lineage.last_rows(prior, base, size)[points]
    require(np.all(tags >= 0), 'changed without a prior store')
    labels = Counter()
    for i, count in zip(*np.unique(tags, return_counts=True)):
        event = prior[i]
        # Count repeated reads and report distinct byte sites separately.
        labels[int(event['kind'])-lineage.STORE, int(event['dev']), int(event['turn']),
               int(event['ns'])] += int(count)
    # Plane-specific unique and total rates are independent of prior writer identity.
    return dict(last_observed_unique=[[*key, n] for key, n in labels.most_common()],
                planes=[dict(unique=int(np.count_nonzero(part)), reads=int(part.sum()))
                        for part in (freq[:pitch*HEIGHT], freq[pitch*HEIGHT:])])


def unmarked_spans(prior, writers):
    """Partition actual zero-tag store intervals; do not infer an FE or a call from a clock."""
    events = prior[(prior['kind'] >= lineage.STORE) & (prior['dev'] == 0) & (prior['turn'] == 0)]
    spans = []
    for w in writers:
        if w['develop'] or w['turn'] or not w['window'].startswith('W'):
            continue
        win = int(w['window'][1:])
        subset = events[(events['kind'] == lineage.STORE+win) & (events['ns'] == w['time_ns'])]
        require(len(subset), 'no unmarked store intervals')
        # A discontinuity can be another plane, invocation, or just a gap in
        # stores. These are byte runs, not independent band or buffer objects.
        split = np.flatnonzero(subset['addr'][1:] != subset['addr'][:-1]+subset['size'][:-1])+1
        spans.append(dict(window=w['window'], time_ns=w['time_ns'], reads=w['reads'], intervals=[
            [hex(int(run['addr'][0])), hex(int(run['addr'][-1]+run['size'][-1])), len(run)]
            for run in np.split(subset, split)]))
    return spans


def substituted_ring(prior, reads, base, candidate, dev, pitch):
    """Move only observed read offsets; this is a store-coverage control, not a guest replay."""
    translated = reads.copy()
    translated['addr'] = reads['addr']-base+candidate
    translated['kind'] &= np.uint32(~lineage.CHANGED & 0xFFFFFFFF)
    return lineage.census(prior, translated, candidate, dev, pitch)['buckets']


def switch(writes, read, timer, takes, build):
    w = writes[read['writer']]
    latest = writes[read['write_index']]
    if w is latest:
        return None
    a, b = [v['bus']['turn'] for v in (w, latest)]
    require(w['pair'] == read['pair'] and w['pair'] != latest['pair']
            and w['status'] == 'matched_scope' and w['time'] < latest['time'] < read['time'],
            'not an older complete W1')
    require(timer.get(w['time']) == a and timer.get(latest['time']) == b,
            'unbound IIP counter')
    last_tick = max(ns for ns in timer if latest['time'] <= ns <= read['time'])
    target = takes.get(last_tick) if takes else None
    missed = last_tick != latest['time']
    if takes and missed:
        require(target and target['turn'] == timer[last_tick], 'failed turn not traced')
        check_publication(target, build)
        invalid = target['W8']['value']
        require(target['W1']['value'] == int(read['pair'][0], 16)
                and (invalid < 0x80000000 or invalid % 128), 'different failed W1 target or valid W8')
    if b-a == ROW_COUNT:
        require(not missed and w['bus']['base'] == latest['bus']['base']
                and len(read['programmed']) == 2
                and max(ns for ns, _ in read['programmed']) < latest['time'],
                'different eight-row mechanism')
    return dict(FE=[w['raw_candidate'], latest['raw_candidate']], turn=[a, b],
                rows=[(t-1) % ROW_COUNT for t in (a, b)], same_row=(b-a) % ROW_COUNT == 0,
                same_w8=w['bus']['base'] == latest['bus']['base'], age_ns=read['age_ns'],
                avc_programmed=read['programmed'],
                pairs=[w['pair'], latest['pair']], last_tick_turn=timer[last_tick],
                last_tick_ns=last_tick, last_tick_wrote=not missed,
                latest_successful_row=chosen_row(takes, latest, build) if takes else None,
                last_tick_row=target)


def check_t145_witness(old):
    require(old and old['last_tick_turn'] == 145 and not old['last_tick_wrote']
            and old['last_tick_row'] is not None, 'missing T145 refresh witness')
    word = old['last_tick_row']['W8']['value']
    # ev_window takes a uint32_t slot, with a special stream-page path
    # before the DRAM lower bound and alignment checks.
    require(0x80000000 <= word < 0x100000000 and (word & 0xFFF00000) != 0x80000000
            and word % 128 != 0 and word == 0xC2D201B9,
            'expected T145 W8 0xC2D201B9 in model DRAM and misaligned to 128 bytes')


def analyze(capture, master, control=None, reference=None, observer_hash=None):
    log = capture.with_suffix('.log')
    config, folder, lines = fidelity.envelope(capture/'replay', log)
    key = config['build'], config['schedule']
    digest = file_hash(log)
    require(file_hash(master) == MASTERS[key[0]], 'wrong supplied master')
    require(key in MIXED and config['end_at'] == 48 and config['bars'] == '1'
            and dict(config['settings'])[0x126d] == 0, 'wrong late experiment')
    if control:
        # Both supported masters use LDR.W r5,[r4,r0,LSL #2]; STR r5,[r3].
        base = 0x10020000
        start = PUBLISH_PC[key[0]]-base-4
        with master.open('rb') as image:
            image.seek(start)
            require(image.read(6) == bytes.fromhex('54f820501d60'), 'changed row publisher bytes')
        ctrl_log = control.with_suffix('.log')
        ctrl_digest = file_hash(ctrl_log)
        require(capture.resolve() != control.resolve() and digest != ctrl_digest
                and ctrl_digest == CONTROL_LOG[key] and config['binary'] != late.ROW_ELF
                and config['binary'] == observer_hash == late.INPUT_ELF,
                'wrong, identical or unpinned observer/control')
        require(late.compare(config, lines, control, master, folder) == ctrl_digest,
                'different control')
        verify_timers(lines)
        takes = row_sources(lines)
    else:
        require(digest == CONTROL_LOG[key] and config['binary'] == late.ROW_ELF,
                'wrong pinned #78 capture')
        takes = None
    state = transition.capture(capture, master, lane_elf=config['binary'])
    require(state['host'] == 'PASS' and state['movie'], 'incomplete input or recording')
    if reference:
        require(control is None and reference['log_sha256'] == digest
                and reference['build'] == key[0] and reference['schedule'] == key[1],
                'foreign lineage report')
    seals = [(int(d), int(n), sha) for _, _, d, n, sha in
             (s.split() for s in lines if s.startswith('JR seal '))]
    data = lineage.sealed(capture, seals)
    completed = lineage.producer_calls(lines)
    jobs, writes, reads, nals = fidelity.traffic(lines, False, unbound=[], long_session=True)
    passes = {w['develop']: w for w in writes}
    timer = {int(r[1]): int(r[3])+1 for r in (s.split() for s in lines if ' iip ' in s and s.startswith('TP '))}
    movie, = folder.glob('*.MOV')
    samples = fidelity.publication(fidelity.inspect_movie(movie)['video']['samples'], movie.read_bytes(), reads, nals)
    idrs = [s['sample'] for s in samples if s['kind'] != 'P_SKIP']
    require(idrs == [1, 16, 31, 46, 61, 76], 'different IDR schedule')
    evidence, hashes, mixed, older, layout = [], {}, [], {}, set()
    for sample in idrs:
        read = reads[sample-1]
        w = writes[read['writer']]
        dev, bus = w['develop'], w['bus']
        job = jobs[dev]
        require(job['pitch'] == PITCH and timer.get(w['time']) == bus['turn'], 'wrong pitch or unbound turn')
        plane_data = (capture/f'w1-{dev}.bin').read_bytes()
        n = 1920*1080
        require(len(plane_data) == n*3//2 and
                [fidelity.digest(plane_data[:n]), fidelity.digest(plane_data[n:])] == w['planes'],
                'wrong W1 contents')
        hashes[sample] = fidelity.digest(plane_data)
        row = dict(sample=sample, develop=dev, iip_turn=bus['turn'], w8_base=bus['base'],
                   pitch=PITCH, bytes=bus['bytes'], w1_ns=w['time'], generation=read['generation'],
                   stores=job['stores'])
        proof = lineage.observe(data, row, lines, None, completed, jobs, passes)
        if reference:
            matched, = (r for r in reference['evidence'] if r['sample'] == sample and r['published'])
            require(all(matched[k] == v for k, v in (row | proof).items()) and matched['nv12'] == hashes[sample],
                    'lineage report differs')
        start, end = proof['read_events']
        prior, batch = data[:start], data[start:end+1]
        base = int(bus['base'], 16)
        grid = frequency(batch, base, PITCH*ROWS).reshape(ROWS, PITCH)
        require(not np.any(grid[:, WIDTH:]), 'reads of row padding')
        grid_sha = hashlib.sha256(grid.astype('<i4', copy=False)).hexdigest()
        layout.add(grid_sha)
        result = dict(sample=sample, FE=job['raw'], generation=read['generation'], turn=bus['turn'],
                      w8=bus['base'], reader=proof['reader'], bucket=proof['buckets'],
                      read_layout_sha256=grid_sha)
        if takes:
            result['take'] = chosen_row(takes, w, key[0])
        old = switch(writes, read, timer, takes, key[0])
        if takes is not None and key == ('C1.62', 'after_wide') and sample == 31:
            check_t145_witness(old)
        if old:
            older[sample] = tuple(old['FE'])
            old['pre_start'] = w['time'] < state['start']['time_ns']
            require(old['pre_start'] == (key[1] == 'after_wide'), 'different START/old W1 ordering')
            result['older_w1'] = old
        if read['generation'] is None:
            mixed.append(sample)
            candidates = [int(s['y'], 16) for s in job['stores']]
            require(len(set(candidates)) == 2 and base not in candidates and not any(proof['buckets'][:2]),
                    'mixed input includes current or stale MIPU')
            require(all(int(s['c'], 16) == int(s['y'], 16)+PITCH*HEIGHT for s in job['stores']),
                    'noncontiguous control planes')
            span = (ROWS-1)*PITCH+WIDTH
            require(all(base+span <= a or a+span <= base for a in candidates),
                    'mixed read span overlaps a current ring')
            results = [substituted_ring(prior, batch, base, addr, dev, PITCH) for addr in candidates]
            read_bytes = sum(row['bytes'][:7])
            require(all(counts == [read_bytes]+[0]*6 for counts in results),
                    'ring substitution does not cover the reads')
            shifted = substituted_ring(prior, batch, base, candidates[0]+128, dev, PITCH)
            require(shifted[0] < read_bytes, 'shifted ring incorrectly covers all reads')
            result.update(current_rings=[hex(addr) for addr in candidates], ring_control=results,
                          shifted_ring_control=shifted,
                          changed=changed_support(prior, batch, base, PITCH), writers=proof['writers'],
                          unmarked=unmarked_spans(prior, proof['writers']))
            if takes:
                taken = result['take']
                require(set(candidates) <= set(taken['peers']) and
                        taken['latest_w8']['value'] in candidates, 'current rings not in the programmed peers')
        evidence.append(result)
    require(tuple(mixed) == MIXED[key] and older == OLDER.get(key, {}), 'different mixed or stale pattern')
    require(len(layout) == 1, 'positive and mixed read layouts differ')
    return dict(build=key[0], schedule=key[1], host='PASS', log_sha256=digest, binary=config['binary'],
                master_sha256=MASTERS[key[0]], decoded=lineage.decoded(movie, samples, hashes),
                extended=takes is not None, read_layouts=len(layout), evidence=evidence)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture', type=Path)
    cli.add_argument('--master', type=Path, required=True)
    cli.add_argument('--reference', type=Path)
    cli.add_argument('--control', type=Path, help='independent original #78 capture, not a source of proofs')
    cli.add_argument('--observer-elf', type=Path, help='exact extended observer ELF used by the launcher')
    cli.add_argument('--observer-sha256', help='hash from the extended launch if the ELF remains in the guest volume')
    args = cli.parse_args()
    require(not (args.observer_elf and args.observer_sha256), 'supply only one observer pin')
    print(json.dumps(analyze(args.capture, args.master, args.control,
                             json.loads(args.reference.read_bytes()) if args.reference else None,
                             file_hash(args.observer_elf) if args.observer_elf else args.observer_sha256),
                     indent=2))
