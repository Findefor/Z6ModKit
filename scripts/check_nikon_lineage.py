"""Join one late REC guest's sealed bus transactions, developer replays and decoded pictures."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np

from check_nikon_cold import require
import check_nikon_fidelity as fidelity
import check_nikon_late_rec as late

STORE, SEAL, CHANGED = 1 << 31, 1 << 30, 1 << 16
EVENT = np.dtype([('ns', '<u8'), ('addr', '<u8'), ('size', '<u4'), ('kind', '<u4'),
                  ('dev', '<u4'), ('turn', '<u4')])
SPAN = 6 << 20
ROW_DEV = {50, 58, 73, 88, 103, 110, 118, 133, 148, 163, 178, 193}


def sealed(directory, seals):
    """Use only the cumulative prefix named by this log, never a PID or an unsealed tail."""
    require(seals and len({d for d, _, _ in seals}) == len(seals), 'missing or repeated seal')
    end = seals[-1][1]
    counts = [s[1] for s in seals]
    require(all(a < b for a, b in zip([0]+counts, counts)), 'unordered seal counts')
    matches = []
    for path in directory.glob('rows-*.bin'):
        if path.stat().st_size < end * EVENT.itemsize:
            continue
        data = np.memmap(path, dtype=EVENT, mode='r', shape=(end,))
        digest = hashlib.sha256()
        prev = 0
        for dev, count, expected in seals:
            digest.update(data[prev:count])
            if digest.hexdigest() != expected:
                break
            entry = data[count-1]
            require(entry['kind'] == SEAL and entry['dev'] == dev and entry['size'] == 1, 'wrong seal')
            prev = count
        else:
            matches.append(data)
    require(len(matches) == 1, 'missing, ambiguous or changed journal')
    data, = matches
    require(np.array_equal(np.flatnonzero(data['kind'] == SEAL)+1, [n for _, n, _ in seals]),
            'unreported seals')
    require(np.all(data['size'] > 0) and np.all(data['addr'] < 1 << 32)
            and np.all(data['addr']+data['size'] <= 1 << 32)
            and np.all(data['ns'][1:] >= data['ns'][:-1]), 'invalid range or time')
    return data


def last_rows(prior, base, size):
    """Vector form of safety-w3-last-read's half-open LastWrites, indexed by bus byte."""
    addr = prior['addr']
    hits = np.flatnonzero((prior['kind'] >= STORE) & (addr < base+size) &
                          (addr+prior['size'] > base))
    # Only an exactly identical interval can eliminate a whole earlier event here.
    latest = dict(zip(zip(addr[hits].tolist(), prior['size'][hits].tolist()), hits.tolist()))
    owner = np.full(size, -1, dtype=np.int32)
    for index in sorted(latest.values()):
        start = int(addr[index])-base
        owner[max(start, 0):min(size, start+int(prior['size'][index]))] = index
    return owner


def census(prior, reads, base, dev, pitch, *, ledger=None):
    """Repeated reads count repeatedly. Changed values lose attribution, even with a tag."""
    size = pitch*1695
    require(0 < size <= SPAN and base+size <= 1 << 32 and
            np.all(reads['addr'] >= base) and np.all(reads['addr']+reads['size'] <= base+size)
            and np.all((reads['addr']-base) % pitch+reads['size'] <= 2014),
            'out of plane read')
    owner = last_rows(prior, base, size)
    buckets = [0]*7
    sources = Counter()
    # Keep one ID per writer invocation, not merely per recycled address.
    keys = [(-1, 0, 0, 0)]
    index = {keys[0]: 0}
    groups = np.zeros(len(prior)+1, dtype=np.int32)
    for i in np.unique(owner):
        if i < 0:
            continue
        e = prior[i]
        key = (int(e['kind'])-STORE, int(e['dev']), int(e['turn']), int(e['ns']))
        if key not in index:
            index[key] = len(keys)
            keys.append(key)
        groups[i+1] = index[key]
    labels = groups[owner+1]
    rows = [dict() for _ in range(1695)]
    for changed in (False, True):
        sample = reads[((reads['kind'] & CHANGED) != 0) == changed]
        if not len(sample):
            continue
        freq = np.zeros(size+1, dtype=np.int32)
        offsets = sample['addr']-base
        np.add.at(freq, offsets, 1)
        np.add.at(freq, offsets+sample['size'], -1)
        np.cumsum(freq, out=freq)
        # One (row, writer) count, even for non-contiguous pieces in a row.
        which = np.flatnonzero(freq[:-1])
        ids = (which//pitch)*len(keys) + labels[which]
        counts = np.bincount(ids, weights=freq[which], minlength=1695*len(keys)).reshape(1695, -1)
        for k, count in enumerate(counts.sum(axis=0)):
            if not count:
                continue
            tag, writer, turn, ns = keys[k]
            bucket = (6 if changed else 5 if tag < 0 else 0 if tag == dev+128 else
                      1 if tag >= 128 else 2 if tag == 3 else 3 if tag == 4 else 4)
            buckets[bucket] += int(count)
            kind = ('changed' if changed else 'unseen' if tag < 0 else 'MIPU' if tag >= 128
                    else 'W%d' % tag)
            label = (kind, writer, turn, ns)
            sources[label] += int(count)
            for row in np.flatnonzero(counts[:, k]):
                rows[row][label] = rows[row].get(label, 0)+int(counts[row, k])
    require(all(rows), 'incomplete Y/C footprint')
    for num, row in enumerate(rows):
        if ledger is not None:
            ledger.append([dev, num, [[*key, n] for key, n in sorted(row.items())]])
    return dict(buckets=buckets, mixed_rows=sum(len(row) > 1 for row in rows),
                writers=[dict(window=w, develop=g, turn=t, time_ns=ns, reads=n)
                         for (w, g, t, ns), n in sources.most_common()])


def producer_calls(lines):
    """A pre-run path alone cannot distinguish a cache hit from an output."""
    completed = {}
    for line in lines:
        if not line.startswith('JR run '):
            continue
        _, _, dev, turn, win, y, rc, stream, path = line.split()
        key = int(dev), int(turn), int(win)
        require(key not in completed, 'ambiguous IIP result')
        completed[key] = (int(y, 16), int(rc), int(stream), path)
    return completed


def bind_output(prior, writer, call, job, deadline):
    """A completed window must describe the very same journaled producer."""
    y, rc, _, path = call
    win = int(writer['window'][1:])
    group = prior[(prior['kind'] == STORE+win) & (prior['dev'] == writer['develop'])
                  & (prior['turn'] == writer['turn'])]
    require(rc == 0 and len(group) and group[0]['addr'] == y
            and np.all(group['ns'] == writer['time_ns'])
            and job['time'] <= writer['time_ns'] <= deadline,
            'different prior output')
    writer.update(destination=hex(y), path=path, pass_candidate=job['raw'])


def upstream_pass(writer, w1, w3):
    """Context of a prior output, not a byte-to-RAW inversion or an extra confirmed IDR."""
    bus = w1['bus']
    require((w1['develop'], bus['turn'], w1['time'], w1['raw_candidate']) ==
            (writer['develop'], writer['turn'], writer['time_ns'], writer['pass_candidate'])
            and bus['cached'] and w3[1:3] == (0, 0) and w3[3].endswith('w8')
            and '2d<' in w3[3] and bus['consumers'][3] >= sum(bus['bytes'][:7]) > 0,
            'different or unobserved prior IIP evaluation')
    writer.update(pass_scope=w1['status'], pass_w8=bus['base'], pass_marker=w1['marker'])


def observe(data, row, lines, ledger, completed, jobs, passes):
    dev, turn, base = row['develop'], row['iip_turn'], int(row['w8_base'], 16)
    match = data['dev'] == dev
    idx = np.flatnonzero(match & (data['kind'] < SEAL))
    require(len(idx) and idx[-1]-idx[0]+1 == len(idx), 'absent or interrupted read batch')
    stop, = np.flatnonzero(match & (data['kind'] == SEAL))
    require(idx[-1] < stop and data['addr'][stop] == base, 'wrong base or read after seal')
    batch = data[idx[0]:stop+1]
    require(np.all(batch['ns'] == row['w1_ns']) and np.all(batch['turn'] == turn)
            and np.all(batch['dev'] == dev), 'different IIP turn')
    reads = batch[:len(idx)]
    windows = set(map(int, np.unique(reads['kind'] & np.uint32(~CHANGED & 0xffffffff))))
    require(windows in ({1}, {3}), 'unclassified reader')
    window, = windows
    bus, = [s.split() for s in lines if s.startswith('BY mem %d %d ' % (turn, dev))]
    call = completed.get((dev, turn, 3))
    post = batch[len(idx):-1]
    if window == 3:
        require(call and call[1:3] == (0, 0) and '2d<' in call[3] and call[3].endswith('w8')
                and bus[-1].endswith('2d*') and len(post) and np.all(post['kind'] == STORE+3)
                and post[0]['addr'] == call[0], 'missing shared IIP result')
    else:
        require(not len(post) and not call and bus[-1].endswith('w8'), 'not direct W1')
    proof = census(data[:idx[0]], reads, base, dev, row['pitch'], ledger=ledger)
    require(proof['buckets'] == row['bytes'][:7] and not row['bytes'][8]
            and int(reads['size'].sum())+row['bytes'][7] == sum(map(int, bus[14:19])),
            'row totals disagree with independent online tags')
    for writer in proof['writers']:
        g, t, win = writer['develop'], writer['turn'], writer['window']
        if not g or not win.startswith('W'):
            continue
        bind_output(data[:idx[0]], writer, completed[g, t, int(win[1:])], jobs[g], row['w1_ns'])
        upstream_pass(writer, passes[g], completed[g, t, 3])
    if row['generation'] is not None:
        require(len(proof['writers']) == 1 and proof['writers'][0]['develop'] == dev
                and proof['writers'][0]['window'] == 'MIPU', 'not a unique current developer')
        store, = [s for s in row['stores'] if int(s['y'], 16) == base]
        selected = data[:idx[0]]
        current = selected[(selected['kind'] == STORE+128+dev) & (selected['addr'] >= base)
                           & (selected['addr'] < base+1695*row['pitch'])]
        require(len(current) == 1695 and np.all(current['dev'] == dev)
                and np.all(current['ns'] == store['time']) and np.all(current['size'] == 2014)
                and np.array_equal(np.sort(current['addr']), base+np.arange(1695)*row['pitch']),
                'incomplete developer plane')
    return dict(reader=window, cached_2d=window == 3, read_count=len(idx),
                read_events=[int(idx[0]), int(idx[-1])], **proof)


def decoded(path, samples, hashes, *, depth=8):
    layout, size = {8: ('nv12', 3110400), 10: ('yuv420p10le', 6220800)}[depth]
    # Include the coded but edit-hidden first picture; never manufacture host duplicates.
    text = subprocess.check_output(['ffmpeg', '-v', 'error', '-xerror', '-ignore_editlist', '1',
                                    '-i', str(path), '-map', '0:v:0', '-vsync', '0', '-pix_fmt', layout,
                                    '-f', 'framehash', '-hash', 'sha256', '-'], text=True)
    records = [line.split(',') for line in text.splitlines() if not line.startswith('#')]
    require(len(records) == len(samples), 'decoder count')
    for fields, sample in zip(records, samples):
        require(int(fields[-2]) == size and fields[-1].strip() == hashes[sample['source_read']],
                'decoded picture differs from AVC input')
    return len(records)


def join(directory, report, *, rows=False):
    require(report['binary'] in (late.ROW_ELF, late.INPUT_ELF) and report['host'] == 'PASS'
            and report['stage'] == 'closed' and report['outcome'] == 'retained_3024'
            and report['schedule'] in ('after_wide', 'simultaneous') and report['depth'] == 10
            and report['independent_ring_jobs'] == 80 and report['control_sha256'] != report['log_sha256'],
            'not a paired 35/38 late REC')
    log = directory.with_suffix('.log')
    require(fidelity.digest(log.read_bytes()) == report['log_sha256'], 'different guest')
    _, folder, lines = fidelity.envelope(directory/'replay', log)
    seals = [(int(d), int(n), digest) for _, _, d, n, digest in
             (s.split() for s in lines if s.startswith('JR seal '))]
    data = sealed(directory, seals)
    completed = producer_calls(lines)
    jobs, writes, reads, _ = fidelity.traffic(lines, False, unbound=[], long_session=True)
    passes = {w['develop']: w for w in writes}
    require({d for d, _, _ in seals} == {w['develop'] for w in writes if w['develop'] in ROW_DEV},
            'different W1 coverage')
    published = [r for r in report['evidence'] if r['published']]
    require([r['sample'] for r in published] == [1, 16, 31, 46, 61, 76], 'IDR coverage')
    hashes = {}
    ledger = [] if rows else None
    for row in published:
        dev, sample = row['develop'], row['sample']
        read = reads[sample-1]
        job = jobs[dev]
        require(writes[read['writer']]['develop'] == dev and
                (job['raw'], dev) in {(r['raw'], r['develop']) for r in report['developer']},
                'missing candidate replay')
        hashes[sample] = fidelity.digest((directory/('w1-%d.bin' % dev)).read_bytes())
        row.update(observe(data, row, lines, ledger, completed, jobs, passes),
                   hashes=job['hashes'], registers=job['registers'],
                   nv12=hashes[sample], latest_raw=read['latest_raw'],
                   latest_w1_selected=read['writer'] == read['write_index'],
                   pre_start_writer=row['w1_ns'] < report['edges_ns']['accepted'])
    movie, = folder.glob('*.MOV')
    report.update(decoded=decoded(movie, report['samples'], hashes), seals=seals,
                  p_skip=sum(s['kind'] == 'P_SKIP' for s in report['samples']))
    if rows:
        report['row_ledger'] = ledger
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture', type=Path)
    for arg in ('baseline', 'master', 'developer'):
        cli.add_argument('--'+arg, type=Path, required=True)
    cli.add_argument('--rows', action='store_true', help='include private per-row writer and read counts')
    args = cli.parse_args()
    arm = late.capture(args.capture, args.master, args.baseline, args.developer)
    print(json.dumps(join(args.capture, arm, rows=args.rows), indent=2))
