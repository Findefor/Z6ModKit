"""Verify guest menu events and per-file evidence from a sealed single recording boot."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from unittest.mock import patch

import check_nikon_menu_media as media
import check_nikon_menu_ownership as owner
import check_nikon_session as session
from check_nikon_session import prod, require
import nikon_option45
import relink_nikon_menu as menu
from run_nikon_menu import schedule

# Raw 1024 x 682 RGB panel pixels, not rendered MOVs. Reviewed on the
# independent lean button pass: row Off, child Off, pending On, row On,
# child On, pending Off. A page pointer alone is not a screen test.
PANEL = {
    # After recording the playback icon has changed; independently
    # reviewed on the early third REC negative, not the accepted run.
    49700: '3e0fd36d8f2ce2b05dfa4fbde20c0f8fc2588aa46e8f124c57aa101a6526c064',
    50300: 'f514d6e5e9058e795530c10a1a88217b6a4e3ea3a7114cd707ebdde4848b413a',
    50900: '04b86b8cf782cda964616729d618078fad88e377d0ac3729857a77b795557c31',
    51500: 'ccbd614c7e5e3d5e0ff892959a2b1400f7c3790b371553e56d7c21b197a4e56f',
    27300: '98bd54e44193237f032ad936194f378da5e917e7a92b0bc6c41bbb81843df87e',
    27900: '2d1aab6ce2dba8c290779eac92d1cc41d6f58102f609e5261adfcc8cf689694c',
    28500: '215cc021ad5438f334a032d0634461d611309ca08b2a25a8bca8cdd083c69241',
    30900: '777d6cec04848bcdade7b2d303b01a571f5632973aceddf6362941ae7c9afb44',
    31500: '2abb562e2b82173619749e71fe839d5ec926edb5d980d22ad2563297df6093bb',
    33300: 'a280af64cb14f87756183257f66f209f5884423591693621d986ab1b49e18608',
}
MODULE = {
    'C1.62': ('c3adb7d865a70aee3203dd3355eb58b9420eba055094e8c8a6b82dd58a6446a7', 1251),
    'C1.70': ('760827026089b3e950fcbd04c8ecb4c439b33afef80179d9d9eb1e7d837072eb', 1251),
}
# Independently regenerated stage-44 reports (JSON-normalized), not substitute data.
BASELINE = {
    'C1.70': 'f1c685b63bcbc4bbdf0f334b57bdf7f99e83293efb701d8c2f0a8fd2c43e62cb',
    'C1.62': 'a6ff061bca2bdc8474de46bb80914e0e4eb1489465f23f754629b6f6fad35796',
}
KEY = dict(r='movie-record', m='MENU', ret='OK', left='multi-selector left',
           up='multi-selector', right='multi-selector right', down='multi-selector down')


def keys(lines, spec):
    expected = []
    for item in spec.split(','):
        key, t = item.split('@')
        if key == 'v':
            expected.append('expeed6.keys: photo/movie selector -> 1')
        else:
            expected.extend(f'expeed6.keys: {KEY[key]} {edge} at {float(t)+offset:.3f} s'
                            for edge, offset in (('down', 0), ('up', .1)))
    require([l for l in lines if l.startswith('expeed6.keys:')] == expected, 'not the observed buttons')


def expected_events(i):
    """guest marker, actual event/selected ID, old, readback, phase, job 9, status"""
    on = (0x1b2f, 0x1b1d)[i]
    opening = [(2, 0x258, 0, 0), (3, on+1, 0, 0)]
    plan = [(1, 0, 0, 0), *opening, (5, 0x257, 0, 0), *opening, (4, 0x27e, 0, 1),
            (2, 0x258, 1, 1), (3, on, 1, 1), (4, 0x27e, 1, 0)]
    return [[*row, 0, 0, 0xd1+row[3]] for row in plan]


def verify_screen(words, stamp, i, rgb):
    table, queue, active, movie, old, live, trace, child, label, lock = words
    require(old == [0] and child[0] == 2 and child[1] == table[2]+44
            and movie[5] == 0x8001e and label[0] == 14 and label[1], 'foreign or absent menu')
    counts = {23800: 1, 27300: 1, 27900: 3, 28500: 3, 29100: 4, 29700: 6, 30300: 6,
              50300: 9, 50900: 9}
    count = counts.get(stamp, 7 if stamp < 51000 else 10)
    plan = expected_events(i)[:count]
    require(trace == sum(plan, []) and live == [plan[-1][3], count], 'wrong live choice, cancel or OK')
    ref = {29100: 27300, 29700: 27900, 30300: 28500}.get(stamp, stamp)
    if ref in PANEL:
        require(PANEL[ref] == rgb, 'wrong visible parent value or child highlight')
        if ref in (27300, 30900, 49700, 51500):
            require(active[0] == 0xfd0002 and queue[2] == 2, 'not Movie')
        else:
            require(active == child and queue[2] == 3 and active[5] >> 16 == int(ref in (27900, 33300, 50900)),
                    'foreign or stale child')
    if stamp in (33000, 54000):
        require(not active and not queue[2], 'sidebar still owns the recording button')
    if stamp in (37500, 44600, 61500):
        require(lock == [3, 1], 'no active recording at checkpoint')
    if stamp in (41500, 47800, 51500):
        require(lock == [0, 0], 'previous recording not released')
    return dict(vtime_ms=stamp, live=live[0], records=count, phase=lock[0], job9=lock[1],
                page=active[0] if active else None, rgb=rgb)


def screens(folder, lines, build):
    recipe, times, end = schedule('triple')
    keys(lines, recipe)
    module, size = MODULE[build]
    require(not any(s.startswith(('PANEL45 error', 'DR42 ', 'SW45 ')) for s in lines),
            'unexpected intervention or screen failure')
    require([s for s in lines if s.startswith('INIT45 ')] ==
            [f"INIT45 {build[1:].replace('.', '')} {module} {size}"], 'unexpected guest initializer')
    require([s for s in lines if s.startswith('  VTIME-AT ')] ==
            [f'  VTIME-AT {t:g}' for t in (10, 21, 22, *times, end)], 'different barriers')
    captures = [(p, s.split()) for p, s in enumerate(lines) if s.startswith('PANEL45 ')]
    require([int(r[1]) for _, r in captures] == [round(1000*t) for t in times], 'panel coverage')
    marks, checked = {}, []
    for pos, (_, value, rgb, digest) in captures:
        stamp = int(value)
        path = folder/f'screen-{stamp}'
        pkt = path.with_suffix('.txt').read_bytes()
        pixels = subprocess.check_output(['ffmpeg', '-nostdin', '-loglevel', 'error', '-i',
                                          path.with_suffix('.png'), '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'])
        require(sha256(pkt).hexdigest() == digest and sha256(pixels).hexdigest() == rgb
                and len(pixels) == 1024*682*3, 'screen not bound to this run')
        words = [[int(v, 16) for v in row.split()] for row in pkt.decode().splitlines()]
        checked.append(verify_screen(words, stamp, int(build == 'C1.62'), rgb))
        marks[stamp] = pos
    for start, ack in [(30300, 30900), (50900, 51500)]:
        require(not any(l.startswith(('FW43 0 ', 'FW43 1 ', 'MC40 factory '))
                        for l in lines[marks[start]:marks[ack]]), 'unresolved input at choice')
    return checked, marks


def partitions(rows, events, marks, length):
    """Separate recording instances at observed idle barriers, never by job address."""
    changes = [0, 41_500_000_000, 47_800_000_000]
    start = [0, marks[41500], marks[47800], length]
    idx = [0]+[next(j for j, r in enumerate(rows) if r['t'] > ns)
               for ns in changes[1:]]+[len(rows)]
    joined = [j for j, e in enumerate(events) if e[0] == 'joined']
    require(len(joined) == 3, 'not three completed joins')
    cut = [0]+[events.index(['close', 0], j)+1 for j in joined[:2]]+[len(events)]
    for k in range(3):
        part = rows[idx[k]:idx[k+1]]
        require([r['phase'] for r in prod.pick(part, 'phase')] == list(range(8))
                and len(prod.pick(part, 'accepted')) == len(prod.pick(part, 'finished')) == 1,
                'incomplete recording interval')
        yield slice(start[k], start[k+1]), slice(idx[k], idx[k+1]), slice(cut[k], cut[k+1])


def recording(section, rows, events, trace, cfg, i, ordinal):
    if ordinal == 1:
        return session.single(section, rows, events, trace, cfg, i, menu=True)
    if ordinal == 3:
        # Reopening Movie and leaving it sends its own idle refresh before REC.
        first_key = prod.pick(rows, 'key')[0]
        before = rows.index(first_key)
        prod.life.requests(rows[:before], i, [('boot', 1)])
        rows = rows[before:]
    buttons = (42_000_000_000, 44_920_000_000) if ordinal == 2 else (57_920_000_000, 61_920_000_000)
    return session.second_start(section, rows, events, trace, cfg, i, True, 'menu', menu_keys=buttons)


def assess(clip, evidence):
    """Keep pixel identity and lifetime separate. Never count DI or skips as images."""
    samples = evidence['packets']
    require([p['sample'] for p in samples] == clip['media']['idrs'], 'incomplete IDR ownership coverage')
    clean = [p for p in samples if p['verified'] and p['same'] and p['copy'] == p['live'] == p['w1_rotation'] == 'PASS']
    visible = sorted({p['raw'] for p in clean if p['shown']})
    return dict(visible=visible, status='PASS' if visible else 'BLOCKED',
                purity='FAIL' if clip['old_w1'] else
                'PASS' if len(clean) == len(samples) and clip['purity'] == 'PASS' else 'BLOCKED',
                newest=sum(p['latest'] for p in samples),
                unresolved=[p['sample'] for p in samples if p not in clean])


def carry(clips):
    """Count repeated byte reads, not unique bytes or displayed pixels.

    A producer timestamp before START does not by itself identify an
    earlier recording. Keep pre-roll viewfinder writes and gaps apart.
    """
    prior, known, census = [], {}, []
    for ordinal, clip in enumerate(clips, 1):
        times = clip['times']
        for s in clip['sources']:
            digest = s['digest']
            row = dict(clip=ordinal, sample=s['index']+1, previous_identical=known.get(digest),
                       previous_recording=0, other_before_start=0, current=0, unknown=0)
            if 'census' in s:
                observed = s['census']
                for writer in observed['writers']:
                    ns, kind = writer['time_ns'], writer['window']
                    if not ns or kind in ('unseen', 'changed'):
                        key = 'unknown'
                    elif any(a < ns < b for a, b in prior):
                        key = 'previous_recording'
                    elif ns < times['start']:
                        key = 'other_before_start'
                    else:
                        require(ns <= s['w1'], 'future writer')
                        key = 'current'
                    row[key] += writer['reads']
                require(sum(row[k] for k in ('previous_recording', 'other_before_start',
                                             'current', 'unknown')) == sum(observed['buckets']),
                        'truncated mixed-source census')
            census.append(row)
        prior.append((times['start'], clip['closing']['close']))
        known.update({s['digest']: ordinal for s in clip['sources']})
    return census


def check(folder, image, model, scene, expected, m1):
    raw = []
    i = int(folder.name.startswith('162'))
    with patch.object(session.mod, 'CHOICE', menu.CHOICE):
        cfg, lines, rows, events, trace, _ = session.boot(
            folder, folder.name, image, 'M0', False, expected, observer=raw, menu=True)
        controls = session.isolation(image, i)
    build = cfg['build']
    require(sha256(json.dumps(m1, sort_keys=True).encode()).hexdigest() == BASELINE[build],
            'not the matched M1 baseline')
    nikon_option45.verify(image, build)
    panels, marks = screens(folder, lines, build)
    media.check_card(folder, cfg, 3)
    measure = owner.observe(raw, build, image)
    clips = []
    for n, (a, b, c) in enumerate(partitions(rows, events, marks, len(lines)), 1):
        section, observations, log = lines[a], rows[b], events[c]
        enabled = n != 3
        transition = {1: marks[30900], 2: None, 3: marks[51500]-a.start}[n]
        factories, execution = session.execution(section, i, 'M0', enabled, transition=transition)
        times = recording(section, observations, log, trace[:b.stop], cfg, i, n)
        reg = session.registration(section, observations, build, times, factories)
        history = session.sensor_only(lines[:a.start])+section
        traffic = session.fidelity.traffic(history, False, long_session=True, unbound=[])
        result = media.analyze_clip(folder, cfg, section, observations, log, times, image,
                                    model, scene, expected, n, history, traffic, 3, reg=reg, enabled=enabled)
        lifetime = owner.analyze(section, observations, log, build, result, history, measure=measure)
        result.update(execution=execution, lifetime=lifetime, conservative=assess(result, lifetime),
                      m1=media.compare_m1(result, m1))
        clips.append(result)
    for first, later in zip(clips, clips[1:]):
        require(max(first['closing']['close'], first['registration']['release'])
                < later['registration']['f1'], 'overlapping sessions')
    return dict(build=build, boot=expected, screens=panels, clips=clips, isolation=controls,
                host=cfg['qemu_exit'], external_write_census=None, carry=carry(clips))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ('folder', 'master', 'model', 'scene', 'm1'):
        ap.add_argument(key, type=Path)
    ap.add_argument('--boot', required=True)
    args = ap.parse_args()
    print(json.dumps(check(args.folder, args.master.read_bytes(), args.model, args.scene,
                           args.boot, json.loads(args.m1.read_text())), sort_keys=True))
