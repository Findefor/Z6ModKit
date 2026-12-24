"""Check CMD-latch ordering and decoded generations in sealed offline captures."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import check_nikon_ledger as ledger
import check_nikon_model as model
from check_nikon_cold import require
from check_nikon_fidelity import envelope, mark, traffic
from check_nikon_mov_presentation import composition, write_report
from check_nikon_native_avc import parameter_sets, tracks, verify_packet, video_tables
from nikon_codec import Bits
from w8_recorded_mov import _child, _nal_parts, one


# The arm-specific log also seals the paths and the initial/final fixture hashes.
LOGS = {
    'C1.70': {
        'cmd': 'd1e3d1eb3e58a74acdc534a1a81446aad9111a33877a01fd1e51ec591558689c',
        'observer_control': '835b51d0a5b933cde72f78db5855fa5798f2a4cedb03dac42ebb842fca1e5ff8',
        'late_control': '5aa7fe053017ba846ae341a7dcf82baf0ceb1479b22b98558311923869b8c9bc',
    },
    'C1.62': {
        'cmd': 'b96d0751292d098982fe2ec957bf0ba9b24e5c794fe9cfec56565926c76dbfd6',
        'observer_control': '6fed7d052447fcdf38e3d51ef118bc3eb1641be767c5677677259329146eb026',
        'late_control': '6f12925d89b6aa59d59d8994b440e35a3fb43da16af308b188c1eb08e97d826f',
    },
}
CARDS = {
    'C1.70': {
        'cmd': 'c8babd317fa9bbed5a0facd05b07672f6f4228dc47c5a51603ee693789168b5f',
        'late_control': 'a2e5e571a9e7db5728a7ed344d6db9d00ec2e64507c3b505234f2fdd0f44e1be',
    },
    'C1.62': {
        'cmd': 'f0f17dec9b62d7938c691c70e92e8e8e61978cfbc6f7db153fbdf89274bb2d81',
        'late_control': '3ce15b573574e090ae1cd43abb534278bebe0f15e84593f96366790f9f4f8eb2',
    },
}
PROJECTION = ('TP ', 'RS ', 'RP ', 'OW ', 'BY ', 'VF ', 'AC ', 'PX ')
TRIPLE = (3, 1, 2)
BAD_POSITIONS = (3, 4, 11)  # One-based in each 12-coded cycle.
FRAME_BYTES = 1920 * 1080 * 3 // 2
TAPS = [1920 * 525 + 260 + 200 * i for i in range(8)]


def file_digest(path):
    check = sha256()
    with path.open('rb') as stream:
        while block := stream.read(1024 * 1024):
            check.update(block)
    return check.hexdigest()


def sealed(directory, build, role):
    log = directory.with_suffix('.log')
    require(sha256(log.read_bytes()).hexdigest() == LOGS[build][role], f'{role}: unexpected log hash')
    config, folder, lines = envelope(directory / 'replay', log)
    require(config['build'] == build and config['case'] == 'record', f'{role}: wrong capture')
    # The sealed fixture records the initial card hash; the FAT validator
    # receives the distinct, hash-pinned final card. The observer comparator
    # only receives the preserved MOV, not the control card bytes.
    if role in CARDS[build]:
        require(file_digest(folder / 'card.img') == CARDS[build][role], f'{role}: unexpected final card hash')
    for name, digest in config['initial'].items():
        if name != 'card.img':
            require(sha256((folder / name).read_bytes()).hexdigest() == digest, f'{role}: changed {name}')
    return config, folder, lines


def observer_control(cmd, other):
    config, folder, lines = cmd
    ref, ref_folder, ref_lines = other
    projection = [s for s in lines if s.startswith(PROJECTION)]
    require(config == ref and projection == [s for s in ref_lines if s.startswith(PROJECTION)]
            and (folder / 'DSC_0001.MOV').read_bytes() == (ref_folder / 'DSC_0001.MOV').read_bytes(),
            'observer perturbed the CMD capture')
    return len(projection)


def order_rows(report, *, late=False):
    """Test every coded position and freeze the lag/row mask without searching for a phase."""
    current, targets, records, frames = (report[k] for k in ('owners', 'ordered', 'records', 'frames'))
    require(len(current) == len(targets) == len(records) == len(frames) == 60, 'not a 60-picture arm')
    earliest_turn = current[0]['turn'] - 2
    rows = []
    for index, (now, target, record, frame) in enumerate(zip(current, targets, records, frames)):
        coded = index + 1
        bank, slot = divmod(index, len(TRIPLE))
        ordinal = len(TRIPLE) * bank + TRIPLE[slot]
        current_turn = earliest_turn + index + 2
        expected_turn = earliest_turn + ordinal - 1
        lag = (0, 3, 3)[slot]
        require(current_turn - expected_turn == lag and
                (now['sample'], target['sample'], frame['sample']) == (coded,) * 3 and
                (now['target'], target['target'], record['ordinal']) == (ordinal,) * 3 and
                (now['turn'], target['turn'], record['turn'], record['expected_turn']) ==
                (current_turn, expected_turn, current_turn, expected_turn), f'coded {coded}: unexpected turn/order')
        same = target['same']
        protected = (coded - 1) % 12 + 1 not in BAD_POSITIONS
        if not late:
            require(now['selected'] == coded + 2 and target['selected'] == ordinal and same and
                    now['same'] == (lag == 0) and target['source_freed'] == (not protected),
                    f'coded {coded}: CMD positional counterexample')
        matched_read = (same and target['w1_written'] and frame.get('w1_ns') == target['take_ns']
                        and frame.get('develop') == target['gen'])
        require(matched_read == (same and record['same_write']), f'coded {coded}: inconsistent actual W1 join')
        with_source = matched_read and not target['source_freed'] and frame['status'] in ('current', 'older')
        if not late:
            require(with_source == protected, f'coded {coded}: source-proof mask counterexample')
        rows.append(dict(coded=coded, ordinal=ordinal, current_ordinal=now['selected'], lag=lag,
                         predicted_turn=expected_turn, current_turn=current_turn, expected_object=same,
                         w8_retained_through_copy=not target['source_freed'],
                         expected_develop=target['gen'] if same else None,
                         read_expected_w1=matched_read, intact_read=with_source,
                         same_object_at_sync=now['same']))
    if late:
        require([r['coded'] for r in rows if not r['expected_object']] == [2],
                'late-latch control no longer isolates the first submission')
    return rows


def source_lifetimes(lines, build, targets):
    events = ledger.observations(lines, build)
    pool = ledger.PARAM[build][0]
    histories = ledger.histories(events, ledger.lists(events, pool), pool)
    by_pop = {c['popped'][0x90][1].pos: (obj, c, episodes[i+1]['begin'].pos if i+1 < len(episodes) else None)
              for obj, episodes in histories.items() for i, c in enumerate(episodes)
              if c['pool'] == pool and 0x90 in c['popped']}
    for row in targets:
        obj, cycle, next_acquisition = by_pop[row['source_pop']]
        enrolled, pop = cycle['popped'][0x90]
        release, free, returned = (cycle[k] for k in ('release', 'free', 'clear'))
        require(obj == row['source_descriptor'] and
                (release.pos, free.pos, returned.pos) ==
                (row['source_release'], row['source_free'], row['source_clear']) and
                enrolled.pos < release.pos < free.pos < returned.pos < row['sync_pos'] and
                enrolled.pos < pop.pos < row['source_copy'] < row['sync_pos'] and
                release.cpu == free.cpu == returned.cpu and release.r[9] == returned.r[9] and
                release.pc + 4 == returned.pc and free.r[10] == (returned.pc | 1),
                f'coded {row["sample"]}: not the observed W8 caller return')
        require((free.pos < pop.pos) == row['source_freed'] and
                (returned.pos < pop.pos if row['source_freed'] else row['source_copy'] < release.pos),
                f'coded {row["sample"]}: ambiguous W8 lifetime across pop/copy')
        yield dict(object=obj, episode=cycle['ordinal'], pool_take=cycle['begin'].pos,
                   enrollment=enrolled.pos, release_call=release.pos, free_entry=free.pos,
                   caller_return=returned.pos, return_r0=returned.r[0],
                   list_pop=pop.pos, copy=row['source_copy'],
                   free_return_before_pop=returned.pos < pop.pos, sync_position=row['sync_pos'],
                   next_pool_take=next_acquisition,
                   word=row['w8'], initial_word=row['initial_w8'], word_writer=row['writer'],
                   word_stamp=row['source_stamp'], substituted_word=row['w8'] != row['initial_w8'])


def attach_traffic(rows, report, lines):
    path = [s for s in lines if not (s.startswith('TP ') and ' sync ' in s or
                                     s.startswith('VF ') and ' nal ' in s)]
    jobs, writes, _, _ = traffic(path, False, long_session=True)
    raw = 0
    raw_by_sync = {}
    for line in (line.split() for line in lines if line.startswith('TP ')):
        if line[2] == 'raw':
            raw = int(line[3])
        elif line[2] == 'sync' and line[4] == '0':
            raw_by_sync[int(line[1])] = raw
    by_time = {w['time']: w for w in writes}
    lifetimes = source_lifetimes(lines, report['build'], report['ordered'])
    for row, owner, frame, lifetime in zip(rows, report['ordered'], report['frames'], lifetimes):
        sync = frame['sync_ns']
        newest_raw = raw_by_sync[sync]
        writer = by_time.get(frame.get('w1_ns'))
        selected = frame.get('source_fe')
        if writer is not None:
            require(writer['develop'] == frame['develop'] and writer['raw_candidate'] == selected,
                    f'coded {row["coded"]}: wrong writer generation')
        if 'newer_raw_at_sync' in frame:
            require(frame['newer_raw_at_sync'] == newest_raw - selected, 'old RAW gate changed')
        row.update(w8=lifetime, selected_object=owner['descriptor'], target_object=owner['target_descriptor'],
                   selected_cycle=owner['cycle'], target_cycle=owner['target_cycle'],
                   expected_raw_candidate=jobs[owner['gen']]['raw'], actual_develop=frame.get('develop'),
                   expected_w1_dma=owner['w1_written'], expected_w1_take_ns=owner['take_ns'],
                   first_missing_transition=None if row['intact_read'] else 'w8_copy_before_release',
                   actual_writer_raw_candidate=selected, read_before_sync_w1_ns=frame.get('w1_ns'),
                   sync_ns=sync, newest_raw_at_sync=newest_raw, w1_status=frame['status'],
                   read_pair=frame['pair'], programmed_pair=frame['programmed'],
                   read_sha256=frame['diagnostic_sha256'], read_taps=writer['taps'] if writer else None,
                   verified_raw=selected if frame['status'] in ('current', 'older') else None)


def h264_poc(sps):
    """8-bit 4:2:0 high-profile SPS, pinned by parameter_sets before use."""
    bits = Bits(sps[1:].replace(b'\x00\x00\x03', b'\x00\x00'))
    profile = bits.read(8)
    bits.read(16)  # Constraint flags and level.
    require(profile == 244 and [bits.ue() for _ in range(4)] == [0, 1, 0, 0], 'unexpected SPS profile')
    bits.read(1)  # Lossless transform bypass.
    require(bits.read(1) == 0 and bits.ue() == 0 and bits.ue() == 2, 'unexpected SPS frame_num / POC')
    return 2


def movie_timing(path, frames):
    data = path.read_bytes()
    tables, _ = video_tables(data)
    packets, _ = tracks(path, True)
    edited, _ = tracks(path, False)
    require(len(packets) == len(edited) == len(frames), 'incomplete MOV clocks')
    ctts, offsets = composition(data, tables, len(frames))
    stsd = one(tables, 'stsd')
    avcc = _child(data, _child(data, stsd, 'avc1', skip=8), 'avcC', skip=78)
    sps, _ = parameter_sets(data[avcc.body:avcc.end], 8)
    poc_type = h264_poc(sps)
    samples = []
    for index, (frame, packet, after, offset) in enumerate(zip(frames, packets, edited, offsets)):
        coded = index + 1
        pos, size = int(packet['pos']), int(packet['size'])
        require((packet['pos'], packet['size']) == (after['pos'], after['size']), 'edited packet identity')
        sample = data[pos:pos + size]
        verify_packet(sample, frame['vcl_sha256'], index)
        _, nal = _nal_parts(sample)
        require(nal[0] == 0x65, 'not a reference IDR')
        # Type 2 sets POC to zero independently for each IDR (each is a reset
        # epoch), not a globally monotone NAL-supplied counter.
        dts, pts = packet['dts'], packet['pts']
        require(dts == pts == index * 1001 and after['dts'] == after['pts'] == dts - 1001
                and 'D' not in packet['flags'] and ('D' in after['flags']) == (index == 0),
                f'coded {coded}: sample clock or edit files changed')
        samples.append(dict(coded=coded, packet_pos=pos, packet_size=size, poc_epoch=coded,
                            poc=0, dts=dts, strict_pts=None if offset is None else dts + offset,
                            ctts_offset=offset, ffprobe_pts=pts, edited_dts=after['dts'],
                            edited_ffprobe_pts=after['pts'], presented='D' not in after['flags']))
    return dict(poc_type=poc_type, timescale=30000, ctts=ctts, samples=samples)


def check_decoded_pts(frame, expected):
    timestamps = [frame[key] for key in ('pts', 'pkt_pts') if key in frame]
    require(timestamps and all(type(value) is int and value == expected for value in timestamps),
            'decoded PTS differs from demux')


def decode_images(path, rows, timing, *, ignore_edit):
    inputs = ['-protocol_whitelist', 'file', '-f', 'mov', '-ignore_editlist', str(int(ignore_edit))]
    probe = subprocess.run(['ffprobe', '-v', 'error', *inputs, '-select_streams', 'v:0', '-show_frames',
                            '-show_entries', 'frame=pkt_pos,pts,pkt_pts,pict_type,key_frame', '-of', 'json', str(path)],
                           capture_output=True, check=True, text=True, timeout=30)
    require(not probe.stderr, 'decoder probe emitted errors')
    samples = [s for s in timing['samples'] if ignore_edit or s['presented']]
    probe_frames = json.loads(probe.stdout)['frames']
    require(len(probe_frames) == len(samples), 'wrong frame/packet count at decode')
    command = ['ffmpeg', '-v', 'error', '-xerror', *inputs, '-i', str(path), '-map', '0:v:0',
               '-vsync', '0', '-threads', '1', '-pix_fmt', 'nv12', '-f', 'rawvideo', 'pipe:1']
    with subprocess.Popen(command, stdout=subprocess.PIPE) as runner:
        try:
            result = []
            for probe_frame, sample in zip(probe_frames, samples):
                require(int(probe_frame['pkt_pos']) == sample['packet_pos'] and probe_frame['pict_type'] == 'I'
                        and probe_frame['key_frame'] == 1, 'decoded frame order or type differs from coded order')
                pts = sample['ffprobe_pts' if ignore_edit else 'edited_ffprobe_pts']
                check_decoded_pts(probe_frame, pts)
                image = runner.stdout.read(FRAME_BYTES)
                result.append(image_witness(image, rows[sample['coded'] - 1]))
            require(not runner.stdout.read(1), 'extra decoded image')
        finally:
            runner.stdout.close()
        require(runner.wait(timeout=30) == 0, 'independent pixel decode failed')
    return result


def image_witness(image, row):
    digest = sha256(image).hexdigest()
    require(len(image) == FRAME_BYTES and digest == row['read_sha256'], 'decoded image differs from actual W1 read')
    taps = [image[i] for i in TAPS]
    if row['read_taps'] is not None:
        require(taps == row['read_taps'], 'decoded marker differs from actual W1 writer')
    marker = mark(taps, inverse=False)
    generation = row['verified_raw']
    if generation is not None:
        require(marker == generation, 'decoded marker differs from verified RAW generation')
    return dict(coded=row['coded'], sha256=digest, taps=taps, marker=marker, verified_raw=generation,
                intact_raw=generation if row['intact_read'] else None)


def direction(values):
    """Compare only adjacent measured endpoints; never bridge over an unknown."""
    summary = dict(forward=[], backward=[], repeated=[], unknown=[])
    for (a_index, a), (b_index, b) in zip(values, values[1:]):
        label = 'unknown' if None in (a, b) else 'forward' if a < b else 'backward' if a > b else 'repeated'
        summary[label].append([a_index, b_index])
    return summary


def image_order(images):
    return {field: direction([(image['coded'], image[field]) for image in images])
            for field in ('marker', 'verified_raw', 'intact_raw')}


def summarize(rows, images):
    bad = [r for r in rows if not r['intact_read']]
    repeats = defaultdict(list)
    for image in images:
        repeats[image['sha256']].append(image['coded'])
    return dict(current_objects=sum(r['lag'] == 0 for r in rows),
                older_objects=sum(r['lag'] == 3 for r in rows),
                actual_expected_w1=sum(r['read_expected_w1'] for r in rows),
                intact_current=sum(r['intact_read'] and r['lag'] == 0 for r in rows),
                intact_older=sum(r['intact_read'] and r['lag'] == 3 for r in rows),
                intact_newest=sum(r['intact_read'] and r['verified_raw'] == r['newest_raw_at_sync'] for r in rows),
                lost=[r['coded'] for r in bad], words_substituted=[r['coded'] for r in bad if r['w8']['substituted_word']],
                free_return_before_sync=sum(r['w8']['caller_return'] < r['w8']['sync_position'] for r in rows),
                repeated_pictures=[indices for indices in repeats.values() if len(indices) > 1])


def verify(build, directory, control, late_control, elf, plugin, late_elf, late_plugin, model_source, iip, tape):
    cmd = sealed(directory, build, 'cmd')
    projection = observer_control(cmd, sealed(control, build, 'observer_control'))
    sealed(late_control, build, 'late_control')
    report = model.verify(directory, model_source, iip, tape, prepare=(elf, plugin))
    late = model.verify(late_control, model_source, iip, tape, group=(late_elf, late_plugin))
    for arm in (report, late):
        require(arm['host'] == arm['movie']['clock'] == 'PASS', 'old host or PCM gate failed')
    late_rows = order_rows(late, late=True)
    rows = order_rows(report)
    _, folder, lines = cmd
    attach_traffic(rows, report, lines)
    path = folder / 'DSC_0001.MOV'
    timing = movie_timing(path, report['frames'])
    coded = decode_images(path, rows, timing, ignore_edit=True)
    edited = decode_images(path, rows, timing, ignore_edit=False)
    require(coded[1:] == edited and sha256(path.read_bytes()).hexdigest() == report['movie']['sha256'],
            'edit disagreement or movie changed during verification')
    return dict(build=build, measurement='PASS', continuous_recording='FAIL', input_logs=LOGS[build],
                final_cards=CARDS[build],
                observer_projection=projection, late_latch_missing=[r['coded'] for r in late_rows
                                                                   if not r['expected_object']],
                summary=summarize(rows, coded), rows=rows, timing=timing,
                independent_decode=dict(coded=coded, edited=edited, coded_order=image_order(coded),
                                        edited_order=image_order(edited)), legacy=report, legacy_late=late)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('build', choices=LOGS)
    cli.add_argument('directory', type=Path, help='CMD-latch capture stem')
    cli.add_argument('--model', dest='model_source', required=True, type=Path)
    for name in ('control', 'late_control', 'elf', 'plugin', 'late_elf', 'late_plugin', 'iip', 'tape'):
        cli.add_argument('--' + name.replace('_', '-'), required=True, type=Path)
    cli.add_argument('--output', type=Path, required=True, help='new private JSON report')
    if not __debug__:
        cli.exit(1, 'FAIL: Python assertions must be enabled\n')
    options = vars(cli.parse_args())
    output = options.pop('output')
    try:
        result = verify(**options)
        write_report(output, result)
    except (ValueError, AssertionError, OSError, IndexError, KeyError, subprocess.SubprocessError) as error:
        cli.exit(1, f'FAIL: {error or "malformed or unsupported evidence"}\n')
    print(f'{result["build"]}: measurement PASS; continuous recording FAIL')


if __name__ == '__main__':
    main()
