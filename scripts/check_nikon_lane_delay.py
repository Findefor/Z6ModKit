"""Audit one HPD guest at a time; compare only complete, separately verified arms."""
import argparse
import json
from pathlib import Path
import re
from typing import NamedTuple

from check_nikon_cold import require, verify_transport
import check_nikon_lane as lane
from run_nikon_ddc import SCHEDULES, request
from run_nikon_lane_delay import checksum
from run_w8_full_movie import MASTERS, PIN


class Witness(NamedTuple):
    tag: str
    args: tuple
    low: int
    high: int


def subcalls(lines):
    """Use neighboring TP/bus times, not host wall time or inferred exact PCs."""
    lower, last, pending = 0, [], []
    for line in lines:
        words = line.split()
        if line.startswith('LD '):
            require(len(words) == 11 and words[2] == '0', 'bad lane-delay TCG witness')
            pending.append((words[1], tuple(int(v, 16) for v in words[3:])))
            continue
        if line.startswith('LN wait '):
            require(len(words) == 8 and words[2] == '0', 'bad outer TCG witness')
            pending.append(('outer-' + words[3], tuple(int(v, 16) for v in words[4:])))
            continue
        if line == 'z6ii: EMU_PAUSE_AT: pausing at virtual 34000 ms':
            upper = 34_000_000_000
        elif line.startswith('TP '):
            require(len(words) >= 2, 'missing TP clock')
            upper = int(words[1])
        elif line.startswith('LN bus '):
            require(len(words) >= 3, 'missing bus clock')
            upper = int(words[2])
        else:
            continue
        require(upper >= lower, 'regressing clock')
        last.extend(Witness(tag, args, lower, upper) for tag, args in pending)
        pending.clear()
        lower = upper
    require(not pending, 'unbounded tail')
    return last


def one(rows, tag):
    matching = [r for r in rows if r.tag == tag]
    require(len(matching) == 1, 'expected one '+tag)
    return matching[0]


CALLBACK = {
    # wait caller, callback in R2, callback dispatch LR, wait wrapper LR
    'C1.70': (0x1057ba3d, 0x1057ffe3, 0x104dab9b, 0x1035d419),
    'C1.62': (0x1057625d, 0x1057a803, 0x104d72ab, 0x1035c4c1),
}


def completion(rows, build, sp):
    """Mask 0x40 is reused by other callers. Bind the submitted object to the callback."""
    caller, target, dispatch, ret = CALLBACK[build]
    output = sp - 0xa8
    service = output - 16
    by_frame = {
        sp: 'check check-ret ready ready-ret direct-rebuild direct-rebuild-ret mask-b mask-b-ret '
            'post-ready post-ready-ret apply-output apply-output-ret',
        sp-0xe0: 'rebuild-lock rebuild-lock-ret resource resource-ret rebuild-mode rebuild-mode-ret '
                 'register-config register-config-ret submit-4 submit-4-ret unlock unlock-ret',
        output: 'mask-clear mask-clear-ret send-b send-b-ret complete complete-ret',
        service: 'wait-api wait-done',
    }
    relevant = {r.tag: r for r in rows if r.tag in by_frame.get(r.args[6], '').split()}
    for frame, tags in by_frame.items():
        require([r.tag for r in rows if r.args[6] == frame and r.tag in tags.split()] == tags.split(),
                'missing or repeated route call')
    names = ('check ready direct-rebuild rebuild-lock resource rebuild-mode register-config submit-4 '
             'unlock direct-rebuild-ret mask-b post-ready apply-output mask-clear send-b complete '
             'wait-api wait-done complete-ret apply-output-ret').split()
    ordered = []
    for name in names:
        ordered.append(relevant[name])
        if name+'-ret' in relevant and name+'-ret' not in names:
            ordered.append(relevant[name+'-ret'])
    require([r for r in rows if r in ordered] == ordered, 'reordered nested calls')
    args = {k: v.args for k, v in relevant.items()}
    require([args[k+'-ret'][0] for k in ('check', 'ready', 'resource', 'rebuild-mode',
             'direct-rebuild', 'post-ready')] == [1, 3, 12, 1, 1, 3], 'different readiness path')
    event = (0xc18107dc, 0x40)
    obj = args['send-b'][0]
    require(args['apply-output'][:2] == (2, 0) and obj == output+0x3c
            and args['mask-clear'][:2] == event and args['complete'][:3] == (*event, output)
            and args['wait-api'][:4] == (0x0100015e, 0x40, 0, output)
            and args['wait-api'][7] == caller and args['wait-done'][7] == ret
            and args['wait-done'][0] == 0 and args['complete-ret'][0] == args['apply-output-ret'][0] == 1,
            'wrong wait arguments or result')
    start, done = relevant['wait-api'], relevant['wait-done']
    signals = [r for r in rows[rows.index(relevant['mask-clear'])+1:rows.index(done)]
               if r.tag == 'route-signal' and r.args[1] & 0x40]
    require(len(signals) == 1 and signals[0].args[:3] == (*event, target)
            and signals[0].args[4] == obj and signals[0].args[7] == dispatch
            and signals[0].args[6] not in by_frame and signals[0].args[6]
            and signals[0][2:] == done[2:] and signals[0].low > start.high
            and rows.index(start) < rows.index(signals[0]),
            'no unique delayed callback for the submitted object')
    return dict(wait_ns=start[2:], signal_ns=signals[0][2:], resumed_ns=done[2:],
                elapsed_ns=(done.low-start.high, done.high-start.low), handle=hex(args['wait-api'][0]),
                object=hex(obj), callback=hex(target))


def continued_call(rows, build, *, detail=False):
    """Join the outer frame, nested call and route-index loop in one guest."""
    if not any(r.tag.startswith('outer-') for r in rows):
        return None
    enter, leave = one(rows, 'outer-1b'), one(rows, 'outer-1c')
    sp, lr = enter.args[2:]
    require(enter.args[:2] == (2, 0) and leave.args[2:] == (sp, lr)
            and lr == lane.CALLERS[build][0], 'mixed outer call')
    selected = rows[rows.index(enter)+1:rows.index(leave)]
    outer_path = ('3a00-r', '3a01-r', 'state-pre', 'state-ret', 'sanitize-ret',
                  'mode-ret', 'dispatch', 'dispatch-ret')
    outer = [one(selected, tag) for tag in outer_path]
    require([r for r in selected if r.tag in outer_path] == outer
            and all(r.args[6] == sp-16 for r in outer)
            and [r.args[0] for r in outer[:4]] == [0, 0, 2, 3]
            and outer[-2].args[:3] == (3, 1, 0), 'different outer predicate or dispatch')
    inner_path = ('pipeline', 'lock', 'lock-ret', 'pre-config', 'pre-config-ret', 'apply', 'apply-ret')
    inside = [one(selected, tag) for tag in inner_path]
    require([r for r in selected if r.tag in inner_path] == inside
            and rows.index(outer[-2]) < rows.index(inside[0]) < rows.index(inside[-1])
            < rows.index(outer[-1]) and inside[0].args[:3] == (2, 1, 0)
            and all(r.args[6] == inside[0].args[6]-0x58 for r in inside[1:]),
            'unbound setup/route loop')
    apply_span = rows[rows.index(inside[-2])+1:rows.index(inside[-1])]
    loop = [r for r in apply_span if r.tag in ('try', 'try-ret', 'post', 'post-ret')]
    require([r.tag for r in loop] == ['try', 'try-ret', 'post', 'post-ret'] * 5
            and [r.args[4] for r in loop] == [i for i in range(5) for _ in range(4)]
            and all(r.args[6] == inside[-1].args[6]-0xc8 for r in loop)
            and loop[2].args[:2] == (2, 0), 'unbound route-index loop')
    old, following = loop[3:5]
    require(following.low > old.high + 1_000_000_000, 'no long route-index gap')
    result = {r.tag: r[2:] for r in (enter, leave, *outer, *inside)}
    result.update(post0=old[2:], route1=following[2:],
                  gap_ns=(following.low-old.high, following.high-old.low))
    # Detailed calls land in potentially nested intervals. Report both ends
    # instead of attributing elapsed time to a handler merely by adjacency.
    deeper = rows[rows.index(old)+1:rows.index(following)]
    if detail:
        result['completion'] = completion(deeper, build, old.args[6])
    return result


def guest(directory, master):
    root, log = directory/'replay', directory.with_suffix('.log')
    config = json.loads((root/'fixture.json').read_text())
    manifest = json.loads((root/'lane-delay-inputs.json').read_text())
    lines = log.read_text().splitlines()
    build = config['build']
    require(config['master'] == manifest['master'] == MASTERS[build] == checksum(master)
            and config['pin'] == PIN and config['build'] == manifest['build'],
            'different master or model pin')
    require(all(config[k] == manifest[k] for k in ('arm', 'schedule'))
            and config['observer'] == 'state' and config['medium'] == config['case'] == 'record'
            and config['settings'] == list(map(list, request(1, 10, 'off')))
            and config.get('lane') == build.replace('C', '').replace('.', '')
            and not config['quit_resets'], 'not the lane-delay state fixture or host quit failed')
    folder = root/'record'
    end_markers = [line for line in lines if line in ('  VTIME-AT 34', '  VTIME-END')]
    require([line for line in lines if line.startswith('Case: ')] ==
            ['Case: '+build+' defaults', 'Case: '+build+' record']
            and end_markers == ['  VTIME-AT 34', '  VTIME-END']
            and not any('VTIME-ERROR' in s for s in lines)
            and json.loads(lines[-1]) == config, 'mixed or incomplete guest')
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        require(flash.read(master.stat().st_size) == master.read_bytes(), 'wrong embedded master')
    files = manifest['files']
    require(set(files) == {'flash.img', 'card.img', '../scene.bin', '../defaults/factory.bin',
                           *(str(p.relative_to(folder)) for p in (folder/'exmcu').glob('*'))}
            and len(files) == 10 and all(re.fullmatch(r'[0-9a-f]{64}', h) for h in files.values()),
            'incomplete input hashes')
    for name in set(files) - {'flash.img', 'card.img'}:
        require(checksum(folder/name) == files[name], 'changed fixture '+name)
    require(manifest['arm'] in ('late', 'sham') and 21000 <= manifest['hpd_ms'] <= 23000,
            'unsupported edge')
    edges = [s for s in lines if s.startswith('LAB-HPD ')]
    expected = manifest['hpd_ms']
    require(len(edges) == 1, 'missing or repeated cable change')
    _, level, time = edges[0].split()
    require(int(level) == (manifest['arm'] == 'late') and expected <= int(time) <= expected+1,
            'wrong cable change')
    run = json.loads((folder/'run.json').read_text())
    ddc = [json.loads(s) for s in (folder/'ddc.jsonl').read_text().splitlines()]
    require(run['build'] == build and run['master'] == config['master'] and run['pin'] == PIN
            and run['keys'] == SCHEDULES[manifest['schedule']]
            and run['events'] == [json.loads(s) for s in (folder/'events.jsonl').read_text().splitlines()],
            'unbound key/event inputs')
    if manifest['schedule'] == 'preview':
        require(not run['files'] and not list(folder.glob('*.MOV'))
                and not any(tag in ('accepted', 'finished', 'before_request', 'admit')
                            for tag, *_ in ddc), 'unexpected REC during preview')
    require(config['binary'] == 'dc0555efd60b72efe4e0d96ab67347013202137ec721f0895576c47f24e187da'
            and manifest['schedule'] == 'preview', 'not the pinned no-REC observer')
    call = continued_call(subcalls(lines), build, detail=True)
    require(bool(call) == bool(int(level)), 'missing rise or unexpected sham call')
    depth4 = any(tag == 'selector' and data['value'] == 0 for tag, _, data in ddc)
    hdmi = any(tag == 'handler' and data['report'] == [1, 18] for tag, _, data in ddc)
    lane_rows = lane.events(lines)
    channel = [r for r in lane_rows if r.tag == 'bus' and r.args[8] == 0x46a07de]
    wide = [r for r in channel if r.args[0] == 0x09010001 and r.args[4:6] == (3024, 3024)]
    if call:
        verify_transport(ddc)
        require(hdmi and depth4 and int(time)*1_000_000 < call['outer-1b'][0], 'missing HDMI input')
        p = lane.producer(lane_rows, build)
        require(len(wide) == 1 and lane_rows.index(wide[0]) > p['stored'],
                'missing downstream wide commit')
        call['stored'] = lane_rows[p['stored']][2:]
    else:
        require(not wide and not any(r.tag == 'stored' and r.args[1] == 5 for r in lane_rows),
                'outer wait missing but later state changed')
    return dict(build=build, binary=config['binary'], inputs=files, edge_ms=int(time),
                hpd=bool(int(level)), class1=hdmi, selector0=depth4,
                call=call, channel_ns=[(r.low, r.args[4]) for r in channel])


def controls(early, late, sham):
    require(early['build'] == late['build'] == sham['build']
            and early['inputs'] == late['inputs'] == sham['inputs']
            and early['binary'] == late['binary'] == sham['binary'], 'changed control inputs')
    require(early['hpd'] and late['hpd'] and not sham['hpd']
            and early['edge_ms'] < sham['edge_ms'] < late['edge_ms'], 'wrong control schedule')
    require(not sham['class1'] and not sham['selector0'] and not sham['call'], 'sham changed lane')
    require(early['call'] and late['call'], 'missing qualifying enable after a shifted edge')
    before_low, before_high = early['call']['outer-1b']
    after_low, after_high = late['call']['outer-1b']
    require(after_low > before_high, 'entry did not shift with HPD')
    before_end = early['call']['outer-1c']
    after_end = late['call']['outer-1c']
    require(after_end[0] > before_end[1], 'return did not shift with HPD')
    return dict(entry_shift_ns=(after_low-before_high, after_high-before_low),
                return_shift_ns=(after_end[0]-before_end[1], after_end[1]-before_end[0]),
                edge_shift_ms=late['edge_ms']-early['edge_ms'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', nargs='+', type=Path)
    parser.add_argument('--master', type=Path, required=True)
    args = parser.parse_args()
    require(len(args.capture) in (1, 3), 'provide one capture or early, late, sham')
    reports = [guest(path, args.master) for path in args.capture]
    output = reports[0] if len(reports) == 1 else dict(arms=reports, comparison=controls(*reports))
    print(json.dumps(output, indent=2))


if __name__ == '__main__':
    main()
