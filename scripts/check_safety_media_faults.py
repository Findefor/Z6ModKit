"""L1 host-only media cuts on private copies of the two C1.70 #50 FAT32 images."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import NamedTuple

from w8_recorded_mov import inspect_structure

ROOT = Path(__file__).resolve().parents[1]
TRACE = ROOT/'docs/experiments/safety-media-faults.json'
IMAGE = 'z6modkit-qemu-run:663416a2'
ENTRY = '::/DCIM/100NZ6_2/DSC_0001.MOV'
SIZE, LENGTH, BASE = 1 << 30, 16235601, 4194304
OFFSET, UNIT = 14179328, 1024
PINS = {
    'direct': ('4ee04092c7091f2681f69f59e1959505e6bd77ac3f1f7050182603cc67da2725',
               'af8e678f97a386a13258a33266dd681cf7c5081c05e9042f74061451a79f2831'),
    'inverse': ('abcf8f146afbc99acbfdb921dbc15cb9f5b830eb0f188b5c57b0c103488b1289',
                '559fde0ed7f7d5c2143c8e1c79a3a6b124a6c8bab9d13b0a068a88120541b93c'),
}


class Trial(NamedTuple):
    name: str
    start: str  # pristine control, prepared block, or the exact preceding closed image
    reported: int
    transfer: int
    close: int
    expected: str


# -1 represents a synthetic error, not a Nikon return code. None of these
# outcomes is inferred from IIP, QMP, the FAT directory, or the MOV itself.
TRIALS = (
    Trial('retain_file', 'direct', 1024, 0, 0, 'direct'),
    Trial('refused', 'seed', -1, 0, 0, 'stale'),
    Trial('false_success', 'seed', 1024, 0, 0, 'stale'),
    Trial('short', 'seed', 512, 512, 0, 'mixed'),
    Trial('short_success', 'seed', 1024, 512, 0, 'mixed'),
    Trial('commit', 'seed', 1024, 1024, 0, 'inverse'),
    Trial('close_before_flush', 'seed', 1024, 0, -1, 'stale'),
    Trial('retry_no_transfer', 'reopen', 1024, 0, 0, 'stale'),
    Trial('close_mid_flush', 'seed', 1024, 512, -1, 'mixed'),
    Trial('retry_full', 'reopen', 1024, 1024, 0, 'inverse'),
    Trial('close_after_flush', 'seed', 1024, 1024, -1, 'inverse'),
    Trial('repeat_full', 'reopen', 1024, 1024, 0, 'inverse'),
    Trial('directory_cut', 'seed', 1024, 1024, 0, 'short_eof'),
    Trial('fat2_end', 'seed', 1024, 1024, 0, 'split_fat'),
)


def digest(data):
    return sha256(data).hexdigest()


def image_hash(path, restore=None):
    """Also hash a virtual undo: catch stray changes anywhere, including slack."""
    assert path.stat().st_size == SIZE
    actual, original = sha256(), sha256()
    with path.open('rb') as f:
        for pos in range(0, SIZE, 4 << 20):
            buf = f.read(4 << 20)
            assert len(buf) == 4 << 20
            actual.update(buf)
            if restore:
                off, prior = restore
                if pos <= off < pos+len(buf):
                    n = off-pos
                    assert n+len(prior) <= len(buf)
                    buf = buf[:n]+prior+buf[n+len(prior):]
                original.update(buf)
    if restore:
        assert original.hexdigest() == PINS['inverse'][0], 'unexpected image change'
    return actual.hexdigest()


def little(data, offset, size=4):
    return int.from_bytes(data[offset:offset+size], 'little')


def walk(card, fat, start, cluster, root):
    """Resolve the 8.3 path and chain independently for each allocation table."""
    def chain(number):
        seen = set()
        while number < 0xffffff8:
            assert 2 <= number < len(fat)//4 and number not in seen
            seen.add(number)
            pos = start+(number-2)*cluster
            card.seek(pos)
            data = card.read(cluster)
            assert len(data) == cluster
            yield number, pos, data
            number = little(fat, 4*number) & 0xfffffff

    number = root
    for name in (b'DCIM       ', b'100NZ6_2   ', b'DSC_0001MOV'):
        entries = []
        for _, pos, data in chain(number):
            for i in range(0, cluster, 32):
                row = data[i:i+32]
                if not row[0]:
                    break
                if row[:11] == name and not row[11] & 8:
                    entries.append((pos+i, row))
            else:
                continue
            break
        assert len(entries) == 1
        entry, row = entries[0]
        assert bool(row[11] & 16) == (name != b'DSC_0001MOV')
        number = little(row, 26, 2) | (little(row, 20, 2) << 16)
    blocks = list(chain(number))
    raw = b''.join(data for _, _, data in blocks)
    length = little(row, 28)
    assert len(raw)-cluster < length <= len(raw)
    return entry+28, length, [(num, pos) for num, pos, _ in blocks], raw


def layout(path):
    with path.open('rb') as f:
        mbr = f.read(512)
        assert little(mbr, 454)*512 == BASE and mbr[510:] == b'\x55\xaa'
        f.seek(BASE)
        boot = f.read(512)
        cluster = 512*boot[13]
        start = BASE+512*little(boot, 14, 2)
        span = 512*little(boot, 36)
        assert (little(boot, 11, 2), cluster, boot[16], span) == (512, 4096, 2, 1044480)
        f.seek(start)
        fats = f.read(span), f.read(span)
        first, second = [walk(f, fat, start+2*span, cluster, little(boot, 44)) for fat in fats]
        assert first == second, 'FAT paths or payloads disagree'
        eof, length, blocks, raw = first
        index, within = divmod(OFFSET, cluster)
        assert within+UNIT == cluster
        block = blocks[index][1]+within
        last = 4*blocks[-1][0]
        assert little(fats[0], last) & 0xfffffff >= 0xffffff8
        delta = [i for i, (a, b) in enumerate(zip(*fats)) if a != b]
        assert not delta or delta == [last]
        return dict(block=block, eof=eof, fat2_end=start+span+last, clusters=len(blocks)), \
            [digest(fat) for fat in fats], length, raw[:LENGTH]


def decode(movie, data):
    """Strict video and a separate untrimmed audio extraction from the visible file."""
    movie.write_bytes(data)
    command = ['ffmpeg', '-v', 'error', '-ignore_editlist', '1', '-i', movie]
    video = subprocess.check_output(command+['-xerror', '-map', '0:v:0', '-vsync', '0', '-threads', '1',
                                            '-pix_fmt', 'yuv420p', '-f', 'framehash', '-hash', 'sha256', '-'])
    pictures = [s.rsplit(',', 1)[-1].strip() for s in video.decode().splitlines() if not s.startswith('#')]
    assert len(pictures) == 51 and all(re.fullmatch('[a-f0-9]{64}', h) for h in pictures)
    assert pictures[48:] == [pictures[48]]*3
    audio = subprocess.check_output(command+['-map', '0:a:0', '-c:a', 'copy', '-f', 's16le', '-'])
    if len(data) == LENGTH:
        info = inspect_structure(data)
        track = info['video']
        assert track['sync'] == [1, 13, 25, 37, 49] and track['p_skip_count'] == 46
        assert [row['sha256'] for row in track['samples']] == pictures
        sample = track['samples'][48]
        assert (sample['pos'], sample['size']) == (13062749, 3149776)
        assert sample['pos'] <= OFFSET < OFFSET+UNIT <= sample['pos']+sample['size']
        assert info['mdat']['end'] == LENGTH and len(audio) == 391680
    else:
        assert len(data) == LENGTH-UNIT and len(audio) == 391680-UNIT
        try:
            inspect_structure(data)
        except AssertionError:
            pass
        else:
            raise AssertionError('short mdat accepted')
    frame = subprocess.check_output(command+['-xerror', '-map', '0:v:0', '-vf', r'select=eq(n\,48)',
                                             '-frames:v', '1', '-pix_fmt', 'yuv420p', '-f', 'rawvideo', '-'])
    assert len(frame) == 3110400 and digest(frame) == pictures[48]
    return pictures, audio, frame


def classify(prior, current, raw, length, mirrored):
    """Classify by bytes only: no caller status or expected arm available here."""
    if not mirrored:
        assert length == LENGTH and raw == current
        return 'split_fat'
    if length != LENGTH:
        assert length == LENGTH-UNIT and raw == current
        return 'short_eof'
    if raw == prior:
        return 'direct'
    if raw == current:
        return 'inverse'
    for label, cut in [('stale', OFFSET), ('mixed', OFFSET+512)]:
        if raw == current[:cut]+prior[cut:OFFSET+UNIT]+current[OFFSET+UNIT:]:
            return label
    raise AssertionError('unexpected byte pattern')


def readback(folder, movie, sources, geometry, cache):
    """Reopen only a closed private image. mcopy sees a read-only mount of this directory."""
    path = folder/'test.img'
    observed, hashes, length, raw = layout(path)
    assert observed == geometry
    visible = subprocess.check_output([
        'docker', 'run', '--network=none', '--pull=never', '--rm', '-v', f'{folder}:/card:ro',
        IMAGE, 'mcopy', '-i', f'/card/test.img@@{BASE}', ENTRY, '-'])
    assert visible == raw[:length] and len(visible) == length
    prior, current = sources['direct'], sources['inverse']
    state = classify(prior, current, raw, length, hashes[0] == hashes[1])
    undo = None
    if state in ('stale', 'mixed'):
        undo = geometry['block'], current[OFFSET:OFFSET+UNIT]
    if state == 'short_eof':
        undo = geometry['eof'], LENGTH.to_bytes(4, 'little')
    if state == 'split_fat':
        with path.open('rb') as f:
            f.seek(geometry['fat2_end']-1044480)
            undo = geometry['fat2_end'], f.read(4)
    image = image_hash(path, undo)
    if not undo:
        assert image == PINS[state][0]
    key = digest(visible)
    if key not in cache:
        cache[key] = decode(movie, visible)
    frames, audio, _ = cache[key]
    return state, dict(image=image, fat=hashes, bytes=length, chain=digest(raw), mcopy=key,
                sector_delta=[sum(a != b for a, b in zip(raw[i:i+512], current[i:i+512]))
                              for i in (OFFSET, OFFSET+512)],
                video_sha256=digest(''.join(frames).encode()), idr49=frames[48],
                decoded=len(frames), pcm_bytes=len(audio), pcm_sha256=digest(audio))


def private(direct, inverse):
    paths = dict(direct=direct, inverse=inverse)
    sources = {}
    for key, root in paths.items():
        data = (root/'DSC_0001.MOV').read_bytes()
        assert len(data) == LENGTH and digest(data) == PINS[key][1], f'wrong {key} movie'
        assert image_hash(root/'card.img') == PINS[key][0], f'wrong {key} card'
        sources[key] = data
    prior, current = sources['direct'], sources['inverse']
    assert prior[13062749:OFFSET+376] == current[13062749:OFFSET+376]
    assert prior[OFFSET+376] != current[OFFSET+376]
    states, cache, rows = {}, {}, []
    with tempfile.TemporaryDirectory(dir=ROOT/'work') as tmp:
        folder = Path(tmp)/'copy'
        folder.mkdir()
        path, movie = folder/'test.img', Path(tmp)/'reader.mov'

        def clone(key):
            if path.exists():
                path.unlink()
            source = paths[key]/'card.img'
            if sys.platform == 'darwin':
                subprocess.run(['cp', '-c', source, path], check=True)
            else:
                shutil.copyfile(source, path)
            assert not path.samefile(source)

        for key in PINS:
            clone(key)
            geometry = layout(path)[0]
            state, states[key] = readback(folder, movie, sources, geometry, cache)
            assert state == key
        block = geometry['block']
        for case in TRIALS:
            if case.start != 'reopen':
                clone('direct' if case.start == 'direct' else 'inverse')
            else:
                assert image_hash(path) == states[rows[-1]['observed']]['image']
            with path.open('r+b') as out:
                if case.start == 'seed':
                    out.seek(block)
                    assert out.write(prior[OFFSET:OFFSET+UNIT]) == UNIT
                out.seek(block)
                before = out.read(UNIT)
                if case.name == 'retry_full':
                    assert before == current[OFFSET:OFFSET+512]+prior[OFFSET+512:OFFSET+UNIT]
                else:
                    assert before == (current if case.name == 'repeat_full' else prior)[OFFSET:OFFSET+UNIT]
                out.seek(block)
                assert out.write(current[OFFSET:OFFSET+case.transfer]) == case.transfer
                if case.name == 'directory_cut':
                    out.seek(geometry['eof'])
                    assert out.write((LENGTH-UNIT).to_bytes(4, 'little')) == 4
                if case.name == 'fat2_end':
                    out.seek(geometry['fat2_end'])
                    end = out.read(4)
                    out.seek(geometry['fat2_end'])
                    assert out.write(bytes([end[0] ^ 1])+end[1:]) == 4
            state, observed = readback(folder, movie, sources, geometry, cache)
            assert state == case.expected and states.setdefault(state, observed) == observed
            rows.append(dict(name=case.name, start=case.start, reported=case.reported,
                             transfer=case.transfer, close=case.close, observed=state))
        target, sound, image = cache[PINS['inverse'][1]]
        for label, obs in states.items():
            frames, audio, frame = cache[obs['mcopy']]
            obs['idr49_changed_yuv'] = [sum(x != y for x, y in zip(frame[a:b], image[a:b]))
                                        for a, b in ((0, 2073600), (2073600, 2592000), (2592000, 3110400))]
            if label in ('stale', 'mixed'):
                at = 399*1920+(208 if label == 'stale' else 224)
                stop = 399*1920+240
                assert frame[:at] == image[:at] and frame[stop:] == image[stop:]
                assert frame[at:stop] == cache[PINS['direct'][1]][2][at:stop]
            obs['changed_pictures'] = [i for i, (x, y) in enumerate(zip(frames, target), 1) if x != y]
            assert audio == sound[:len(audio)]
    for key, root in paths.items():
        assert image_hash(root/'card.img') == PINS[key][0]
        assert digest((root/'DSC_0001.MOV').read_bytes()) == PINS[key][1]
    return dict(geometry=geometry, states=states, trials=rows)


def validate(report):
    """Relationships in the public witness, not authentication of a private image."""
    assert report['geometry'] == dict(block=20409344, eof=6320220, fat2_end=5270960, clusters=3964)
    states = report['states']
    assert set(states) == {'direct', 'inverse', 'stale', 'mixed', 'short_eof', 'split_fat'}
    assert len({s['image'] for s in states.values()}) == 6
    assert len({s['mcopy'] for s in states.values()}) == 5
    assert len({s['idr49'] for s in states.values()}) == len({s['video_sha256'] for s in states.values()}) == 4
    for name in PINS:
        assert (states[name]['image'], states[name]['mcopy']) == PINS[name]
    goal = states['inverse']
    for label, obs in states.items():
        for key in ('chain', 'image', 'mcopy', 'pcm_sha256', 'video_sha256', 'idr49'):
            assert re.fullmatch('[a-f0-9]{64}', obs[key])
        first, second = obs['fat']
        assert all(re.fullmatch('[a-f0-9]{64}', d) for d in (first, second))
        assert first == goal['fat'][0] and (first != second) == (label == 'split_fat')
        cut = label == 'short_eof'
        assert (obs['bytes'], obs['pcm_bytes']) == (LENGTH-UNIT*cut, 391680-UNIT*cut)
        assert (obs['pcm_sha256'] != goal['pcm_sha256']) == cut
        assert obs['chain'] == (goal['mcopy'] if cut else obs['mcopy'])
        assert obs['decoded'] == 51
        changed = {'direct': list(range(1, 52)), 'stale': [49, 50, 51], 'mixed': [49, 50, 51]}.get(label, [])
        assert obs['changed_pictures'] == changed
        for key in ('video_sha256', 'idr49'):
            assert (obs[key] != goal[key]) == bool(changed)
        assert obs['sector_delta'] == ([0, 16] if label == 'mixed' else [16, 16] if changed else [0, 0])
        assert obs['idr49_changed_yuv'] == {'direct': [348980, 86602, 86602], 'stale': [32, 0, 0],
                                             'mixed': [16, 0, 0]}.get(label, [0, 0, 0])
    assert states['split_fat']['mcopy'] == goal['mcopy']
    assert len(report['trials']) == len(TRIALS)
    for row, trial in zip(report['trials'], TRIALS):
        assert row == dict(name=trial.name, start=trial.start, reported=trial.reported, transfer=trial.transfer,
                           close=trial.close, observed=trial.expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--direct', type=Path, help='directory with direct #50 card.img and DSC_0001.MOV')
    parser.add_argument('--inverse', type=Path, help='directory with inverse #50 card.img and DSC_0001.MOV')
    parser.add_argument('--json', action='store_true', help='print observations for inspection')
    args = parser.parse_args()
    if not __debug__ or bool(args.direct) != bool(args.inverse):
        parser.error('enable assertions and supply both directories or neither')
    report = private(args.direct, args.inverse) if args.direct else json.loads(TRACE.read_text())
    validate(report)
    if args.json:
        print(json.dumps(report, indent=2))
    elif args.direct:
        assert report == json.loads(TRACE.read_text()), 'changed observation: inspect --json'
        print('C1.70 #50: two closed controls and 14 host trials PASS; no guest fault or recovery claim')
    else:
        print('PASS: public media-fault witness only; no private card read')


if __name__ == '__main__':
    main()
