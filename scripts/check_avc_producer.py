"""Replay the Full HD live-IIP producer, AVC device and movie writer in one session."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from analyze_frame_producer import load_master
from avc_pixel_model import MODEL_SHA256, library
from avc_pixel_planes import CHROMA, C_SIZE, POISON, Y_SIZE, digest
from avc_producer_config import AVC_PROPERTIES, SNAPSHOT, inspect
from avc_producer_stream import CARD, GAP, SIZE, SOURCE, Scenario, Stale
from check_avc_output import encode
from check_avc_pixels import execute
from movie_iip_model import CHROMA_PATCH, HASHES, LIVE_PATCH, MODEL, PHASE_PATCH, PIN

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/avc-producer-trace.json'


def check_negative(case, inputs, positive):
    """The guest queue can accept either poison or a previous generation."""
    n = 1 if case == 'absent' else 31
    assert len(inputs) == n and inputs[:-1] == positive[:n - 1]
    row, good = inputs[-1], positive[n - 1]
    assert not row['fresh'] and row['transactions'] == row['writes'] == 0
    assert row['expected_y'] == good['y_sha256'] != row['y_sha256']
    assert row['submit'] == good['submit'] and row['submit']['result'] == 1
    for key in ('slot', 'row', 'source_sha256', 'previous', 'frames', 'status', 'pool'):
        assert row[key] == good[key]
    if case == 'absent':
        assert row['lv']['result'] == -2 and 'outside DRAM' in row['lv']['why']
        assert row['y_sha256'] == digest(POISON * Y_SIZE)
        assert row['c_sha256'] == digest(POISON * C_SIZE)
    else:
        assert row['previous'] == 2
        for key in ('slot', 'y', 'c', 'y_sha256', 'c_sha256'):
            assert row[key] == inputs[1][key]
        assert row['lv']['sets'] == good['lv']['sets']
        if case == 'repeat':
            assert row['lv']['event'] == 'repeat' and row['status'] == inputs[-2]['status']
        else:
            assert case == 'pin' and row['lv']['result'] == 1  # traced, not rendered
    return row


def summarize(run, planes, config):
    r, frames, cfg = planes.r, run['inputs'], run['setup']
    assert cfg['duration_ms'] == 2000 and cfg['preset'] == config['avc']['preset']
    for key in ('pool', 'mode', 'kind', 'backing', 'source_descriptor', 'card_descriptor'):
        assert r.src[key] == config[key]
    assert len({f['y_sha256'] for f in frames}) == 120
    return summarize_movie(run, planes, [SOURCE] * 120)


def summarize_movie(run, planes, sources):
    """Same two-group delivery and ownership checks for either upstream input."""
    r, frames, requests = planes.r, run['inputs'], run['requests']
    cfg, file = run['setup'], run['file']
    assert len(sources) == 120 and cfg['duration_ms'] == 2000
    assert len(frames) == len(requests) == 120 and len(planes.refills) == 29
    assert all(f['fresh'] and f['transactions'] == 3240 and f['writes'] == 1620 for f in frames)
    assert [f['after_bank'] for f in planes.refills] == [1, 0] * 14 + [1]
    assert len(r.src['seeded']) == len(planes.work.retired) == 180
    assert len(planes.last) == 80 and all(f['slot'] != frames[0]['slot'] for f in frames[1:])
    reuse = [f for f in frames if f['previous']]
    assert reuse[0]['generation'] == 31 and min(f['frames'] - f['previous'] for f in reuse) == 23
    stores = [(pc, off, value) for pc, off, value in r.mmio
              if 0x2200 <= off < 0x2400 and off % 0x40 in (4, 32)]
    assert [(o, v) for _, o, v in stores] == [
        item for f, source in zip(frames, sources)
        for item in ((f['row'] + 4, f['y']), (f['row'] + 32, source))]
    assert len({pc for pc, _, _ in stores}) == 1
    for f, req in zip(frames, requests):
        assert req['descriptor'] == f['slot'] + 0x18 == f['submit']['args'][0]
        assert req['planes'] == req['ring_append'][2:] == (f['y'], f['c'])
    assert [au['generation'] for au in run['results'] if au['reads']] == [1, 61]
    idrs = []
    for i in (0, 60):
        f, au = frames[i], run['results'][i]
        assert [d['sha256'] for d in au['reads']] == [f['y_sha256'], f['c_sha256']]
        assert [d['address'] for d in au['reads']] == [f['y'], f['c']]
        assert f['frames'] <= i and au['input_pair'] == (0, 1)
        idrs.append(dict(producer=f, ring_append=requests[i]['ring_append'],
                         avc=au, sample=file['samples'][i],
                         free_request_ordinal=planes.work.retired.index(f['slot']) + 1))
    # Preserve the measured interleaving (B submitted before A's group reaches FS).
    keep = {'file opening', 'list_inserted', 'IDR input', 'IDR dequeue', 'slot 0/1',
            'IDR callback', 'inlet retire', 'writer enqueue', 'sample request', 'FS admission',
            'work_ready', 'pool_cleanup', 'receipt_free_call', 'finalizer result', 'flush', 'close'}
    events = [dict(index_in_log=i, **{k: v for k, v in row.items() if k != 'records'})
              for i, row in enumerate(run['timeline']) if row['event'] in keep]
    order = [e['event'] for e in events]
    assert order.count('IDR input') == order.count('IDR callback') == 2
    assert (order.index('IDR callback') < order.index('IDR input', order.index('IDR input') + 1)
            < order.index('sample request') < order.index('IDR callback', order.index('IDR callback') + 1)
            < order.index('pool_cleanup') < order.index('close'))
    for item in events:
        if item['event'] == 'IDR input':
            for key in ('submit', 'lv'):
                item.pop(key)
    assert file['decoded'] == file['ffprobe_packets'] == 120
    return dict(setup=cfg, initial_batch=r.request, aux=r.events[4:6], startup_sets=r.initial_sets,
                node=r.events[0], window_commit_pc=stores[0][0], windows=r.ports,
                first_refill=planes.refills[0], last_refill=planes.refills[-1],
                row_shape=dict(source_y=sources[0], source_c=sources[0] + GAP, read_pitch=2016,
                               write_pitch=1920, row_bytes=1920, rows=[1080, 540]),
                allocation=dict(slot_bytes=SIZE, capacity=r.src['capacity'], seeded=180, distinct=80,
                                reused=len(reuse), min_completed_since_previous=23,
                                free_requests=len(planes.work.retired), heap_matched=0),
                # All vectors below are in 1-based submission order.
                slot_indices=[(f['y'] - CARD) // SIZE for f in frames],
                frames_done_at_submit=[f['frames'] for f in frames],
                writes_per_tick=[f['writes'] for f in frames],
                y_sha256=[f['y_sha256'] for f in frames], c_sha256=digest(CHROMA),
                first_reuse=frames[30], idrs=idrs, timeline=events,
                avc_bounds=run['bounds'], stop=run['stop'],
                file={k: v for k, v in file.items() if k != 'samples'})


def replay(data, build, lib, directory):
    config = inspect(data, build)
    for key in ('seeded', 'next_heap', 'hdmi_descriptor', 'hdmi'):
        config.pop(key)
    positive = Scenario('good')
    run = execute(data, build, lib, 'AB', directory / (build + '-producer.MOV'), producer=positive)
    result = summarize(run, positive.planes, config)
    controls = {}
    for case in ('absent', 'repeat', 'pin'):
        scenario = Scenario(case)
        try:
            execute(data, build, lib, 'AB', directory / case, producer=scenario)
        except Stale:
            controls[case] = check_negative(case, scenario.planes.inputs, run['inputs'])
        else:
            raise AssertionError(f'{case}: expected the byte/transfer check to reject the slot')
    return encode(dict(status='PASS', config=config, mapper_pc=AVC_PROPERTIES[build][0], filter_pc=SNAPSHOT[build][1],
                       model=dict(pin=PIN, iip=HASHES['expeed6_iip.c'], h264=MODEL_SHA256,
                                  patches={patch.name: digest(patch.read_bytes())
                                           for patch in (PHASE_PATCH, CHROMA_PATCH, LIVE_PATCH)}),
                       continuous=result, controls=controls))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=['C1.62', 'C1.70'])
    parser.add_argument('master', type=Path)
    parser.add_argument('--output', type=Path, help='directory for the verified local MOV')
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--trace', action='store_true')
    options.add_argument('--check-trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    data = load_master(args.master, args.build)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with library(MODEL / 'expeed6_h264.c') as lib, TemporaryDirectory(dir=args.output) as temp:
        result = replay(data, args.build, lib, Path(temp))
        if args.check_trace and result != json.loads(TRACE.read_text())[args.build]:
            raise SystemExit(f'{args.build}: inspect --trace before changing the reference')
        if args.output:
            src = Path(temp) / (args.build + '-producer.MOV')
            dst = args.output / src.name
            try:
                os.link(src, dst)
            except FileExistsError:
                if dst.is_symlink() or src.read_bytes() != dst.read_bytes():
                    parser.error(f'refusing to overwrite {dst}')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f"{args.build} PASS: {result['continuous']['file']['sha256']}, "
              "120 live ticks, 2 IDRs, 120 decoded pictures; stale controls detected")


if __name__ == '__main__':
    main()
