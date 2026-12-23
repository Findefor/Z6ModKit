"""Check ordered, build-specific evidence; no assumption of byte-stable QEMU timing."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import re

from run_w8_full_movie import CELLS, KEYS, MASTERS, PC, PIN
from w8_recorded_mov import inspect_movie

TRACE = Path(__file__).resolve().parents[1]/'docs/experiments/avc-w8-full-movie.json'
CASES = {'C1.70': tuple(KEYS), 'C1.62': ('record', 'absent')}
FREE = 0x3f7b0000
ACTIVE = 0xc181177c


def summarize(path):
    return summarize_report(inspect_movie(path))


def summarize_report(report):
    video, audio = report['video'], report['audio']
    assert Fraction(audio['duration'], audio['timescale']) == Fraction(video['duration'], video['timescale'])
    assert (audio['channels'], audio['depth'], audio['sample_rate']) == (2, 16, 48000)
    assert Fraction(report['movie_duration'], report['movie_timescale']) == Fraction(video['duration'], video['timescale'])
    assert video['timescale'] == 25000 and all(s['duration'] == 1000 for s in video['samples'])
    return dict(bytes=report['bytes'], sha256=report['sha256'], samples=video['sample_count'],
                audio=audio['sample_count'], played=report['presentation']['decoded'],
                decoded=report['untrimmed']['decoded'], edited_out=video['edited_out_indices'],
                overhang=video['edit_overhang_ticks'], ctts=video['ctts_counted'], skips=video['p_skip_count'],
                idrs=[[s['index'], s['sha256']] for s in video['samples'] if s['kind'] == 'I_PCM'],
                last=report['untrimmed']['last_frame_sha256'])


def check_clip(clip):
    # This is a regression for the observed 25p file, NOT a valid-timing certificate.
    assert clip['bytes'] > 0 and re.fullmatch('[0-9a-f]{64}', clip['sha256'])
    assert clip['samples'] == clip['decoded'] == 51 and clip['played'] == 50 and clip['audio'] == 97920
    assert (clip['edited_out'], clip['overhang'], clip['ctts']) == ([1], '1000', 17)
    assert clip['skips'] == 46 and [i for i, _ in clip['idrs']] == [1, 13, 25, 37, 49]
    assert all(re.fullmatch('[0-9a-f]{64}', h) for _, h in clip['idrs'])
    assert clip['last'] == clip['idrs'][-1][1]


def validate(run):
    if run['case'] in ('record', 'plain'):
        check_clip(run['clip'])
    validate_control(run)


def validate_control(run):
    # Shared control path; codec clocks have separate, explicit file predicates.
    build, case, rows = run['build'], run['case'], run['events']
    old = int(build == 'C1.62')
    key, _, snap = CELLS[old]
    assert run['master'] == MASTERS[build] and run['pin'] == PIN
    assert case in CASES[build] and run['keys'] == KEYS[case]
    assert all(row[0] in {*PC, 'key4'} for row in rows)
    files = run['files']
    if case in ('record', 'plain'):
        assert files == [['DSC_0001.MOV', run['clip']['bytes']]]
    else:
        assert files == [] and 'clip' not in run
    if case == 'plain':
        assert not rows
        return

    def series(tag):
        return [r[1:] for r in rows if r[0] == tag]

    def ordered(*events):
        pos = 0
        for expected in events:
            assert expected in rows[pos:], (case, expected, pos)
            pos = rows.index(expected, pos) + 1

    # Uniformly check the initial cold packet, NOT a forced key 4.
    outer = (0x1029fea5, 0x1029fb21)[old]
    caller = (0x103f7e7d, 0x103e62e5)[old]
    ordered(['outer', 1, 2, 0, outer], ['expand', 0, 4], ['append', 4, 0],
            ['batch', 4, 5, 0, caller])
    transitions = [] if case == 'still' else [1, 0, 1] if case == 'lever' else [1]
    assert series('key4') == [[v, 0x10101a90, key, v] for v in transitions]
    assert series('snapshot') == [[v, snap, v, v] for v in transitions]
    assert series('outer')[1:] == [[0, 1, v, outer] for v in transitions]
    chain = []
    for value in transitions:
        last = 3 if value else 1
        chain.extend([['outer', 0, 1, value, outer], ['expand', value, 1], ['append', 4, value],
                      ['batch', last, last+1, value, caller], ['key4', value, 0x10101a90, key, value],
                      ['rule', 1, value, 1-value, 0, 0, 1-value, 0, 2],
                      ['snapshot', value, snap, value, value]])
        if value:
            chain.append(['gate', 1, 1, 1])
    ordered(*chain)
    assert all(g == [1, 1, 1] for g in series('gate'))
    assert bool(series('gate')) == bool(transitions)
    if case == 'absent':
        assert not series('kind') and not series('reply') and not series('space')
        assert [0, 1, 0] in series('slot')
    elif case == 'unformatted':
        ordered(['kind', 2], ['reply', 0x043a0089, 0x043a0080], ['slot', 0, 3, 0])
        assert not series('space')
    else:
        free = 0 if case == 'full' else FREE
        ordered(['kind', 1], ['reply', 0x043a0080, 0x043a0080], ['space', 0, free], ['slot', 0, 5, free])
        if case == 'full':
            assert all(pair == [0, 0] for pair in series('space'))
    if case != 'record':
        assert not any(series(tag) for tag in ('request', 'admit', 'start', 'guard', 'enqueue',
                                                'stop', 'fs_close', 'switch', 'moov', 'join', 'joined'))
        expected = {'absent': [1, 0], 'unformatted': [3, 0], 'full': [5, 0]}.get(case, [5, FREE])
        assert all(slot[1:] == expected for slot in series('slot') if slot[0] == 0)
        return

    # Follow the same output byte (R0 at call, R7 after STRB), not a coincident poll.
    assert len(series('request')) == 1
    request = series('request')[0]
    assert request[1] == (0x1045ab75, 0x10459ca1)[old] and request[0] != 0
    assert series('admit') == [[1, 0, 1, 1, 1, 1, 5, FREE]]
    assert series('start') == [[request[0], 1]]
    assert not series('dispatch2')
    ordered(*chain, ['request', *request], ['gate', 1, 1, 1], ['space', 0, FREE],
            ['slot', 0, 5, FREE], ['admit', *series('admit')[0]], ['start', request[0], 1],
            ['guard', 1, ACTIVE], ['enqueue', 1], ['stop', 0], ['guard', 3, ACTIVE],
            ['fs_close'], ['switch'], ['moov'], ['join'], ['joined', 0], ['close', 0])
    # One extra state-2 submit can occur while STOP drains. Both raw
    # schedules are retained; do not infer a 1:1 mapping to MOV samples.
    pair = [['guard', 1, ACTIVE], ['enqueue', 1]]
    flow = [r for r in rows if r[0] in ('guard', 'enqueue', 'stop')]
    prefix = pair*50 + [['stop', 0]] + pair*10
    tail = [['guard', 3, ACTIVE]]*3
    assert flow in (prefix+tail, prefix+[['guard', 2, ACTIVE], ['enqueue', 1]]+tail)
    opening = [['request', *request], ['admit', *series('admit')[0]], ['start', request[0], 1]]
    closing = [['fs_close'], ['switch'], ['moov'], ['join'], ['joined', 0]]
    span = opening + flow + closing
    tags = {r[0] for r in span}
    assert [r for r in rows if r[0] in tags] == span
    assert all(v == [0] for v in series('close'))
    assert series('space')[-1][0] == 0 and 0 < series('space')[-1][1] < FREE


def check_card(path, movie, *, ordinal=1):
    """Walk the known 8.3 path and both FAT copies, independently of mcopy."""
    with path.open('rb') as card:
        def read(off, length):
            card.seek(off)
            data = card.read(length)
            assert len(data) == length
            return data

        def word(buf, offset, length=4):
            return int.from_bytes(buf[offset:offset+length], 'little')

        mbr = read(0, 512)
        base = word(mbr, 454)*512
        assert base == 4194304 and mbr[510:] == bytes.fromhex('55aa')
        boot = read(base, 512)
        sector = word(boot, 11, 2)
        cluster = sector*boot[13]
        start = base + sector*word(boot, 14, 2)
        span = sector*word(boot, 36)
        assert sector == 512 and boot[16] == 2 and cluster and 0 < span < 16*1024**2
        data = start + 2*span
        fat = read(start, span)
        assert fat == read(start+span, span)

        def chain(number):
            seen = set()
            while number < 0xffffff8:
                assert 2 <= number < len(fat)//4 and number not in seen
                seen.add(number)
                yield read(data+(number-2)*cluster, cluster)
                number = word(fat, 4*number) & 0xfffffff

        number = word(boot, 44)
        assert ordinal in (1, 2)
        filename = f'DSC_{ordinal:04d}MOV'.encode('ascii')
        for name in (b'DCIM       ', b'100NZ6_2   ', filename):
            directory = b''.join(chain(number))
            entries = []
            for i in range(0, len(directory), 32):
                row = directory[i:i+32]
                if not row[0]:
                    break
                if row[:11] == name and not row[11] & 8:
                    entries.append(row)
            assert len(entries) == 1
            entry = entries[0]
            assert bool(entry[11] & 16) == (name != filename)
            number = word(entry, 26, 2) | (word(entry, 20, 2) << 16)
        length = word(entry, 28)
        raw = b''.join(chain(number))
        assert len(raw)-cluster < length <= len(raw) and raw[:length] == movie.read_bytes()


def read_run(path):
    run = json.loads((path/'run.json').read_text())
    assert path.name == run['case']
    if run['case'] != 'plain':
        assert run['events'] == [json.loads(s) for s in (path/'events.jsonl').read_text().splitlines()]
    files = sorted(path.glob('*.MOV'))
    assert [[p.name, p.stat().st_size] for p in files] == run['files']
    if files:
        movie, = files
        check_card(path/'card.img', movie)
        run['clip'] = summarize(movie)
    validate(run)
    return run


def check_reference():
    records = json.loads(TRACE.read_text())
    assert {(r['build'], r['case']) for r in records} == {(b, c) for b in CASES for c in CASES[b]}
    assert len(records) == sum(map(len, CASES.values()))
    for r in records:
        validate(r)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths', nargs='*', type=Path, help='local case directories; omit for public reference')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('validation requires assertions')
    if not args.paths:
        check_reference()
        print('PASS: public evidence predicates (no guest execution)')
    else:
        results = [read_run(p) for p in args.paths]
        if args.json:
            print(json.dumps(results, indent=2))
        else:
            for r in results:
                print(r['build'], r['case'], 'PASS: observed sequence; fresh-frame proof not implied')
