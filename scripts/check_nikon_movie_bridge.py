"""Two distinct cold boots joined ONLY by the bytes actually consumed by #95."""
import argparse
import json
from pathlib import Path

import check_nikon_native_avc as avc
from check_nikon_native_avc import late
import check_nikon_w1_series as series
from check_nikon_w1_series import digest, fidelity, live, require
from relink_nikon_movie_bridge import EXPECTED


def bridge(lines, nals, local, report):
    """Distinct DI (guest RAM) and BR (actual input), then the emitted VCL."""
    selected = series.schedule(report['rows'])
    require(len(nals) == len(local) == len(selected) == 81, 'unexpected writer length')
    require(report['plan'] == digest(series.index_bytes(report['source_log'], selected)),
            'wrong source plan')
    rows = [s.split() for s in lines if s.startswith(('DI ', 'BR ')) or
            s.startswith('VF ') and ' nal ' in s]
    require(len(rows) == 3*len(nals), 'missing bridge events')
    result = []
    for i, (ns, vcl) in enumerate(nals):
        di, br, packet = rows[i*3:i*3+3]
        source = selected[i]
        require(di[:3] == ['DI', str(ns), str(i)] and di[-1] == local[i]['diagnostic_sha256']
                and br == ['BR', str(ns), str(i), report['plan'], str(source['dev']), source['sha256']]
                and packet == ['VF', str(ns), 'nal', str(i), '1', '1', vcl],
                'unbound or reordered bridge')
        require(source['bus']['pixel_bytes'] == 5343106 and source['bus']['reader'] == 3,
                'missing W1 proof')
        result.append(dict(sample=i+1, sync_ns=ns, fe_tick=series.FIRST+i, source_fe=source['fe'],
                           source_dev=source['dev'], hold=source['fe'] != series.FIRST+i,
                           diagnostic_sha256=source['sha256'], vcl_sha256=vcl,
                           local_sha256=local[i]['diagnostic_sha256']))
    return result


def writer(directory, master, report):
    cfg, folder, lines = fidelity.envelope(directory/'replay', directory.with_suffix('.log'))
    require(cfg['binary'] == EXPECTED and cfg['build'] == report['build'] and
            cfg['observer'] == 'state' and cfg['schedule'] == 'after_wide' and cfg['end_at'] == 48
            and cfg['medium'] == 'record' and cfg['bars'] == '1' and cfg['dump_w1']
            and cfg['settings'] == list(map(list, live.request(1, 10, 'off'))), 'wrong writer guest')
    state = late.transition.capture(directory, master, lane_elf=EXPECTED)
    late.transition.verify_recording_state(state)
    require(state['host'] == 'PASS' and state['movie'] and state['avc_end'], 'not a closed guest')
    events, ddc = [[json.loads(s) for s in (folder/(name+'.jsonl')).read_text().splitlines()]
                   for name in ('events', 'ddc')]
    require(late.rec.classification(events, ddc) == 'closed', 'missing closure')
    pointer = late.cold.verify_flow(events, cfg['build'])
    late.cold.verify_live(ddc, cfg['build'], 'late', 'state', cfg['settings'], pointer)
    nals = avc.coding(lines)
    start, stop = state['start']['time_ns'], state['stop']['time_ns']
    require(start <= nals[0][0] < stop < state['avc_end']['time_ns']
            and nals[-1][0] < state['avc_end']['time_ns'], 'outside REC or drain')
    local, _ = avc.ledger(directory, lines, cfg['build'], events, nals)
    frames = bridge(lines, nals, local, report)
    movie = avc.movie(folder/'DSC_0001.MOV', nals, frames)
    require(len(frames) == movie['coded'] == movie['decoded'] and
            movie['distinct'] == len({r['source_fe'] for r in frames}), 'incomplete or aliased sequence')
    return dict(profile='off', writer_log=state['log_sha256'], start_ns=start, stop_ns=stop,
                end_ns=state['avc_end']['time_ns'], frames=frames, movie=movie,
                local_equal=sum(f['local_sha256'] == f['diagnostic_sha256'] for f in frames),
                holds=[f['sample'] for f in frames if f['hold']], local=avc.freshness(local))


def verify(source, reference, tone, model, capture, master):
    require(source.resolve() != capture.resolve(), 'identical boots')
    report, _ = series.verify_source(source, model, reference, tone)
    return dict(scope='diagnostic W1 replay; separate source and Off writer',
                source=report, writer=writer(capture, master, report))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('reference', type=Path)
    parser.add_argument('writer', type=Path)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--master', type=Path, required=True)
    parser.add_argument('--tone', choices=live.TONES, required=True)
    args = parser.parse_args()
    report = verify(args.source, args.reference, args.tone, args.model, args.writer, args.master)
    print(json.dumps(report, sort_keys=True, indent=2))
