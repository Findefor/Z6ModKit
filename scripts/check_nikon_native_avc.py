"""Verify a synchronous diagnostic codec feeding the stock writer, not a host remux."""
import argparse
from bisect import bisect_left
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
import re
from struct import unpack_from
import subprocess

import check_nikon_avc_inputs as inputs
import check_nikon_fidelity as fidelity
import check_nikon_late_rec as late
import check_nikon_lineage as lineage
from check_nikon_cold import require
from check_nikon_mov_presentation import composition
from nikon_codec import inspect_geometry
from relink_nikon_native_avc import EXPECTED, REPEAT
import w8_recorded_mov as mov


def coding(lines):
    """GOP 15 remains programmed. Only the new backend emits 1 IDR per sync."""
    relevant = [r for s in lines if (r := s.split()) and
                (r[0] == 'DI' or (len(r) >= 3 and (r[0], r[2]) in {
                    ('TP', 'sync'), ('VF', 'nal'), ('PX', 'read')}))]
    require(len(relevant) > 1 and len(relevant) % 3 == 1, 'incomplete diagnostic sequence')
    nals = []
    for j in range(0, len(relevant)-1, 3):
        tick, tap, nal = relevant[j:j+3]
        i = len(nals)
        require(tick[0] == 'TP' and tick[2:5] == ['sync', str(i), '0'] and int(tick[6]) & 4095 == 15
                and tap[:4] == ['DI', tick[1], str(i), str(inputs.SLOTS[i % 6])]
                and nal[:6] == ['VF', tick[1], 'nal', str(i), '1', '1'] and len(nal) == 7
                and re.fullmatch('[0-9a-f]{64}', nal[6]), 'sync, RAM input or IDR order')
        nals.append((int(tick[1]), nal[6]))
    terminal = relevant[-1]
    require(terminal[0] == 'TP' and terminal[2:6] == ['sync', str(len(nals)), '1', '0']
            and int(terminal[1]) > nals[-1][0], 'missing AVC reset')
    return nals


def ledger(directory, lines, build, events, nals):
    # Reuse the FE, IIP, W1 checks only. Validate the new codec separately;
    # never manufacture a stock PX read to satisfy the legacy GOP validator.
    upstream = [s for s in lines if not re.match(r'^(TP \d+ sync |VF \d+ nal )', s)]
    _, writes, _, _ = fidelity.traffic(upstream, False, long_session=True)
    inputs.verify_timers(lines)
    banks, _ = inputs.batches(lines, build, events, nals, True)
    history = inputs.histories(writes, {p['pair'] for bank in banks for p in bank})
    frames = []
    clocks = [w['time'] for w in writes]
    for i, (ns, _) in enumerate(nals):
        selected = banks[i//3][i % 3]
        pair = selected['pair']
        require(selected['program_ns'][1] < ns and selected['slot'] == inputs.SLOTS[i % 6],
                'late or wrong rotating pair')
        state = inputs.surface(pair, history[pair], writes, ns)
        positions = [None]*6
        positions[i % 6] = dict(selected, **state)
        latest = bisect_left(clocks, ns)-1
        require(latest >= 0 and (latest+1 == len(clocks) or clocks[latest+1] != ns), 'ambiguous ready W1')
        frames.append(dict(ns=ns, positions=positions, kind='diagnostic_intra', latest=latest))
    inputs.diagnostic(directory, lines, nals, frames, writes, True)
    targets = inputs.target_rows(lines, frames, writes)
    for i, frame in enumerate(frames):
        selected = frame['positions'][i % 6]
        require((selected['state'], frame['diagnostic_binding']) in
                {('w1', 'equal_w1'), ('no_observed_w1', 'unbound_blank')}, 'unknown or mixed RAM input')
    return frames, targets


def freshness(frames):
    selected = [f['positions'][i % 6] for i, f in enumerate(frames)]
    writers = [p['writer'] for p in selected]
    return dict(current=sum(w == f['latest'] for w, f in zip(writers, frames)),
                older=sum(w is not None and w != f['latest'] for w, f in zip(writers, frames)),
                unbound=[i+1 for i, w in enumerate(writers) if w is None],
                retained=[i+1 for i, f in enumerate(frames) if f['target']['result'] == 'retained'],
                reversals=sum(a > b for a, b in zip(writers, writers[1:]) if None not in (a, b)),
                max_age_ns=max(p['age_ns'] for p in selected if p['writer'] is not None))


def verify_packet(sample, digest, index, *, malformed_prefix=None):
    aud, nal = mov._nal_parts(sample)
    if malformed_prefix is not None:
        require(nal.startswith(malformed_prefix), 'expected repeated-header counterexample')
        nal = nal[len(malformed_prefix):]
    require(aud == b'\x09\xf0' and nal and nal[0] == 0x65 and fidelity.digest(nal) == digest,
            'MOV is not the emitted diagnostic IDR')
    bits = mov.Bits(nal[1:].replace(b'\0\0\3', b'\0\0'))
    require((bits.ue(), bits.ue(), bits.ue(), bits.get(4), bits.ue()) == (0, 7, 0, 0, index % 2),
            'wrong IDR alternation')


def tracks(path, ignore_edit):
    options = ['-ignore_editlist', str(int(ignore_edit))]
    probe = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', *options, '-show_entries',
        'stream=index,codec_name,width,height,time_base,duration_ts,channels,sample_rate'
        ':packet=stream_index,pts,dts,pos,size,duration,flags', '-of', 'json', str(path)]))
    streams = {s['codec_name']: s for s in probe['streams']}
    require(len(probe['streams']) == 2 and set(streams) == {'h264', 'pcm_s16le'}, 'unexpected tracks')
    v, a = streams['h264'], streams['pcm_s16le']
    require((v['width'], v['height'], v['time_base']) == (1920, 1080, '1/30000')
            and (a['channels'], a['sample_rate'], a['time_base']) == (2, '48000', '1/48000'),
            'not FHD30 / stereo PCM')
    return [p for p in probe['packets'] if p['stream_index'] == v['index']], a['duration_ts']


def ctts_coverage(data, tables, count):
    """The zero-count rows are real, but they do not assign any PTS."""
    summary, offsets = composition(data, tables, count)
    groups, tail = divmod(count, 3)
    require(not tail and summary['coverage'] == 'partial' and summary['version'] == 0
            and summary['rows'] == [(0, 3003), (1, 0)] * groups
            and offsets == [0] * groups + [None] * (count - groups),
            'missing or changed partial CTTS')
    return dict(coverage=summary['coverage'], assigned=summary['assigned'],
                explicit_zero=summary['explicit_zero'], unassigned=summary['unassigned'],
                zero_count_rows=summary['zero_count_rows'], pts_basis='ffprobe_zero_extension')


def video_tables(data):
    moov = mov.one(mov.boxes(data), 'moov')
    tracks = [b for b in mov.boxes(data, moov.body, moov.end) if b.kind == 'trak']
    require(len(tracks) == 2, 'unexpected track count')
    video, audio = tracks
    mdia = mov._child(data, video, 'mdia')
    table = mov._child(data, mov._child(data, mdia, 'minf'), 'stbl')
    return list(mov.boxes(data, table.body, table.end)), audio


def parameter_sets(codec, depth):
    known = {8: '01f41028ffe1001467f41028aeb80f0044fcb0800001f4800075300201000568ee01af2c',
             10: '01f41028ffe1001567f41028a6eb80f0044fcb0800001f48000753002001000568ee009bcb'}
    require(depth in known and codec == bytes.fromhex(known[depth]), 'unexpected x264 configuration')
    sps_end = 8+int.from_bytes(codec[6:8], 'big')
    return codec[8:sps_end], codec[sps_end+3:]


def sample_tables(data, packets, pcm, *, depth=8):
    """Check the writer's own sample lengths, STSS and full mdat allocation."""
    mdat = mov.one(mov.boxes(data), 'mdat')
    tables, audio = video_tables(data)
    entry = mov._child(data, mov.one(tables, 'stsd'), 'avc1', skip=8)
    avcc = mov._child(data, entry, 'avcC', skip=78)
    codec = data[avcc.body:avcc.end]
    sps, pps = parameter_sets(codec, depth)
    count = len(packets)
    marks = [i for i, in mov._rows(data, mov.one(tables, 'stss'), 'I')]
    require(marks == list(range(1, count+1, 15))
            and [j+1 for j, p in enumerate(packets) if 'K' in p['flags']] == marks,
            'unexpected sync table')
    sizes_box = mov.one(tables, 'stsz')
    require(unpack_from('>III', data, sizes_box.body) == (0, 0, count)
            and sizes_box.end - sizes_box.body == 12 + 4*count, 'sample size table')
    sizes = unpack_from(f'>{count}I', data, sizes_box.body+12)
    chunks = [pos for pos, in mov._rows(data, mov.one(tables, 'stco'), 'I')]
    offsets = mov.offsets(sizes, chunks, mov._rows(data, mov.one(tables, 'stsc'), 'III'))
    require(list(zip(offsets, sizes)) == [(int(p['pos']), int(p['size'])) for p in packets]
            and mov._timeline(data, tables, count)[0] == [1001]*count, 'packet table disagreement')
    sound, spans = mov._track(data, audio)
    require(sound['sample_count'] == sound['duration'] == pcm and sound['sample_rate'] == 48000,
            'PCM duration mismatch')
    spans.extend((pos, pos+size) for pos, size in zip(offsets, sizes))
    cursor = mdat.body
    for begin, end in sorted(spans):
        require(begin == cursor < end <= mdat.end, 'unaccounted or overlapping media')
        cursor = end
    require(cursor == mdat.end, 'extra media tail')
    return marks, sps, pps, ctts_coverage(data, tables, count)


def movie(path, nals, frames, *, repeat=False, depth=8):
    geometry = inspect_geometry(path, depth=depth)
    require((geometry['width'], geometry['height'], geometry['profile']) == (1920, 1080, 244), 'wrong SPS')
    data = path.read_bytes()
    packets, pcm = tracks(path, True)
    shown, _ = tracks(path, False)
    shown = [p for p in shown if 'D' not in p['flags']]
    require(len(packets) == len(nals) == len(frames) and
            [p['pos'] for p in shown] == [p['pos'] for p in packets[1:]], 'coded count or edit mismatch')
    marks, sps, pps, ctts = sample_tables(data, packets, pcm, depth=depth)
    start_code = b'\0\0\0\1'
    embedded = sps + start_code + pps + start_code
    sizes = []
    # For the unassigned suffix this tests ffprobe, not stored composition times.
    for i, (packet, (_, digest)) in enumerate(zip(packets, nals)):
        require(packet['pts'] == packet['dts'] == i*1001 and packet['duration'] == 1001,
                'sample timing')
        if i:
            require(shown[i-1]['pts'] == shown[i-1]['dts'] == (i-1)*1001, 'edited sample time')
        pos, size = int(packet['pos']), int(packet['size'])
        require(0 < pos < pos+size <= len(data), 'sample location')
        verify_packet(data[pos:pos+size], digest, i,
                      malformed_prefix=embedded if repeat and i+1 not in marks else None)
        sizes.append(size)
    hashes = {i: frame['diagnostic_sha256'] for i, frame in enumerate(frames)}
    decoded = lineage.decoded(path, [dict(source_read=i) for i in hashes], hashes, depth=depth)
    delta = Fraction(pcm) - Fraction(len(packets)*1001*48000, 30000)
    return dict(sha256=fidelity.digest(data), stss=marks, ctts=ctts,
                malformed=len(packets)-len(marks) if repeat else 0,
                framing='FAIL' if repeat else 'PASS', coded=len(packets), presented=len(shown), decoded=decoded,
                distinct=len(set(hashes.values())), pcm_frames=pcm, pcm_delta_frames=str(delta),
                clock='FAIL' if delta else 'PASS', bytes=len(data), video_bytes=sum(sizes), max_sample=max(sizes))


def run(directory, master, control, *, repeat=False):
    binary = REPEAT if repeat else EXPECTED
    cfg, folder, lines = fidelity.envelope(directory/'replay', directory.with_suffix('.log'))
    stock, _, _ = fidelity.envelope(control/'replay', control.with_suffix('.log'))
    require(cfg['binary'] == binary and stock['binary'] == late.INPUT_ELF
            and cfg['schedule'] == 'after_wide' and cfg['observer'] == 'state' and cfg['end_at'] == 48
            and cfg['bars'] == '1' and cfg['dump_w1'] and cfg['medium'] == 'record', 'wrong codec or schedule')
    for key in ('master', 'build', 'initial', 'arm', 'settings', 'observer', 'sites', 'schedule',
                'end_at', 'medium', 'bars', 'dump_w1', 'pin', 'lane'):
        require(cfg[key] == stock[key], 'different control '+key)
    state = late.transition.capture(directory, master, lane_elf=binary)
    late.transition.verify_recording_state(state)
    require(state['host'] == 'PASS' and state['movie'] and state['avc_end'], 'not a closed guest')
    def records(name):
        return [json.loads(s) for s in (folder/(name+'.jsonl')).read_text().splitlines()]
    events, ddc = records('events'), records('ddc')
    require(late.rec.classification(events, ddc) == 'closed', 'missing closure')
    pointer = late.cold.verify_flow(events, cfg['build'])
    late.cold.verify_live(ddc, cfg['build'], 'late', 'state', cfg['settings'], pointer)
    nals = coding(lines)
    start, stop = state['start']['time_ns'], state['stop']['time_ns']
    require(start <= nals[0][0] < stop < state['avc_end']['time_ns'], 'invalid REC bounds')
    frames, targets = ledger(directory, lines, cfg['build'], events, nals)
    media = movie(folder/'DSC_0001.MOV', nals, frames, repeat=repeat)

    arm = late.capture(control, master)
    original = inputs.analyze(control, arm)
    require(arm['host'] == 'PASS' and arm['stage'] == 'closed' and arm['outcome'] == 'retained_3024',
            'incomplete control')
    old = original['frames']
    reference = {f['sample']: f['diagnostic_sha256'] for f in old if f['kind'] == 'IDR'}
    stock_path = control/'replay/record/DSC_0001.MOV'
    lineage.decoded(stock_path, arm['samples'], reference)
    stock_data = stock_path.read_bytes()
    stock_tables, _ = video_tables(stock_data)
    stock_ctts = ctts_coverage(stock_data, stock_tables, len(arm['samples']))
    stock_hashes = [reference[s['source_read']] for s in arm['samples']]
    hashes = [f['diagnostic_sha256'] for f in frames]
    require(len(old) == len(stock_hashes) == 81, 'not the matched stock control')
    # The payload changes the guest trajectory, sometimes even the number of
    # complete triples before STOP. Require every diagnostic sync in its MOV,
    # but never create additional pictures to match the control's length.
    same = [f['diagnostic_sha256'] == h for f, h in zip(old, hashes)]
    return dict(build=cfg['build'], diagnostic=media, targets=targets, freshness=freshness(frames),
                receipts=len(frames)//3, control_receipts=original['stats']['receipts'],
                binding=dict(Counter(f['diagnostic_binding'] for f in frames)),
                control=dict(arm['movie'], ctts=stock_ctts), control_targets=original['stats']['target'],
                control_distinct=len(set(stock_hashes)), common=min(len(hashes), len(stock_hashes)),
                same_coded=sum(a == b for a, b in zip(stock_hashes, hashes)),
                same_selected=sum(same), first_changed=next((i+1 for i, match in enumerate(same) if not match), None),
                same_sync=sum(f['ns'] == g['ns'] for f, g in zip(old, frames)),
                start_ns=start, stop_ns=stop, ending_ns=state['avc_end']['time_ns'],
                log_sha256=state['log_sha256'], control_log_sha256=arm['log_sha256'])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture', type=Path)
    cli.add_argument('--master', type=Path, required=True)
    cli.add_argument('--control', type=Path, required=True)
    cli.add_argument('--repeat-headers', action='store_true', help='require the malformed negative control')
    args = cli.parse_args()
    print(json.dumps(run(args.capture, args.master, args.control, repeat=args.repeat_headers), indent=2))
