"""Private replay verifier: keep transport, admission and FHD MOV evidence distinct."""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import subprocess

import research_graph as graph

from check_nikon_joint import edid
from check_nikon_profile import PRESETS
from check_w8_full_movie import FREE, check_card
from run_nikon_ddc import request
from run_w8_full_movie import MASTERS, PIN, RECORD
from w8_recorded_mov import AVCC, _child, boxes, inspect_movie, one


def require(ok, message):
    if not ok:
        raise ValueError(message)


def exactly(rows, tag):
    matches = [r for r in rows if r[0] == tag]
    require(len(matches) == 1, 'expected one ' + tag)
    return matches[0]


def verify_flow(rows, build, *, free=FREE):
    """The unrelated early close and enqueue counts are not completion."""
    require(not any(r[0] in ('probe_error', 'dispatch2') for r in rows), 'invalid event')
    req = exactly(rows, 'request')
    require(req[1] and req[2] == (0x1045ab75 if build == 'C1.70' else 0x10459ca1), 'upper caller')
    require(['slot', 0, 5, free] in rows[:rows.index(req)], 'no ready slot before request')
    sequence = [req, ['admit', 1, 0, 1, 1, 1, 1, 5, free], ['start', req[1], 1],
                ['stop', 0], ['fs_close'], ['switch'], ['moov'], ['join'], ['joined', 0]]
    tags = {row[0] for row in sequence}
    require([r for r in rows if r[0] in tags] == sequence, 'upper START/STOP or close order')
    start, stop, joined = (rows.index(sequence[i]) for i in (2, 3, -1))
    require(['enqueue', 1] in rows[start:stop] and ['close', 0] in rows[joined:]
            and not any(r[0] == 'close' and r != ['close', 0] for r in rows), 'incomplete file close')
    return req[1]


def verify_transport(rows):
    observed = [r for r in rows if r[0] in ('irq', 'after_wait', 'completion', 'base', 'cta', 'handler')]
    block = ['irq']*16 + ['completion', 'after_wait']
    require([r[0] for r in observed] == block + ['base'] + block + ['cta', 'handler'], 'EDID order')
    expected = edid(True)
    for tag, value, state in observed:
        if tag in ('base', 'cta'):
            offset = 0 if tag == 'base' else 128
            require(state['block'] == sha256(expected[offset:offset+128]).hexdigest(), 'wrong parser input')
        elif tag == 'handler':
            require(state['report'] == [1, 18] and state['sink'] == 1, 'no class-1 report')
        elif tag == 'completion':
            require(state['r1'] == 0x800000, 'controller error')
        else:
            require(value == (132 if tag == 'irq' else 1), 'IRQ/wait')


def verify_live(rows, build, arm, observer, settings, pointer):
    require(not any(r[0] == 'probe_error' for r in rows), 'probe error')
    depth, size = (dict(settings)[k] for k in (0x126d, 0xc01))
    before, admitted = (exactly(rows, key) for key in ('before_request', 'admit'))
    require(before[1] == pointer and rows.index(before) < rows.index(admitted), 'unmatched request')
    require(admitted[2]['inhibit'] == 0, 'record +A8')
    selected = [before, admitted]
    count = 0
    if arm == 'late':
        require(observer in ('path', 'fields', 'state'), 'need parser and conversion observations')
        verify_transport(rows)
        trigger, start, stop = (exactly(rows, key) for key in ('trigger', 'accepted', 'finished'))
        sequence = [exactly(rows, 'handler'), trigger, before, admitted, start, stop]
        indices = [rows.index(row) for row in sequence]
        require(indices == sorted(indices) and trigger[2]['value'] == 0, 'late edge order')
        selectors = [data['value'] for tag, _, data in rows[indices[0]:indices[1]] if tag == 'selector']
        require(depth or (selectors and selectors[-1] == 0), 'no selector change')
        if observer in ('fields', 'state'):
            intent = exactly(rows, 'intent')
            transition = exactly(rows, 'transition')
            require(indices[0] < rows.index(intent) < rows.index(transition) < indices[1]
                    and transition[1] == 1, 'missing original transition')
        selected.extend([trigger, start, stop])
        if observer != 'state':
            tag = 'fields' if observer == 'fields' else 'convert'
            active = [r for r in rows[indices[-2]+1:indices[-1]] if r[0] == tag]
            require(active and len({r[2]['record'] for r in active}) == 1, 'missing or mixed movie records')
            for _, _, state in active:
                require(state['preset'] == [1, PRESETS[build]['STANDARD']], 'wrong preset, not ordinary STANDARD')
                if observer == 'fields':
                    require(state['converted'] == [140, 136, 132], 'converted fields')
            selected.extend(active)
            count = len(active)
    else:
        require(arm == 'low' and (observer == 'state' or (observer == 'ddc' and rows == selected))
                and not any(r[0] in ('irq', 'handler', 'base', 'cta') for r in rows), 'unexpected low trace')
    for _, _, state in selected:
        require(all(state[hex(k)] == v for k, v in settings), 'saved readback')
        require([state[k] for k in ('sink', '0x161e', '0x1620', '0x16a5', '0x1688', '0x16bf',
                                   '0x1906', 'snapshot168')] ==
                [int(arm == 'late'), size, 4, int(arm == 'low' or depth), 0, 0, 0, 0], 'live state')
    return count


def verify_fhd(report):
    """inspect_movie already checks avcC, sowt and both full FFmpeg frame-hash sequences."""
    video, audio = report['video'], report['audio']
    require((video['width'], video['height'], video['timescale']) == (1920, 1080, 30000)
            and video['samples'] and all(s['duration'] == 1001 for s in video['samples']), 'not FHD30')
    require((audio['channels'], audio['depth'], audio['sample_rate']) == (2, 16, 48000), 'not stereo PCM')
    require(Fraction(audio['sample_count'], 48000) == Fraction(audio['duration'], audio['timescale'])
            == Fraction(video['duration'], 30000)
            == Fraction(report['movie_duration'], report['movie_timescale']), 'clock mismatch')
    require(report['untrimmed']['decoded'] == video['sample_count'] == len(video['samples'])
            and report['presentation']['decoded'] == video['presented_count'] > 0, 'incomplete decode')
    return dict(bytes=report['bytes'], sha256=report['sha256'], coded=video['sample_count'],
                presented=video['presented_count'], pcm_frames=audio['sample_count'],
                distinct_idrs=video['distinct_idr_pixels'])


def contrast(rows, trace, settings, medium):
    """Report where a negative ended. No counterfactual or hardware diagnosis."""
    require(not any(row[0] in ('probe_error', 'request', 'admit', 'start', 'enqueue', 'stop', 'moov')
                    for row in rows), 'not a pre-request negative')
    require(not any(row[0] in ('probe_error', 'trigger', 'before_request', 'admit', 'accepted', 'finished')
                    for row in trace), 'unexpected upper activity')
    require(['gate', 1, 1, 1] in rows, 'no movie gate')
    slot = {'record': [5, FREE], 'absent': [1, 0], 'unformatted': [3, 0], 'full': [5, 0]}[medium]
    slots = [r[2:] for r in rows if r[:2] == ['slot', 0]]
    require(slots and all(pair == slot for pair in slots), 'wrong slot or free space')
    verify_transport(trace)
    post = trace[trace.index(exactly(trace, 'handler'))+1:]
    probes = [r for r in post if r[0] in ('ready', 'convert', 'fields', 'selector', 'profile')]
    require(probes, 'no state after classification')
    state = probes[-1][2]
    require(all(state[hex(k)] == v for k, v in settings), 'saved readback')
    require(state['sink'] == 1, 'missing classified sink')
    return dict(stop='no_upper_request', slot=slot, last_probe=probes[-1][0],
                live=[state[k] for k in ('0x161e','0x1620','0x16a5','0x1688','0x16bf','0x1906')],
                transition=[row[1] for row in post if row[0] == 'transition'])


def uhd_mismatch(path):
    """Diagnose the fixed-FHD model, do not relax the normal MOV reader."""
    data = path.read_bytes()
    moov = one(boxes(data), 'moov')
    def video_entries():
        for track in boxes(data, moov.body, moov.end):
            if track.kind != 'trak':
                continue
            media = _child(data, track, 'mdia')
            handler = _child(data, media, 'hdlr')
            if data[handler.body+8:handler.body+12] != b'vide':
                continue
            table = _child(data, _child(data, media, 'minf'), 'stbl')
            yield _child(data, _child(data, table, 'stsd'), 'avc1', skip=8)
    entry, = video_entries()
    declared = struct.unpack_from('>HH', data, entry.body+24)
    avcc = _child(data, entry, 'avcC', skip=78)
    require(declared == (3840, 2160) and data[avcc.body:avcc.end] == AVCC, 'unexpected UHD or SPS')
    stream, = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-ignore_editlist', '1', '-select_streams', 'v:0',
        '-count_frames', '-show_entries', 'stream=codec_name,width,height,pix_fmt,nb_read_frames,nb_frames',
        '-of', 'json', str(path)]))['streams']
    require((stream['codec_name'], stream['width'], stream['height'], stream['pix_fmt']) ==
            ('h264', 1920, 1080, 'yuv420p') and int(stream['nb_read_frames']) == int(stream['nb_frames']) > 0,
            'not the fixed-FHD model mismatch')
    return dict(sample_entry=declared, decoder=stream, file_sha256=sha256(data).hexdigest(),
                geometry='FAIL', scope='negative control only; not a UHD movie')


def check(root, log, *, negative=False, depth=10, uhd=False):
    if not __debug__:
        raise ValueError('require assertions in the FAT/MOV readers')
    fixture = json.loads((root/'fixture.json').read_text())
    medium = fixture['medium']
    require(medium in ('record', 'absent', 'unformatted', 'full'), 'unknown media')
    folder = root/medium
    run = json.loads((folder/'run.json').read_text())
    build, arm, observer = (fixture[k] for k in ('build', 'arm', 'observer'))
    require(fixture['case'] == run['case'] == medium and run['keys'] == RECORD, 'guest input')
    if negative:
        settings = list(map(tuple, fixture['settings']))
        require(arm in ('late', 'full') and settings in [request(size, bit, tone)
                for size in (1, 2) for bit in (8, 10) for tone in ('off','nlog','hlg')], 'unsupported input')
    else:
        if uhd:
            depth = 8
        settings = request(2 if uhd else 1, depth, 'off')
        require(medium == 'record' and fixture['settings'] == list(map(list, settings))
                and (uhd or depth == 10 or arm == 'late'), 'not the controlled 30p Off input')
    require(run['pin'] == fixture['pin'] == PIN and run['build'] == build
            and run['master'] == fixture['master'] == MASTERS[build], 'unknown guest')
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        size = graph.Graph(graph.ROOT).nodes['claim.nikon-ddc']['runs'][build]['size']
        require(sha256(flash.read(size)).hexdigest() == MASTERS[build], 'embedded master')
    lines = log.read_text().splitlines()
    cases = ['Case: ' + build + ' ' + name for name in ('defaults', medium)]
    require([line for line in lines if line.startswith('Case: ')] == cases, 'incomplete or mixed log')
    start = lines.index(cases[1])
    require('  VTIME-END' in lines[:start], 'incomplete defaults')
    text = '\n'.join(lines[start:])
    require('VTIME-AT 34' in text and 'VTIME-END' in text and 'VTIME-ERROR' not in text, 'short boot')
    require(re.findall(r'expeed6.keys: movie-record down at ([0-9.]+) s', text) ==
            ['25.000', '28.000'] and 'expeed6.keys: photo/movie selector -> 1' in text, 'missing timed keys')
    require(json.loads(next(line for line in reversed(lines) if line.startswith('{"arm"'))) == fixture,
            'log belongs to another fixture')
    if arm in ('late', 'full'):
        edges = re.findall(r'^LAB-HPD .*$', text, re.M)
        require(edges == (['LAB-HPD 1 22000'] if arm == 'late' else []), 'edge timing')
        reads = re.findall(r'^LAB-DDC-READ (\w+) (\d+) (\d+)$', text, re.M)
        require(reads == [(f'{8*i:02x}', str(i+1), str(8*(i+1))) for i in range(32)], 'DDC offsets')
    else:
        require('LAB-' not in text, 'unexpected cable event')
    rows = [json.loads(s) for s in (folder/'events.jsonl').read_text().splitlines()]
    require(rows == run['events'], 'changed guest events')
    trace = [json.loads(s) for s in (folder/'ddc.jsonl').read_text().splitlines()]
    result = dict(build=build, arm=arm, observer=observer, binary=fixture['binary'],
                  host='FAIL' if fixture.get('quit_resets') else 'PASS', guest='PASS')
    if negative:
        require(run['files'] == [] and not list(folder.glob('*.MOV')), 'MOV in negative')
        return dict(result, settings=settings, medium=medium,
                    **contrast(rows, trace, settings, medium))
    pointer = verify_flow(rows, build)
    count = verify_live(trace, build, arm, observer, settings, pointer)
    movie, = folder.glob('*.MOV')
    require(run['files'] == [['DSC_0001.MOV', movie.stat().st_size]] and movie.name == 'DSC_0001.MOV',
            'extracted movie')
    check_card(folder/'card.img', movie)
    return dict(result, requested_depth=depth, active_conversions=count,
                movie=uhd_mismatch(movie) if uhd else verify_fhd(inspect_movie(movie)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('log', type=Path, help='combined stdout/stderr of run_nikon_ddc capture')
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--negative', action='store_true', help='require classified, pre-request stop')
    options.add_argument('--uhd-mismatch', action='store_true', help='require UHD8/FHD SPS mismatch')
    options.add_argument('--depth', type=int, choices=(8, 10), default=10, help='positive FHD30 Off request')
    args = parser.parse_args()
    print(json.dumps(check(args.capture, args.log, negative=args.negative, depth=args.depth,
                           uhd=args.uhd_mismatch), sort_keys=True))
