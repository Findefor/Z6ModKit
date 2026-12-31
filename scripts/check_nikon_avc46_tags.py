"""Read-only stage 46 file audit. Requires the independently checked session ledger."""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess

import w8_recorded_mov as mov
from verify_movie_file import boxes, one


BASE = 0x10020000
MASTERS = {
    'C1.70': 'bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4',
    'C1.62': 'cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b',
}
Y = 1920 * 1080


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def color(payload):
    kind = payload[:4]
    require((kind, len(payload)) in ((b'nclc', 10), (b'nclx', 11)), 'colr format')
    if kind == b'nclx':
        require(not payload[10] & 127, 'reserved nclx bits')
    return dict(kind=kind.decode(), triplet=struct.unpack_from('>HHH', payload, 4),
                full_range=bool(payload[10] & 128) if kind == b'nclx' else None)


def parameters(raw):
    """Only the model's single SPS/PPS, no extensions or alternate NAL framing."""
    require(raw[:1] == b'\x01' and raw[4:6] == b'\xff\xe1', 'avcC header')
    end = 8 + int.from_bytes(raw[6:8], 'big')
    sps = raw[8:end]
    require(raw[end:end+1] == b'\x01' and len(raw) >= end+3, 'PPS count')
    pps = raw[end+3:]
    require(len(pps) == int.from_bytes(raw[end+1:end+3], 'big')
            and sps[:4] == b'\x67' + raw[1:4] and pps[:1] == b'\x68', 'parameter sets')
    bits = mov.Bits(sps[4:])
    require(raw[1:4] == b'\x64\x00\x28'
            and [bits.ue() for _ in range(4)] == [0, 1, 0, 0]
            and bits.get(2) == 0, 'High 4:2:0 8-bit')
    require([bits.ue() for _ in range(4)] == [0, 0, 4, 1]
            and bits.get(1) == 0 and [bits.ue(), bits.ue()] == [119, 67]
            and bits.get(3) == 7 and [bits.ue() for _ in range(4)] == [0, 0, 0, 4],
            'frame geometry or POC')
    vui = bits.get(1)
    if vui:
        require(bits.get(2) == 0 and bits.get(1) == 0, 'unsupported video signal')
        require(bits.get(6) == 0, 'unsupported VUI')
    bits.trailing()
    bits = mov.Bits(pps[1:])
    require([bits.ue(), bits.ue(), bits.get(2), bits.ue(), bits.ue(), bits.ue()] ==
            [0, 0, 0, 0, 0, 0] and bits.get(3) == 0
            and [bits.ue() for _ in range(3)] == [0, 0, 0] and bits.get(3) == 4, 'PPS syntax')
    bits.trailing()
    require(raw == mov.AVCC, 'unexpected avcC')
    return dict(sps=sps.hex(), pps=pps.hex(), vui=bool(vui), video_signal=None,
                full_range=None, triplet=None)


def tags(payload):
    """Preserve raw fields, including unknown private types; never guess their meaning."""
    widths = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 8: 2, 9: 4, 10: 8}
    fields = {}
    pos = 0
    while pos < len(payload):
        key, kind, count = struct.unpack_from('>IHH', payload, pos)
        pos += 8
        require(kind in widths and count and f'{key:08x}' not in fields, 'NCTG field')
        end = pos + widths[kind]*count
        require(end <= len(payload), 'truncated NCTG')
        fields[f'{key:08x}'] = [kind, count, payload[pos:end].hex()]
        pos = end
    return fields


def metadata(data):
    moov = one(boxes(data), 'moov')
    ncdt = mov._child(data, mov._child(data, moov, 'udta'), 'NCDT')
    children = list(boxes(data, ncdt.body, ncdt.end))
    require(len({b.kind for b in children}) == len(children), 'duplicate NCDT child')
    header = one(children, 'NCHD')
    require(data[header.body:header.end].startswith(b'Nikon\0'), 'Nikon signature')
    nctg = one(children, 'NCTG')
    tracks = (b for b in boxes(data, moov.body, moov.end) if b.kind == 'trak')
    for track in tracks:
        mdia = mov._child(data, track, 'mdia')
        handler = mov._child(data, mdia, 'hdlr')
        if data[handler.body+8:handler.body+12] == b'vide':
            stbl = mov._child(data, mov._child(data, mdia, 'minf'), 'stbl')
            avc = mov._child(data, mov._child(data, stbl, 'stsd'), 'avc1', skip=8)
            entries = list(boxes(data, avc.body+78, avc.end))
            require(len(entries) == 2, 'unexpected avc1 children')
            colr, config = one(entries, 'colr'), one(entries, 'avcC')
            return dict(colr=color(data[colr.body:colr.end]),
                        avcC=parameters(data[config.body:config.end]),
                        ncdt={b.kind: b.end-b.body for b in children},
                        fields=tags(data[nctg.body:nctg.end]))
    raise ValueError('missing video')


def check_planes(frame, sample):
    require(len(frame) == Y*3//2, 'truncated NV12')
    planes = (frame[:Y], frame[Y::2], frame[Y+1::2])
    require(sha256(b''.join(planes)).hexdigest() == sample['sha256']
            and sha256(frame[Y:]).hexdigest() == sample['nv12_chroma_sha256'], 'Y/Cb/Cr mismatch')
    return planes


def source(sample, proof, clip, boot, frame):
    """Check all IDRs, including the hidden first reference used by shown P skips."""
    index = sample['index'] - 1
    event = clip['timeline'][index]
    times = clip['times']
    require(proof['index'] == index and proof['boot'] == boot
            and proof['load'] == event['ns'] and event['sample'] == index+1
            and event['kind'] == 'I_PCM' and event['presented'] == sample['presented']
            and proof['idr_presented'] == sample['presented']
            and times['start'] < proof['load'] < clip['closing']['fs_close'], 'foreign IDR/session')
    require(len(frame) == Y*3//2 and sha256(frame).hexdigest() == proof['digest'], 'NV12 input')
    planes = check_planes(frame, sample)
    require(type(proof['verified']) is bool, 'invalid source status')
    if proof['verified']:
        require(proof['mode'] == 10 and proof['instance'] == clip['registration']['publish']
                and proof['profile'] == clip['color']['profile']
                and times['start'] < proof['raw_ns'] < proof['load'] < times['key']
                and proof['raw_sha'], 'foreign producer')
    return dict(index=index+1, presented=sample['presented'], shown=proof['shown'],
                verified=proof['verified'], raw=proof['raw'], raw_sha=proof.get('raw_sha'),
                exposure=proof.get('exposure'),
                ranges=[[min(plane), max(plane)] for plane in planes],
                distinct_chroma=planes[1] != planes[2])


def decode(path, video, ignore_edits):
    """Check the decoder's unfiltered native planar bytes on both edit paths."""
    samples = video['samples']
    expected = [samples[s['reference_idr']-1]['sha256'] for s in samples
                if ignore_edits or s['presented']]
    command = ['ffmpeg', '-v', 'error', '-xerror', '-ignore_editlist', str(int(ignore_edits)),
               '-i', str(path), '-map', '0:v:0', '-vsync', '0', '-threads', '1',
               '-pix_fmt', '+yuv420p', '-f', 'rawvideo', 'pipe:1']
    with subprocess.Popen(command, stdout=subprocess.PIPE) as runner:
        try:
            for digest in expected:
                frame = runner.stdout.read(Y*3//2)
                require(len(frame) == Y*3//2 and sha256(frame).hexdigest() == digest,
                        'decoder picture mismatch')
            require(not runner.stdout.read(1) and runner.wait() == 0, 'extra picture or decoder failure')
        finally:
            if runner.poll() is None:
                runner.kill()
    return len(expected)


def timeline(data, samples, clip):
    for sample, event in zip(samples, clip['timeline']):
        start = sample['pos']
        _, nal = mov._nal_parts(data[start:start+sample['size']])
        require(event['sample'] == sample['index'] and event['kind'] == sample['kind']
                and event['presented'] == sample['presented']
                and event['source_read'] == sample['reference_idr']
                and event['slice'] == sha256(nal).hexdigest()
                and clip['times']['start'] < event['ns'] < clip['closing']['fs_close'],
                'foreign VCL or reference')


def inspect(path, inputs, clip, boot, expected):
    data = path.read_bytes()
    media = clip['media']
    require(media['status'] == 'PASS' and sha256(data).hexdigest() == expected == media['sha256'],
            'unsealed MOV')
    report = mov.inspect_structure(data)
    video, audio = report['video'], report['audio']
    samples = video['samples']
    require(video['timescale'] == 30000 and video['stts'] == [(len(samples), 1001)]
            and video['edited_out_indices'] == [1] and video['sync'] == media['stss']
            and len(samples) == len(clip['timeline']) == media['coded']
            and video['presented_count'] == media['presented'], 'presentation mismatch')
    require((audio['channels'], audio['depth'], audio['sample_rate']) == (2, 16, 48000),
            'PCM format')
    delta = Fraction(audio['sample_count']) - Fraction(len(samples)*1001*48000, 30000)
    require(str(delta) == media['pcm_delta_frames'] and audio['sample_count'] == media['pcm_frames']
            and video['ctts_counted'] == media['ctts']['assigned'], 'clock mismatch')
    timeline(data, samples, clip)
    sources = clip['sources']
    require([s['index']+1 for s in sources] == video['sync'], 'missing or extra IDR')
    rows = []
    for proof in sources:
        index = proof['index']
        row = source(samples[index], proof, clip, boot, (inputs/f'input-{index}.bin').read_bytes())
        require(row['shown'] == sum(s['presented'] and s['reference_idr'] == index+1 for s in samples),
                'incorrect visible reference count')
        rows.append(row)
    require([r['raw'] for r in rows if r['verified'] and r['shown']] == clip['visible_sources'],
            'visible source mismatch')
    return result(path, data, video, rows, delta, clip['color']['profile'])


def result(path, data, video, rows, delta, profile):
    probe = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
        'stream=pix_fmt,color_range,color_space,color_transfer,color_primaries', '-of', 'json', str(path)]))
    stream, = probe['streams']
    return dict(profile=profile, metadata=metadata(data), probe=stream, idrs=rows,
                coded=decode(path, video, True), shown=decode(path, video, False),
                assigned=video['ctts_counted'], pcm_delta=str(delta), scene_sync='UNVERIFIED')


def audit(folder, master, boot):
    ledger = json.loads((folder/'report.json').read_text())
    fixture = json.loads((folder/'fixture.json').read_text())
    build = ledger['build']
    image = master.read_bytes()
    require(mov.SPS not in image, 'model SPS in ROM')
    require(sha256(image).hexdigest() == MASTERS[build] == fixture['master']
            and fixture['build'] == build, 'foreign master')
    with (folder/'points.log').open('rb') as log:
        seal = sha256()
        for block in iter(lambda: log.read(1024*1024), b''):
            seal.update(block)
    require(seal.hexdigest() == ledger['boot'] == boot, 'foreign boot')
    clips = ledger['clips']
    require([c['color']['profile'] for c in clips] == ['nlog', 'nlog', 'off'], 'wrong sequence')
    for first, later in zip(clips, clips[1:]):
        require(max(first['closing']['close'], first['registration']['release'])
                < later['registration']['f1'], 'overlapping sessions')
    reports = []
    for n, (clip, name) in enumerate(zip(clips, ('aux', 'second', 'third')), 1):
        path = folder/f'DSC_{n:04d}.MOV'
        require(clip['build'] == build, 'foreign build')
        reports.append(inspect(path, folder/name, clip, boot, fixture['final'][path.name]))
    constants = {}
    for value in (b'nclc\0\1\0\1\0\1', b'nclx\0\1\0\1\0\1\x80'):
        require(image.count(value) == 1, 'ambiguous ROM constant')
        constants[value[:4].decode()] = hex(BASE+image.index(value))
    return dict(build=build, constants=constants, clips=reports, comparison=compare(reports))


def compare(reports):
    """Report differences, not an inferred profile from a counter or a private field."""
    first = reports[0]['metadata']
    changed = set()
    for report in reports[1:]:
        other = report['metadata']
        require(other['avcC'] == first['avcC'] and other['colr'] == first['colr'],
                'changed color or AVC headers')
        fields = first['fields']
        changed.update(k for k in fields.keys() | other['fields'].keys()
                       if fields.get(k) != other['fields'].get(k))
    return dict(changed_nctg=sorted(changed))


def menu_choice(folder, build, choice, keys, panels):
    from check_nikon_menu import MODULE, PANEL, expected_events, keys as check_keys
    from run_nikon_menu import schedule

    recipe, times, _ = schedule('triple')
    recipe = recipe.split(',r@42,')[0]
    if choice == 'Off':
        recipe = recipe.replace('up@29.8,', 'right@29.8,')
    check_keys(keys, recipe)
    require([int(p[1]) for p in panels] == [round(1000*t) for t in times if t < 42],
            'missing panel checkpoints')
    module, size = MODULE[build]
    require((folder/'guest.sha').read_text().split()[0] == module and size == 1251,
            'unexpected guest module')
    plan = expected_events(int(build == 'C1.62'))[:7]
    on = choice == 'On'
    if not on:
        plan[-1] = [4, 0x27e, 0, 0, 0, 0, 0xd1]
    observed = {}
    for _, stamp, rgb, digest in panels:
        if stamp not in ('30900', '37500', '41500'):
            continue
        path = folder/f'screen-{stamp}'
        packet = path.with_suffix('.txt').read_bytes()
        pixels = subprocess.check_output(['ffmpeg', '-nostdin', '-loglevel', 'error', '-i',
                                          path.with_suffix('.png'), '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'])
        require(sha256(packet).hexdigest() == digest and sha256(pixels).hexdigest() == rgb
                and len(pixels) == 1024*682*3, 'screen not bound to this run')
        words = [[int(v, 16) for v in row.split()] for row in packet.decode().splitlines()]
        require(words[4] == [0] and words[5] == [int(on), 7] and words[6] == sum(plan, []),
                'unconfirmed choice')
        observed[stamp] = words[-1]
        if stamp == '30900':
            require(rgb == PANEL[30900 if on else 27300], 'wrong visible parent value')
    require(observed['37500'] == [3, 1] and observed['41500'] == [0, 0], 'missing recording or release')


def points_seal(manifest):
    # A passive sidecar may precede the primary trace. Never accept its
    # digest in place of points.log or select among duplicate entries.
    matches = []
    for line in manifest.splitlines():
        digest, name = line.split(maxsplit=1)
        if Path(name).name == 'points.log':
            matches.append(digest)
    require(len(matches) == 1, 'missing or duplicated primary boot seal')
    return matches[0]


def first_take(folder, master, boot, choice):
    # This arm has no stage-45 ownership ledger. Bind only the recorded AVC
    # taps, not RAW provenance, using the existing single-session checker.
    from check_nikon_menu_media import check_card
    from check_nikon_session_media import trace

    fixture = json.loads((folder/'fixture.json').read_text())
    build = fixture['build']
    require(sha256(master.read_bytes()).hexdigest() == MASTERS[build] == fixture['master'],
            'foreign master')
    check_card(folder, fixture, 1)
    path = folder/'DSC_0001.MOV'
    data = path.read_bytes()
    report = mov.inspect_structure(data)
    video, audio = report['video'], report['audio']
    samples = video['samples']
    require(video['timescale'] == 30000 and video['stts'] == [(len(samples), 1001)]
            and video['edited_out_indices'] == [1], 'unexpected presentation')
    require((audio['channels'], audio['depth'], audio['sample_rate']) == (2, 16, 48000),
            'PCM format')
    delta = Fraction(audio['sample_count']) - Fraction(len(samples)*1001*48000, 30000)
    lines, keys, panels = [], [], []
    seal = sha256()
    with (folder/'points.log').open('rb') as log:
        for line in log:
            seal.update(line)
            if line.startswith((b'TP ', b'DI ', b'VF ', b'PX ')):
                if line.startswith(b'DI ') or line.split(maxsplit=3)[2] in (b'sync', b'nal', b'read'):
                    lines.append(line.decode().strip())
            elif line.startswith(b'expeed6.keys:'):
                keys.append(line.decode().strip())
            elif line.startswith(b'PANEL45 '):
                panels.append(line.decode().split())
    require(seal.hexdigest() == boot and boot == points_seal((folder/'boot.sha').read_text()),
            'foreign boot')
    menu_choice(folder, build, choice, keys, panels)
    nals = [(int(row[1]), row[-1]) for row in map(str.split, lines) if row[0] == 'VF']
    taps, loads = trace(lines, nals, False)
    require(len(samples) == len(nals), 'unpublished or missing VCL')
    rows = []
    for i, sample in enumerate(samples):
        start = sample['pos']
        _, nal = mov._nal_parts(data[start:start+sample['size']])
        require(sha256(nal).hexdigest() == nals[i][1]
                and sample['reference_idr'] == i-i%15+1, 'wrong VCL or reference')
        if sample['kind'] != 'I_PCM':
            continue
        frame = (folder/'aux'/f'input-{i}.bin').read_bytes()
        require(taps[i][-1] == sha256(frame).hexdigest()
                and loads[i] == ['PX', str(nals[i][0]//10**6), 'read', str(i), *taps[i][3:6],
                                 '0', '0', sha256(frame[:Y]).hexdigest(), sha256(frame[Y:]).hexdigest()],
                'wrong PX input')
        planes = check_planes(frame, sample)
        rows.append(dict(index=i+1, presented=sample['presented'], verified=False,
                         ranges=[[min(plane), max(plane)] for plane in planes]))
    return dict(build=build, keys=keys, panels=panels, clip=result(path, data, video, rows, delta, choice))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run with assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('master', type=Path)
    parser.add_argument('--boot', required=True)
    parser.add_argument('--first', choices=('On', 'Off'), help='one cold first take, no producer ledger')
    args = parser.parse_args()
    if args.first:
        output = first_take(args.folder, args.master, args.boot, args.first)
    else:
        output = audit(args.folder, args.master, args.boot)
    print(json.dumps(output, sort_keys=True))
