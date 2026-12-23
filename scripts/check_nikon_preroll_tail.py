"""Locate the #99 pre-roll STOP differential in existing captures; never boot a guest."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
from struct import unpack_from
import subprocess

from check_nikon_mov_presentation import clock, composition, edit_interval
from check_nikon_owner import queues, ring_witness
from check_nikon_preroll import avc, fidelity, publication, replay, save_sites, series, transition
from check_nikon_preroll import EXPECTED, KEYS, require
from run_nikon_ddc import request
from nikon_codec import Bits
from run_w8_full_movie import PC
import w8_recorded_mov as mov


SCHEDULES = {'preroll_early': 60, 'preroll': 63}
MOVIE = 'DSC_0001.MOV'
CLOSE_PATH = ('start', 'stop', 'fs_close', 'switch', 'moov', 'join', 'joined', 'close')


def probe_stamps(lines, build):
    index = int(build == 'C1.62')
    sites = {(str(int(tag != 'stop')), str(PC[tag][index])): tag
             for tag in (*CLOSE_PATH, 'enqueue')}
    stamps = {tag: [] for tag in sites.values()}
    for line in lines:
        row = line.split()
        if row[:1] == ['TP'] and row[2] == 'stop' and row[5:] == ['0']:
            tag = sites.get(tuple(row[3:5]))
            if tag:
                stamps[tag].append(int(row[1]))
    return stamps


def flow(events, stamps, times, terminal):
    """Only post-START close can witness this guest's finalization."""
    positions = dict.fromkeys(stamps, 0)
    observed = {}
    prior = 0
    for tag, *_ in events:
        if tag in stamps:
            i = positions[tag]
            require(i < len(stamps[tag]) and prior < stamps[tag][i], 'untimed or out-of-order probe')
            positions[tag] += 1
            prior = stamps[tag][i]
            if tag != 'enqueue' and (tag != 'close' or 'joined' in observed and 'close' not in observed):
                observed[tag] = prior
    require(all(positions[tag] == len(values) for tag, values in stamps.items()), 'unpaired probe')
    require(tuple(observed) == CLOSE_PATH and observed['start'] == times['accepted']
            and observed['stop'] == times['finished'] < terminal < observed['fs_close'], 'wrong STOP/close interval')
    return observed


def end_command(lines, last_ack, terminal):
    writes = [r for s in lines if (r := s.split())[:1] == ['TP'] and r[2:5] == ['arm', '3072', '8192']]
    require(len(writes) == 1 and len(writes[0]) == 6, 'missing or duplicated AVC end command')
    ns, armed = int(writes[0][1]), int(writes[0][5])
    require(last_ack < ns < armed == terminal == ns+1_000_000, 'AVC end command did not arm this terminal sync')
    return ns


def bank_ledger(lines, build, events, nals, enqueue_stamps):
    banks, terminal = avc.inputs.batches(lines, build, events, nals, True)
    entries = queues(events, enqueue_stamps)
    assigned = len(banks)*3
    require(len(entries) == assigned+3, 'expected exactly one queued, unprogrammed triple')
    # The last accepted copy need not itself be in the pre-copy ring snapshot.
    require(all(e['ring'][-2] == (e['ordinal']-1) % 30 for e in entries), 'different enqueue write cursor')
    receipts = [row.split() for row in lines if row.startswith('OW ')]
    report = []
    for group, bank in enumerate(banks, 1):
        first = bank[0]['program_ns'][0]
        ack = bank[0]['bank_ack_ns']
        indices = [p['enqueue'] for p in bank]
        head = max(indices)
        witness = (ring_witness(entries[head-1], entries, first, ack) if ack else None)
        if group > 2 and ack:
            require(witness['resident_at'] and witness['read_cursor_at'], 'missing late input-ring drain witness')
        receipt = None
        if ack:
            read, clear = receipts[2*(group-1):2*group]
            receipt = dict(status_ns=int(read[1]), status_word=int(read[4]), w1c_word=int(clear[5]))
        report.append(dict(group=group, bank=(group-1) % 2, input_ordinals=indices,
                           queued_ns=[entries[i-1]['ns'] for i in indices],
                           slot_base=[p['slot'] for p in bank], programmed_ns=first,
                           program_last_ns=bank[-1]['program_ns'][1], acknowledged_ns=ack, receipt=receipt,
                           sync_ns=[ns for ns, _ in nals[(group-1)*3:group*3]],
                           head_input_cursor=witness))
    complete = len(nals)//3
    end = end_command(lines, report[complete-1]['acknowledged_ns'], terminal)
    require(report[-1]['program_last_ns'] < end and entries[-1]['ns'] < end, 'queue after AVC end command')
    return dict(enqueues=len(entries), tail_groups=report[-4:], programmed_triples=len(banks),
                received_triples=complete, end_command_ns=end, terminal_sync_ns=terminal,
                unprogrammed=[dict(ordinal=e['ordinal'], enqueue_ns=e['ns']) for e in entries[assigned:]],
                output_dma_readback='UNOBSERVED', file_submit='UNOBSERVED')


def poc_type2(sps):
    """For the pinned all-IDR high-profile SPS, verify frame_num width and POC mode."""
    require(sps[0] == 0x67, 'missing diagnostic SPS')
    bits = Bits(sps[1:].replace(b'\x00\x00\x03', b'\x00\x00'))
    require(bits.read(8) == 244, 'unexpected SPS profile')
    bits.read(16)  # constraint flags and level
    require((bits.ue(), bits.ue(), bits.ue(), bits.ue(), bits.read(1), bits.read(1),
             bits.ue(), bits.ue()) == (0, 1, 0, 0, 1, 0, 0, 2), 'unexpected diagnostic POC mode')
    return dict(type=2, frame_num=0, poc=0, basis='each verified IDR resets POC; no inter-picture reordering')


def pcm_clock(frames, rate, timescale, video_ticks):
    delta = Fraction(frames) - Fraction(video_ticks*rate, timescale)
    return {'status': 'FAIL' if delta else 'PASS', 'delta_stereo_frames': str(delta)}


def media_details(data, coded, emitted):
    tables, audio = avc.video_tables(data)
    moov = mov.one(mov.boxes(data), 'moov')
    movie_scale, movie_duration = clock(data, mov._child(data, moov, 'mvhd'))
    video, _ = [track for track in mov.boxes(data, moov.body, moov.end) if track.kind == 'trak']
    scale, length = clock(data, mov._child(data, mov._child(data, video, 'mdia'), 'mdhd'))
    entry = mov._child(data, mov.one(tables, 'stsd'), 'avc1', skip=8)
    avcc = mov._child(data, entry, 'avcC', skip=78)
    sps_length, = unpack_from('>H', data, avcc.body+6)
    poc = poc_type2(data[avcc.body+8:avcc.body+8+sps_length])
    summary, offsets = composition(data, tables, coded)
    # The caller already checked the full stts, FFmpeg packet DTS/PTS and edit-visible set.
    require((movie_scale, movie_duration, scale, length) == (30000, 60060, 30000, coded*1001),
            'different stored video clock')
    edit, _ = edit_interval(data, video, movie_scale, scale, length)
    audio_info, spans = mov._track(data, audio)
    rate, pcm = audio_info['sample_rate'], audio_info['sample_count']
    require((rate, audio_info['channels'], audio_info['stts']) == (48000, 2, [(pcm, 1)]), 'unexpected PCM clock')
    audio_edit, _ = edit_interval(data, audio, movie_scale, rate, pcm)
    chunk_table = mov._child(data, mov._child(data, mov._child(data, audio, 'mdia'), 'minf'), 'stbl')
    chunk_offsets = mov._child(data, chunk_table, 'stco', 'co64')
    chunk_type = 'I' if chunk_offsets.kind == 'stco' else 'Q'
    chunks = len(mov._rows(data, chunk_offsets, chunk_type))
    mapping = audio_info['stsc']
    ends = [first for first, _, _ in mapping[1:]] + [chunks+1]
    chunk_counts = [frames for (first, frames, _), end in zip(mapping, ends)
                    for _ in range(first, end)]
    require(sum(chunk_counts) == pcm, 'unaccounted PCM frames')
    known_pts = [(i+1, 1001*i+offset) for i, offset in enumerate(offsets) if offset is not None]
    return dict(timescale=scale, media_ticks=length, video_edit=edit, ctts=summary,
                raw_dts_range=[0, (coded-1)*1001], stored_pts_first_last=[known_pts[0], known_pts[-1]],
                ffprobe_unedited_pts_range=[0, (coded-1)*1001],
                ffprobe_edited_pts_range=[0, (coded-2)*1001], poc=poc,
                pcm=dict(rate=rate, duration_seconds=str(Fraction(pcm, rate)), frames=pcm, chunks=chunk_counts,
                         all_zero_pcm=all(not any(data[a:b]) for a, b in spans), edit=audio_edit,
                         strict_coded_clock=pcm_clock(pcm, rate, scale, length),
                         emitted_count_control=pcm_clock(pcm, rate, scale, emitted*1001),
                         source_scene_sync='BLOCKED'))


def capture(directory, schedule, *, binary=EXPECTED):
    log = directory.with_suffix('.log')
    cfg, folder, lines = fidelity.envelope(directory/'replay', log)
    require(cfg['binary'] == binary and cfg['case'] == cfg['medium'] == 'record'
            and cfg['observer'] == 'rec' and cfg['end_at'] == 48 and cfg['arm'] == 'late'
            and cfg['schedule'] == schedule and cfg['bars'] == '1' and cfg['dump_w1']
            and cfg['settings'] == list(map(list, request(1, 10, 'nlog'))),
            'not the pinned pre-roll study arm')
    events, ddc = [list(map(json.loads, (folder/(name+'.jsonl')).read_text().splitlines()))
                   for name in ('events', 'ddc')]
    run = json.loads((folder/'run.json').read_text())
    require(run['events'] == events and run['keys'] == KEYS[schedule], 'different event ledger or keys')
    require([line for line in lines if line.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD 0 36000'], 'different HPD schedule')
    pointer = fidelity.cold.verify_flow(events, cfg['build'])
    times = transition(cfg, ddc, lines, pointer)
    movie = folder/MOVIE
    fidelity.cold.check_card(folder/'card.img', movie)

    scene = (folder.parent/'scene.bin').read_bytes()
    require(scene[:16] == b'NKSCENE1'+bytes.fromhex('b0170000c80f0000') and len(scene) == 16+6064*4040*2
            and fidelity.digest(scene) == cfg['initial']['../scene.bin'], 'wrong Bayer-only scene')
    prefix = lines[:lines.index('LAB-HPD 0 36000')]
    jobs, writes, reads, source_nals = fidelity.traffic(prefix, False, long_session=True)
    require(not reads and not source_nals, 'unexpected source AVC session')
    rows = series.sequence(directory, jobs, writes)
    save_sites(lines)
    nals, frames = replay(lines, rows)
    require(len(nals) == SCHEDULES[schedule], 'wrong number of original non-ending syncs')
    candidate = {r['fe']: r for r in rows}
    for frame in frames:
        frame['source_w1_ns'] = candidate[frame['source_fe']]['time']
        frame['source_fe_ns'] = candidate[frame['source_fe']]['ns']

    stamps = probe_stamps(lines, cfg['build'])
    bank = bank_ledger(lines, cfg['build'], events, nals, stamps['enqueue'])
    observed = flow(events, stamps, times, bank['terminal_sync_ns'])
    require(observed['start'] < nals[0][0] < observed['stop'] < nals[-1][0], 'sync outside expected STOP window')
    count = len(avc.tracks(movie, True)[0])
    status = publication(count, len(nals), audit_tail=(schedule == 'preroll'))
    media = avc.movie(movie, nals[:count], frames[:count])
    data = movie.read_bytes()
    media.update(media_details(data, count, len(nals)))
    require(media['clock'] == media['pcm']['strict_coded_clock']['status'], 'different PCM duration audits')
    for frame in frames:
        frame['published'] = frame['sample'] <= count
    host = 'FAIL' if cfg['quit_resets'] else 'PASS'
    return cfg, data, dict(schedule=schedule, host=host, publication=status,
                           log_sha256=fidelity.digest(log.read_bytes()), emitted=len(nals),
                           observed=observed, banks=bank, movie=media, frames=frames)


def differential(early, late):
    """The known negative must not become a positive just because its file is good."""
    ecfg, edata, e = early
    lcfg, ldata, l = late
    keys = ('build', 'master', 'pin', 'binary', 'initial', 'sites', 'lane', 'settings')
    require(all(ecfg[k] == lcfg[k] for k in keys), 'different build or pre-STOP inputs')
    require(edata == ldata, 'different closed media')
    require([e['emitted'], l['emitted'], e['movie']['coded'], l['movie']['coded']] == [60, 63, 60, 60]
            and (e['publication'], l['publication']) == ('PASS', 'FAIL'), 'not the observed STOP differential')
    identity = ('source_fe', 'source_fe_ns', 'source_w1_ns', 'hold', 'diagnostic_sha256', 'vcl_sha256')
    require([len(e['frames']), len(l['frames'])] == [e['emitted'], l['emitted']]
            and all(all(a[k] == b[k] for k in identity) for a, b in zip(e['frames'], l['frames'])),
            'incomplete or different source/VCL prefix')
    return dict(build=ecfg['build'], measurement='PASS', movie_byte_identity=True,
                equal_vcl_prefix=e['emitted'], early=e, late=l)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('early', type=Path, help='STOP 41.96 s capture root with sibling .log')
    parser.add_argument('late', type=Path, help='STOP 42.00 s capture root with sibling .log')
    args = parser.parse_args()
    try:
        report = differential(capture(args.early, 'preroll_early'), capture(args.late, 'preroll'))
    except (AssertionError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(2, f'STOP differential not established: {error}\n')
    print(json.dumps(report, indent=2, sort_keys=True))
    return 1  # Measurement passes, but the reproduced 42.00 s publication never passes.


if __name__ == '__main__':
    raise SystemExit(main())
