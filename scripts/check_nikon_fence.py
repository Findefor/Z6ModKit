"""Join the native IIP notification, frame retirement and actual scheduled W8 copy."""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path

from build_nikon_fence import SITES
import check_nikon_ledger as ledger
from check_nikon_ledger import active, avc, digest, host_status, require
import check_nikon_supply as supply
from relink_nikon_fence import EXPECTED as EDGE, RUNNING

PLUGIN = 'f705ad540e9dbf20dfb6a759db9b0331ab50c3f5516a235f8beb32c62acfac4d'
WORDS = {'C1.70': 'cd8458b424f69b80d7d2ddae19a179dc8bf94d13982be16b7b83f90877f0b37f',
         'C1.62': 'cbc9228bdaa7db4edfbf26632fbd86923d0a448d22eb773d787e345f381d8763'}
# Dispatcher target and the two links into common disposal.
LINKS = {'C1.70': (0x103b754d, 0x1031e349, 0x1031e8e7),
         'C1.62': (0x103b67f1, 0x1031d9d5, 0x1031df73)}


@dataclass
class Hit:
    seq: int          # full observation order
    pos: int          # index of the NEXT non-FC record
    cpu: int
    name: str
    r: list

    @property
    def sp(self):
        return self.r[13]

    @property
    def lr(self):
        return self.r[14]


def project(raw):
    names = {s[0] for s in SITES}
    lines, hits = [], []
    for i, line in enumerate(raw):
        if line.startswith('FC '):
            fields = line.split()
            require(len(fields) == 18 and fields[1] in ('0', '1') and fields[2] in names,
                    'bad fence observation')
            hits.append(Hit(i, len(lines), int(fields[1]), fields[2], [int(x, 16) for x in fields[3:]]))
        else:
            lines.append(line)
    return lines, hits


def one(hits, name, test=lambda e: True):
    items = [e for e in hits if e.name == name and test(e)]
    require(len(items) == 1, 'missing or ambiguous '+name)
    return items[0]


def ordered(*hits):
    require(all(a.seq < b.seq for a, b in zip(hits, hits[1:])), 'out of order: '+hits[0].name)


def local(*hits):
    ordered(*hits)
    require(len({(e.cpu, e.sp) for e in hits}) == 1, 'different context: '+hits[0].name)


def interrupt(hits, pc, build, grouped):
    ack = one(hits, 'ack', lambda e: e.r[4] != 0)
    i = hits.index(ack)
    require(i > 0 and i+1 < len(hits), 'truncated acknowledgement')
    irq, done = hits[i-1], hits[i+1]
    require((irq.name, done.name) == ('irq', 'acked') and
            irq.r[0] == ack.r[0] == 0x20100000 and ack.r == done.r and
            ack.r[4:7] == [0x7bc | (0x40 if grouped else 0), 0, 0x71], 'wrong IIP status or ack')
    dispatch = one(hits, 'dispatch')
    bridge = one(hits, 'bridge')
    listen = one(hits, 'listen', lambda e: e.r[0] == 0x42193081)
    mask = 0x7ab | (4 if grouped else 0)
    local(irq, ack, done, dispatch)
    local(bridge, listen)
    require(dispatch.r[:3] == [0x41051003, mask, LINKS[build][0]] and
            bridge.r[6] == mask and bridge.r[0] == (mask & 0x3f) and
            listen.r[1:3] == [bridge.r[0], pc['listen'] | 1] and
            listen.lr == pc['bridge']+3 and bridge.lr == pc['dispatch']+3 and
            bridge.sp+24 == dispatch.sp and bridge.cpu == dispatch.cpu, 'wrong IIP callback')
    add, wake = (one(hits, name) for name in ('count_add', 'wake'))
    local(add, wake)
    ordered(dispatch, bridge, listen, add)
    require(add.cpu == listen.cpu and add.sp+16 == listen.sp and
            add.r[0] == 1 and add.r[4:7] == wake.r[4:7] == [wake.r[0]+0x64, listen.r[1], 1]
            and wake.r[1] == 0x800000, 'per-frame signal')
    units = [e for e in hits if e.name == 'unit']
    require(len(units) == int(grouped), 'unit edge')
    if units:
        ordered(units[0], one(hits, 'gate'))
        local(wake, units[0])
        require(units[0].r[4:7] == wake.r[4:7], 'unit latch')
    return wake


def service(hits, wake, pc, build):
    compare, wait, resume, clear, dec, gate = (one(hits, key) for key in
                                              ('compare', 'wait', 'resume', 'clear', 'count_sub', 'gate'))
    local(compare, wait, resume, clear, dec, gate)
    ordered(wake, compare)
    require(not any(e.name == 'skip_wait' for e in hits) and
            compare.r[:2] == [1, 1] and wait.r[:2] == [wake.r[0], 0x80800000] and
            resume.r[0] == 1 and clear.r[:2] == wake.r[:2] and dec.r[0] == 0 and
            all(e.r[4:7] == gate.r[4:7] for e in (compare, wait, resume, clear, dec)) and
            gate.r[5] == wake.r[4] and gate.r[0] in (0, 1), 'worker count/wait/flag')
    path = [e for e in hits if e.name in ('request', 'empty', 'depth', 'result', 'publish', 'reset')]
    copies = [e for e in hits if e.name == 'copy' and e.r[2] == ledger.SITES[build][3]]
    if not gate.r[0]:
        require(not path and not copies, 'refill without flag')
        return gate, None, []
    require([e.name for e in path[:4]] == ['request', 'empty', 'depth', 'result'], 'missing count gate')
    request, empty, depth, result = path[:4]
    local(gate, request, result)
    local(empty, depth)
    ordered(request, empty, depth, result)
    require(request.r[:3] == [gate.r[6], 4, gate.r[8]+4] and
            depth.r[4:7] == [4, request.r[2], gate.r[6]] and depth.lr == pc['depth']+1 and
            depth.cpu == gate.cpu and depth.sp+24 == gate.sp and empty.r[0] == 0 and
            result.r[0] == int(depth.r[0] >= 4), 'builder depth/result')
    if result.r[0]:
        require([e.name for e in path[4:]] == ['publish', 'reset'] and len(copies) == 4,
                'incomplete publication')
        ordered(depth, *copies, result)
        local(result, *path[4:])
        require(path[-1].r[5] == gate.r[5] and path[-1].r[7] == 0 and
                all(e.cpu == gate.cpu and e.sp+40 == gate.sp and e.r[7] == i and
                    e.r[1] == request.r[2]+20+i*104 for i, e in enumerate(copies)), 'reset or copy context')
    else:
        require(not path[4:] and not copies, 'failed builder reset or copied')
    return gate, depth, copies


def owner(hits, pc, start, frame, mask, returns):
    """The two notifications can run in different tasks, on different CPUs."""
    call = one(hits, 'one' if mask == 1 else 'two', lambda e: e.r[0] == frame)
    inside = one(hits, 'owner', lambda e: e.r[:2] == [frame, mask])
    before, after = (one(hits, name, lambda e: e.r[5:7] == [frame, mask]) for name in ('before', 'after'))
    back = one(returns, 'back'+str(mask), lambda e: e.r[5 if mask == 1 else 4] == frame and
               e.seq > after.seq and e.cpu == call.cpu and e.sp == call.sp)
    decode = one(hits, 'decode', lambda e: start.seq < e.seq < call.seq and e.r[:3] == start.r[:3])
    local(start, decode)
    local(call, inside, back)
    local(before, after)
    ordered(decode, call, inside, before, after, back)
    require(start.r[2] == pc['decode'] | 1 and decode.cpu == inside.cpu == before.cpu and
            decode.sp == inside.sp+144 == before.sp+160 and decode.lr == call.lr == pc[start.name]+3
            and inside.lr == pc[call.name]+5 and call.r[1] == mask and
            before.r[4] & mask and after.r[4] == before.r[4] & ~mask and back.r[0] == after.r[4],
            'wrong owner notification or return')
    return before, after, back


def joined_release(hits, pc, build, frame, release, returns):
    cb = one(hits, 'callback', lambda e: e.r[4] == frame)
    left = one(hits, 'left', lambda e: e.r[4] == frame and not e.r[1])
    mask = left.r[7]
    task = one(hits, 'other', lambda e: e.r[:2] == [frame, mask])
    bit = one(hits, 'bit', lambda e: e.r[4] == frame and e.r[7] == mask)
    find, remove = (one(hits, name, lambda e: e.r[4] == frame) for name in ('find', 'remove'))
    local(bit, left, find, remove, cb)
    ordered(task, bit)
    require(task.cpu == bit.cpu and task.sp == bit.sp+32 and mask and not mask & (mask-1) and
            bit.r[1] == mask and
            find.r[0] == remove.r[1] != 0 and find.r[1] == frame and cb.r[:2] == [0x41a0008, cb.sp],
            'wrong secondary mask/list completion')

    notify = one(hits, 'notify', lambda e: e.r[:2] == [0x41b0040, frame])
    branches = {1: owner(hits, pc, cb, frame, 1, returns),
                2: owner(hits, pc, notify, frame, 2, returns)}
    first, last = sorted(branches, key=lambda k: branches[k][0].seq)
    before, _, back = branches[last]
    ordered(branches[first][1], before)
    require(branches[first][0].r[4] == 3 and branches[first][2].r[0] == before.r[4] == last and
            back.r[0] == 0, 'not a two-owner transition')
    backlog = one(hits, 'backlog'+str(last), lambda e: e.r[5 if last == 1 else 4] == frame)
    dispose, destruct = (one(hits, name, lambda e: e.r[0] == frame) for name in ('dispose', 'destructor'))
    local(back, backlog, dispose)
    ordered(dispose, destruct)
    require(backlog.r[1 if last == 1 else 0] == 0 and dispose.lr == LINKS[build][last] and
            dispose.cpu == destruct.cpu == release.cpu and dispose.sp == destruct.sp+8 == release.r[9]+24
            and destruct.lr == release.r[10] == pc['dispose']+9 and release.r[4] == frame,
            'wrong last owner or destructor')
    return notify, last, mask, branches[first][2].pos > release.pos


def graph(hits, gate, notify, frame, pc):
    member = one(hits, 'member', lambda e: e.r[8] == frame)
    job = member.r[7]
    lanes = [e for e in hits if e.name == 'lane' and e.r[4] == job]
    scan = one(hits, 'all_done', lambda e: e.r[4] == job)
    tail, terminal = (one(hits, name, lambda e: e.r[1] == job) for name in ('tail', 'terminal'))
    require([e.r[5] for e in lanes] == [2, 3, 1, 4, 5, 0] and
            all(e.r[1] == 3 and e.r[10] == job+e.r[5]*8 for e in lanes) and
            gate.cpu == lanes[3].cpu and gate.sp+48 == lanes[3].sp and
            gate.r[4] == member.r[4] == notify.r[5] and scan.r[0] == 11 and
            scan.cpu == tail.cpu and scan.sp+40 == tail.sp and tail.lr == terminal.lr and
            notify.r[7:9] == [job, frame] and
            tail.r[:3] == terminal.r[:3] == [0x43080001, job, pc['terminal'] | 1] and
            member.r[0] == 0 and member.sp+24 == terminal.sp and member.cpu == terminal.cpu,
            'wrong lane or group completion')
    ordered(*lanes[:3], gate, *lanes[3:], scan, tail, terminal, member, notify)
    local(lanes[-1], scan)
    local(tail, terminal)
    local(member, notify)
    return lanes


def verify_depth(depth, pool, positions, depths):
    # FC.pos points to the NEXT ordinary record. In particular a list
    # mutation at exactly this index must not affect the sampled count.
    i = bisect_left(positions, depth.pos)-1
    require(i >= 0 and depth.r[1] == pool and depth.r[0] == depths[i],
            'worker count differs from reconstructed W8 FIFO')


def audit(lines, hits, build, arm, rows, observed):
    pc = {k: a if build == 'C1.70' else b for k, a, b in SITES}
    positions = [h.pos for h in hits]
    ticks = [i for i, line in enumerate(lines) if line.startswith('TP ') and line.split()[2] == 'iip']
    commands = [(i, s.split()[3:5]) for i, s in enumerate(lines)
                if s.startswith('TP ') and s.split()[2] == 'arm']
    cmd = min(i for i, args in commands if args == ['3072', '2048'])
    running, = [i for i, args in commands if args[0] == '1088' and int(args[1]) & 1]
    end, = [i for i, args in commands if args == ['3072', '8192']]
    begin = {'base': end, 'edge': cmd, 'run': running}[arm]
    require(cmd < running < end, 'wrong coding window')
    observations = ledger.observations(lines, build)
    events = {e.pos: e for e in observations}
    pool = ledger.PARAM[build][0]
    _, mutations, depths = supply.queue_prefixes(observations, pool, ledger.lists(observations, pool))

    def between(start, stop):
        return hits[bisect_right(positions, start):bisect_right(positions, stop)]

    def tick(pos):
        return bisect_right(ticks, pos-1)-1

    # Include every intervening tick, even when two takes select the same
    # source or a later publication hides an earlier one.
    services, workers = {}, []
    indices = [tick(row[k]) for row in rows for k in ('source_release', 'source_copy')]
    pending = None
    for index in range(min(indices), max(indices)+1):
        turn = int(lines[ticks[index]].split()[3])
        grouped = turn % 4 == (0 if begin < ticks[index] < end else 3)
        window = between(ticks[index], ticks[index+1])
        wake = interrupt(window, pc, build, grouped)
        gate, depth, copies = service(window, wake, pc, build)
        if depth is not None:
            verify_depth(depth, pool, mutations, depths)
        if workers:
            require(turn == workers[-1]['turn']+1 and gate.r[0] == int(pending or grouped),
                    'interrupted service or wrong sticky refill state')
        pending = gate.r[0] and not copies
        services[index] = (turn, grouped, gate, depth, copies)
        workers.append(dict(turn=turn, grouped=grouped, flag=gate.r[0], copies=len(copies),
                            depth=depth.r[0] if depth else None))

    proof = []
    for row, bound in zip(rows, observed):
        stop, frame = row['source_release'], row['source_frame']
        index = tick(stop)
        turn, grouped, gate, depth, _ = services[index]
        within = between(ticks[index], ticks[index+1])
        span = between(row['original_store'], stop)
        require(gate.r[6] == frame and row['both_in_frame'] and cmd < ticks[index] < end, 'wrong retiring frame')
        notify, last, bit, overlap = joined_release(span, pc, build, frame, events[stop], within)
        lanes = graph(span, gate, notify, frame, pc)
        require([index-tick(e.pos) for e in lanes] == [2, 1, 1, 0, 0, 0] and
                index-tick(row['selected_assign']) == 2, 'lane lifetime changed')
        copy = one(between(row['source_pop'], row['source_copy']), 'copy')
        src = events[row['source_copy']]
        require(copy.r[:9]+copy.r[13:] == src.r and copy.cpu == src.cpu and
                copy in services[tick(copy.pos)][4], 'unrelated copy')
        proof.append(dict(sample=row['sample'], phase=bound['row'], episode=bound['episode'],
                          disposition=bound['result'], release_turn=turn, grouped=grouped,
                          worker_flag=gate.r[0], depth=None if depth is None else depth.r[0],
                          depth_before_ready=None if depth is None else depth.pos <= bound['ready'],
                          depth_at_return=bound['queue_depth_at_clear'], last_mask=last, task_bit=bit,
                          copy_lag=tick(copy.pos)-index, copy_before_notify=copy.seq < notify.seq,
                          first_return_after_release=overlap, actual=row['status']))
    require(len(proof) == 60, 'not a complete capture')
    return proof, workers


PROJECTION = ('TP ', 'RS ', 'RP ', 'OW ', 'BY ', 'VF ', 'AC ', 'PX ', 'LE ', 'RU ', 'LS ')
# Only the reference is sealed: original ledger, instrumented base, guest MOV.
# A late treatment can have the same prefix as base until the early treatment.
REFERENCE = {
    'C1.70': ('886a05427d2fe5719fb6d6d321919e136143344a30dd53f819b25cda2e84ff04',
              '2c74ba9ec0f570cd72a2360a1e647d66c20dde82ad05a03f11386db010ae9089',
              '3764a21ade7d2f67628a69da748b75a915d8dbbfca9d594490336b265cb38f41'),
    'C1.62': ('4e1f4cea0fefefbe0263bfc5be1671ff7e68bc6f315b45bf05616489ae7e7a04',
              '101a4502c73a21484e49db1c6618bbb8ca1705cd5230a65ac63f8b4fc8a28442',
              '24708e1be3dd0ea5dc5db7556ba9ee1e6d29ba44e2c6ec369a119883375bc767'),
}


def compare_control(arm, raw, control, same_movie, build, reference_movie):
    keys = PROJECTION + ('FC ',)
    a, b = ([s for s in log if s.startswith(keys)] for log in (control, raw))
    ref = REFERENCE[build]
    require(digest('\n'.join(a).encode()) == ref[int(arm != 'base')] and
            digest(reference_movie) == ref[2], 'different reference projection or guest MOV')
    if arm == 'base':
        b = [s for s in b if not s.startswith('FC ')]
        require(same_movie and a == b and not any(s.startswith('FC ') for s in control),
                'observer changed control')
        return dict(matched=len(a), movie_equal=True)
    i = next((i for i, pair in enumerate(zip(a, b)) if pair[0] != pair[1]), None)
    require(i is not None, 'no intervention witness')
    x, y = a[i].split(), b[i].split()
    tick = next((s.split() for s in reversed(a[:i]) if s.startswith('TP ') and s.split()[2] == 'iip'), None)
    pre, post = ('7bc', '7fc') if arm == 'edge' else ('7fc', '7bc')
    require(tick and int(tick[3]) == (0 if arm == 'edge' else 15) and
            len(x) == len(y) == 18 and x[:7] == y[:7] and x[0] == 'FC' and x[2] == 'ack' and
            x[8:] == y[8:] and (x[7], y[7]) == (pre, post), 'difference before intended edge')
    return dict(matched=i, first_turn=int(tick[3]), before=pre, after=post, movie_equal=same_movie)


def verify(directory, arm, elf, plugin, master, model, iip, tape, baseline):
    require(digest(elf.read_bytes()) == {'base': active.EXPECTED, 'edge': EDGE, 'run': RUNNING}[arm]
            and digest(plugin.read_bytes()) == PLUGIN, 'different executable or observer')
    cfg, raw, jobs, writes, banks, nals, times, epochs, movie = active.evidence(directory, ledger.LAUNCHER)
    build = cfg['build']
    data = master.read_bytes()
    supply.verify_master(data, build)
    pcs = [s[1 if build == 'C1.70' else 2]-supply.LOAD for s in SITES]
    require(digest(b''.join(data[p:p+4] for p in pcs)) == WORDS[build], 'unexpected site bytes')
    lines, hits = project(raw)
    require(not any(s.startswith(('AC bind ', 'WB ')) for s in lines) and len(nals) == 60, 'different arm')
    old, control, *rest = active.evidence(baseline, ledger.LAUNCHER)
    require(old['build'] == build and old['initial'] == cfg['initial'] and host_status(old) == 'PASS',
            'different reference fixture')
    reference_movie = rest[-1].read_bytes()
    projection = compare_control(arm, raw, control, movie.read_bytes() == reference_movie, build, reference_movie)
    events = [json.loads(s) for s in (movie.parent/'events.jsonl').read_text().splitlines()]
    frames = active.chain(lines, jobs, writes, banks, nals, 'color', times)
    rows = ledger.join(lines, build, events, jobs, frames, banks, active.programmed_rows(lines))
    fifo = supply.audit(lines, events, dict(rows=rows, frames=frames), 'ledger', build)['views']['rows']
    proof, workers = audit(lines, hits, build, arm, rows, fifo['rows'])
    publication = avc.movie(movie, nals, frames)
    replay = active.replay(directory, cfg, lines, jobs, writes, frames, 'color', model, iip, tape)
    intact = [f for f, r in zip(frames, rows) if not r['source_freed'] and r['same'] and r['same_word'] and
              r['w1_written'] and f['status'] == 'current' and f['w1_ns'] == r['take_ns']
              and f['develop'] == r['gen']]
    newest = [f for f in intact if not f['newer_raw_at_sync']]
    host = host_status(cfg)
    # Foreign and older writers lack a current-RAW clock. Never discard
    # these samples to obtain an apparent 60/60 freshness result.
    current = [f for f in frames if f['status'] == 'current']
    age = active.age_gate(current) if current else None
    if len(newest) == 60:
        active.continuity(frames)
        active.ref.coverage(lines, times, frames)
    passed = (len(newest) == 60 and host == publication['clock'] == age['actual_period']['status'] == 'PASS')
    return dict(build=build, arm=arm, host=host, movie=publication, pixels=replay, times=times,
                log=digest(directory.with_suffix('.log').read_bytes()), projection=projection,
                fifo=fifo['takes'], distinct=len(set(p['episode'] for p in proof)),
                final_mask=Counter(p['last_mask'] for p in proof), observations=proof, workers=workers,
                status=Counter(f['status'] for f in frames), intact_current=len(intact), newest=len(newest),
                unqualified=[f['sample'] for f in frames if f not in newest],
                current_fixed=active.fixed_age_gate(current) if current else None,
                current_age=age, continuous='PASS' if passed else 'FAIL')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--arm', choices=('base', 'edge', 'run'), required=True)
    parser.add_argument('--baseline', type=Path, required=True)
    for name in ('elf', 'plugin', 'master', 'model', 'iip', 'tape'):
        parser.add_argument('--'+name, type=Path, required=True)
    result = verify(**vars(parser.parse_args()))
    print(json.dumps(result, indent=2, sort_keys=True))
    if result['host'] != 'PASS' or result['movie']['clock'] != 'PASS':
        raise SystemExit(1)
