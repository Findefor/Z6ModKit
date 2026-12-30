"""Investigate only the third clip's uncredited second IDR, never promote it."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from check_nikon_cold import require
import check_nikon_lineage as lineage
from check_nikon_mode10 import restore


def classify(prior, reads, base, pitch, start, previous):
    """Repeated reads, distinct bus addresses and the writer's actual intervals."""
    require(pitch == 2016 and len(reads) and not np.any(reads['kind'] & lineage.CHANGED),
            'not the narrow unchanged read fixture')
    size = pitch*1695
    offset = reads['addr'].astype(np.int64)-base
    require(np.all(offset >= 0) and np.all(offset+reads['size'] <= size) and
            np.all(offset % pitch + reads['size'] <= 2014), 'read in W8 padding')
    counts = np.zeros(size+1, dtype=np.int32)
    np.add.at(counts, offset, 1)
    np.add.at(counts, offset+reads['size'], -1)
    np.cumsum(counts, out=counts)
    used = np.flatnonzero(counts[:-1])
    owners = lineage.last_rows(prior, base, size)[used]
    require(np.all(owners >= 0), 'unwitnessed last store')
    indices, lookup = np.unique(owners, return_inverse=True)
    total = np.bincount(lookup.reshape(-1), weights=counts[used])
    distinct = np.bincount(lookup.reshape(-1))
    chroma = np.bincount(lookup.reshape(-1), weights=counts[used]*(used >= 1130*pitch))
    rows = {}
    for j, index in enumerate(indices):
        event = prior[index]
        ns, kind, dev, turn = map(int, event[['ns', 'kind', 'dev', 'turn']])
        window = kind - lineage.STORE
        label = 'MIPU' if window >= 128 else 'W%d' % window
        key = (ns, label, dev, turn)
        if key not in rows:
            origin = 'current' if ns >= start else 'gap'
            for clip, (lo, hi) in enumerate(previous, 1):
                if lo <= ns < hi:
                    origin = 'clip%d' % clip
            rows[key] = dict(origin=origin, time_ns=ns, window=label, develop=dev, turn=turn,
                             reads=0, unique=0, c=0, store_widths=[])
        row = rows[key]
        row['reads'] += int(total[j])
        row['unique'] += int(distinct[j])
        row['c'] += int(chroma[j])
        width = int(event['size'])
        if width not in row['store_widths']:
            row['store_widths'].append(width)
    require(sum(v['reads'] for v in rows.values()) == reads['size'].sum(), 'lost read')
    # A previous full-frame base is not proof of a hit. For the gap
    # writers reconstruct actual runs of stores on either side of *their*
    # alignment holes. Do not equate writer C with consumer C.
    for row in rows.values():
        if row['origin'] != 'gap' or row['window'] not in ('W3', 'W4', 'W5'):
            continue
        tag = lineage.STORE+int(row['window'][1:])
        times = prior['ns']
        lower = np.searchsorted(times, row['time_ns'])
        upper = np.searchsorted(times, row['time_ns'], side='right')
        group = prior[lower:upper]
        group = group[group['kind'] == tag]
        width, = row['store_widths']
        h = {1920: 1080, 1024: 576}[width]
        y, c = int(group[0]['addr']), int(group[h]['addr'])
        require(len(group) == h+h//2 and np.all(group['size'] == width)
                and np.array_equal(group[:h]['addr'], y+width*np.arange(h))
                and np.array_equal(group[h:]['addr'], c+width*np.arange(h//2))
                and c >= y+width*h, 'unresolved previous plane geometry')
        # Map actual last-store IDs to the two disjoint producer spans.
        mask = (prior[indices]['kind'] == tag) & (prior[indices]['ns'] == row['time_ns'])
        addresses = prior[indices[mask]]['addr']
        require(np.all(((y <= addresses) & (addresses+width <= y+width*h)) |
                       ((c <= addresses) & (addresses+width <= c+width*h//2))), 'in alignment gap')
        row.update(planes=[y, c], height=h, hole=c-y-width*h,
                   from_y=int(total[mask][addresses < c].sum()))
    return sorted(rows.values(), key=lambda v: v['time_ns'])


def check(folder, report, boot):
    """Supply the freshly recomputed menu45 report from the same guarded job."""
    build = 'C1.'+folder.name[1:3]
    require(report['boot'] == boot and report['build'] == build, 'foreign report')
    log = []
    digest = sha256()
    with (folder/'points.log').open('rb') as f:
        for data in f:
            digest.update(data)
            if data.startswith(b'JR seal '):
                log.append(data.decode())
    require(digest.hexdigest() == boot, 'foreign guest')
    a, b, clip = report['clips']
    source, = [v for v in clip['sources'] if v['index'] == 15]
    dev, base = source['dev'], int(source['base'], 16)
    require(source['boot'] == boot and not source['verified'] and source['shown']
            and clip['times']['start'] < source['w1'] < source['load'] < clip['times']['key']
            and source['digest'] == sha256((folder/'third/input-15.bin').read_bytes()).hexdigest(),
            'foreign or hidden IDR')
    with TemporaryDirectory() as tmp:
        events = restore(Path(tmp), folder/'aux', log, dev, None)
        pos = np.flatnonzero((events['dev'] == dev) & (events['kind'] < lineage.SEAL))
        require(len(pos) == 75090 and pos[-1]-pos[0]+1 == len(pos), 'split read batch')
        epoch = events[pos[0]:]
        # The W3 reader commits its result *after* reading, before the seal.
        post = epoch[len(pos):-1]
        require(np.all(epoch['ns'] == source['w1']) and np.all(epoch['dev'] == dev)
                and np.all(epoch['turn'] == events[-1]['turn']) and events[-1]['addr'] == base
                and np.all(epoch[:len(pos)]['kind'] == 3) and len(post) == 864
                and np.all(post['kind'] == lineage.STORE+3) and np.all(post['size'] == 1024),
                'different row epoch')
        history = [(c['times']['start'], c['closing']['close']) for c in (a, b)]
        sources = classify(events[:pos[0]], events[pos], base, 2016, clip['times']['start'], history)
    keys = ('time_ns', 'window', 'develop', 'turn', 'reads')
    require(sorted(tuple(v[k] for k in keys) for v in sources) ==
            sorted(tuple(v[k] for k in keys) for v in source['census']['writers']), 'census mismatch')
    return sources


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--boot', required=True)
    args = parser.parse_args()
    print(json.dumps(check(args.folder, json.loads(args.report.read_text()), args.boot)))
