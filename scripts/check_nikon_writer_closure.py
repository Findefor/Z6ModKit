"""Audit the writer closure and keep scene time separate from container time."""
import argparse
import json
import re
import subprocess
from pathlib import Path

from check_nikon_drain_stage import SITES as STAGING_SITES, verify as verify_staging
from check_nikon_fidelity import digest, envelope, require
from check_nikon_hold_origin import disassemble
from check_nikon_native_avc import video_tables
from check_nikon_live import clock_evidence, coverage
from check_nikon_preroll_tail import composition, clock, edit_interval, mov, pcm_clock
from run_nikon_ddc import host_status
from run_nikon_writer_closure import LAYOUT


def observed_rows(lines, events, build):
    pc_tags = {str(pc): tag for tag, pc in LAYOUT[build][1].items()}
    pattern = re.compile(r'TP (\d+) stop (\d+) (\d+) 0')
    records = [(pc_tags[m[3]], int(m[1])) for line in lines
               if (m := pattern.fullmatch(line)) and m[3] in pc_tags]
    require([tag for tag, _ in records] == [tag for tag, _ in events]
            and all(a[1] <= b[1] for a, b in zip(records, records[1:])),
            'writer probes missing, displaced or reordered')
    return [(tag, ns, value) for (tag, ns), (_, value) in zip(records, events)]


def queue_identity(rows, writer_groups):
    offers = [(ns, value) for tag, ns, value in rows if tag == 'offer']
    accepts = [(ns, value) for tag, ns, value in rows if tag == 'queued']
    require(len(offers) == len(accepts) == len(writer_groups) == 5,
            'unexpected writer offer or enqueue count')
    items = {}
    witness = []
    for (offer_ns, (seq, (header, spans))), (accept_ns, slots), (native_header, native_spans) in zip(
            offers, accepts, writer_groups):
        require(seq not in items and header[1:] == native_header and spans == native_spans
                and offer_ns < accept_ns, 'offer does not match native writer packet')
        item = [seq, header, spans]
        items[seq] = item
        hits = [slot for slot, stored in slots if stored == item]
        require(len(hits) == 1, 'accepted writer packet is not present in exactly one ring slot')
        witness.append(dict(sequence=seq, count=len(spans), slot=hits[0], offer_ns=offer_ns, enqueue_ns=accept_ns))
    return items, witness


POP_NEXT_170 = {'submitted': 0x104A851F, 'close_flush': 0x104A7669}


def original_routes(image, build):
    offset = 0xED0 if build == 'C1.62' else 0
    wrapper = 0x104A7628-offset
    callers = {tag: pc-offset for tag, pc in POP_NEXT_170.items()}
    for tag, lane in (('submitted', 2), ('close_flush', 0)):
        position = (callers[tag] & ~1)-6
        arm, call = disassemble(image, position, True, 6)
        require(arm.mnemonic == 'movs' and arm.op_str == f'r0, #{lane}'
                and call.mnemonic == 'bl' and call.operands[0].imm == wrapper,
                'different native pop caller or work lane')
    dispatch, = disassemble(image, 0x104A8032-offset, True, 4)
    require(dispatch.mnemonic == 'bl' and dispatch.operands[0].imm == 0x104A7656-offset,
            'missing close flush dispatch')
    return callers


def ring_history(rows, items, accepted):
    """Check all resident packets, not only the one offered or removed."""
    ring = {}
    pending = iter(accepted)
    for tag, ns, value in rows:
        if tag == 'queued':
            entry = next(pending)
            slot = entry['slot']
            require(entry['enqueue_ns'] == ns and slot not in ring, 'writer slot overwritten')
            ring[slot] = items[entry['sequence']]
            slots = value
        elif tag == 'pop':
            ok, _, item, slots = value
            require(ok in (0, 1), 'invalid pop result')
            if ok:
                matches = [slot for slot, stored in ring.items() if stored == item]
                require(len(matches) == 1, 'non-resident pop')
                del ring[matches[0]]
        elif tag == 'fs_close':
            require(not ring, 'ring not empty at close')
            slots = value
        else:
            continue
        require(len(slots) == len(ring) and dict(slots) == ring, 'inconsistent writer ring snapshot')
    require(not ring and next(pending, None) is None, 'incomplete writer snapshots')


def disposition(rows, items, accepted, request_times, callers):
    order = list(items)
    require(order == [1, 3, 5, 7, 9] and [item['count'] for item in accepted] == [15]*4+[3],
            'unexpected writer sequence or group sizes')
    peek = [(ns, value) for tag, ns, (found, value) in
            (row for row in rows if row[0].startswith('peek')) if found]
    types = [(ns, value) for tag, ns, value in rows if tag == 'type']
    video = [(ns, value) for tag, ns, value in rows if tag == 'video']
    pops = [(ns, caller, value, slots) for tag, ns, (ok, caller, value, slots) in
            (row for row in rows if row[0] == 'pop') if ok]
    closing = [(ns, value) for tag, ns, value in rows if tag == 'fs_close']
    require(len(peek) == len(types) == len(video) == len(request_times) == 4 and len(pops) == 5
            and len(closing) == 1 and not closing[0][1], 'incomplete writer consume or closure evidence')
    require(not any(tag.startswith(('cutoff', 'route')) or tag == 'close_route' for tag, _, _ in rows),
            'alternate writer route observed')
    ring_history(rows, items, accepted)
    fs_close = closing[0][0]
    for i, (seq, (pop_ns, caller, value, slots), entry) in enumerate(zip(order, pops, accepted)):
        require(value == items[seq] and not any(stored[0] == seq for _, stored in slots)
                and entry['enqueue_ns'] < pop_ns < fs_close, 'pop did not remove the matched writer packet')
        if i < 4:
            peek_ns, seen = peek[i]
            type_ns, classified = types[i]
            video_ns, staged = video[i]
            require(seen == classified == staged == value and caller == callers['submitted']
                    and entry['enqueue_ns'] < peek_ns < type_ns < video_ns < request_times[i] < pop_ns,
                    'published control did not traverse queue, format and file submit')
            entry.update(peek_ns=peek_ns, fs_request_ns=request_times[i])
        else:
            require(caller == callers['close_flush'], 'tail pop did not use the close flush caller')
        entry.update(pop_ns=pop_ns, return_pc=caller)
    return dict(groups=accepted, fs_close_ns=fs_close, unsubmitted=order[-1])


def writer_closure(drain, capture, reference_movie):
    native = verify_staging(drain, capture, reference_movie)
    cfg, folder, lines = envelope(capture/'replay', capture.with_suffix('.log'))
    stage = [json.loads(row) for row in (folder/'stage.jsonl').read_text().splitlines()]
    events = [json.loads(row) for row in (folder/'writer.jsonl').read_text().splitlines()]
    rows = observed_rows(lines, events, cfg['build'])
    items, accepted = queue_identity(rows, [r[1:] for r in stage if r[0] == 'writer'])
    index = int(cfg['build'] == 'C1.62')
    site = STAGING_SITES['request'][index]
    request_times = [int(m[1]) for line in lines
                     if (m := re.fullmatch(rf'TP (\d+) stop \d+ {site} 0', line))]
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)  # master identity checked by envelope()
        callers = original_routes(flash.read(), cfg['build'])
    fate = disposition(rows, items, accepted, request_times, callers)
    return dict(build=cfg['build'], measurement='PASS', host=host_status(cfg), publication=native['publication'],
                emitted=native['emitted'], coded=native['coded'], log_sha256=native['log_sha256'], **fate)


def timing_inputs(lines, cfg, report):
    """Do not trust a timing summary just because its referenced log is authentic."""
    clips = report.get('movies', [report])
    require(report['build'] == cfg['build'] and report['host'] == host_status(cfg),
            'wrong recording identity or process status')
    sites = {str(cfg['sites'][tag]): tag for tag in ('accepted', 'finished')}
    stops, syncs, takes = [], [], []
    for line in lines:
        if line.startswith('TP '):
            r = line.split()
            if r[2] == 'stop' and r[4] in sites and r[5] == '0':
                stops.append((sites[r[4]], int(r[1])))
            if r[2] == 'sync' and r[4] == '0':
                syncs.append((int(r[1]), int(r[3])))
        if line.startswith('LV take '):
            _, _, ns, idx, fe, age, _ = line.split()
            takes.append(tuple(map(int, (ns, idx, fe, age))))
    require(stops == [(tag, c['times'][tag]) for c in clips for tag in ('accepted', 'finished')],
            'different REC edges')
    flat = [(f, j) for c in clips for j, f in enumerate(c['frames'])]
    require(syncs == [(f['sync_ns'], j) for f, j in flat], 'different sync trace')
    require(takes == [(f['sync_ns'], j, f['source_fe'], f['sync_ns']-f['raw_ns']) for f, j in flat],
            'different live RAW selection')
    for clip in clips:
        require(coverage(lines, clip['times'], clip['frames']) == clip['coverage'],
                'different frame coverage')
    return clips


def presentation(directory, report):
    log = directory.with_suffix('.log')
    require(digest(log.read_bytes()) == report['log'], 'wrong recording ledger')
    results = []
    cfg, _, lines = envelope(directory/'replay', log)
    clock_evidence(lines, cfg['end_at'])
    for i, clip in enumerate(timing_inputs(lines, cfg, report), 1):
        times, frames, media = (clip[k] for k in ('times', 'frames', 'movie'))
        data = (directory/f'replay/record/DSC_{i:04d}.MOV').read_bytes()
        require(digest(data) == media['sha256'], 'wrong movie for recording ledger')
        movie_box = mov.one(mov.boxes(data), 'moov')
        movie_scale, _ = clock(data, mov._child(data, movie_box, 'mvhd'))
        video, audio = [t for t in mov.boxes(data, movie_box.body, movie_box.end) if t.kind == 'trak']
        scale, length = clock(data, mov._child(data, mov._child(data, video, 'mdia'), 'mdhd'))
        coded = media['coded']
        require(len(frames) == coded and (movie_scale, scale, length) == (30000, 30000, coded*1001),
                'different video clock or selected count')
        tables, _ = video_tables(data)
        ctts, stored_offsets = composition(data, tables, coded)
        edit, _ = edit_interval(data, video, movie_scale, scale, length)
        sound, spans = mov._track(data, audio)
        rate, pcm = sound['sample_rate'], sound['sample_count']
        audio_edit, _ = edit_interval(data, audio, movie_scale, rate, pcm)
        require(edit['rows'] == [(length, 1001, 1, 0)] and media['presented'] == coded-1
                and stored_offsets == [0]*(coded//3) + [None]*(coded-coded//3)
                and not audio_edit['rows']
                and (rate, sound['channels'], sound['depth']) == (48000, 2, 16)
                and pcm == media['pcm_frames'], 'different edit or PCM clock')
        begin, stop = times['accepted'], times['finished']
        first, last = frames[0], frames[-1]
        require(begin < first['raw_ns'] <= first['sync_ns'] < stop < last['sync_ns'],
                'wrong START, sync and STOP ordering')
        results.append(dict(build=report['build'], host=report['host'], clip=i, coded=coded,
                            presented=media['presented'], first_raw_delay_ns=first['raw_ns']-begin,
                            first_sync_delay_ns=first['sync_ns']-begin,
                            not_selected=len(clip['coverage']['active_not_selected']),
                            selected_raw_after_stop=sum(f['raw_ns'] > stop for f in frames),
                            sync_after_stop=sum(f['sync_ns'] > stop for f in frames),
                            last_sync_after_stop_ns=last['sync_ns']-stop,
                            edit=edit, ctts_assigned=ctts['assigned'], ctts_unassigned=ctts['unassigned'],
                            pcm_frames=pcm, pcm_edit=audio_edit,
                            all_zero_pcm=all(not any(data[a:b]) for a, b in spans),
                            coded_pcm=pcm_clock(pcm, rate, scale, length), scene_sync='BLOCKED'))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    queue = modes.add_parser('queue', help='trace the native writer queue on the late pre-roll capture')
    queue.add_argument('drain', type=Path)
    queue.add_argument('capture', type=Path)
    queue.add_argument('reference_movie', type=Path)
    timed = modes.add_parser('timing', help='compare a live proof with its original MOVs')
    timed.add_argument('capture', type=Path)
    timed.add_argument('live_report', type=Path)
    args = parser.parse_args()
    try:
        if args.mode == 'queue':
            measured = writer_closure(args.drain, args.capture, args.reference_movie)
        else:
            measured = presentation(args.capture, json.loads(args.live_report.read_bytes()))
    except (AssertionError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(2, f'Writer closure observation not established: {error}\n')
    print(json.dumps(measured, indent=2, sort_keys=True))
    if args.mode == 'queue':
        return int(measured['publication'] != 'PASS' or measured['host'] != 'PASS')
    return int(any(clip['coded_pcm']['status'] != 'PASS' for clip in measured))


if __name__ == '__main__':
    raise SystemExit(main())
