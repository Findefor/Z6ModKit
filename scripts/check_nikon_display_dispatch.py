"""Follow a display report through two mailboxes and a worker turn in ONE offline guest."""
import argparse
from collections import Counter, namedtuple
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

from check_nikon_cold import require
import check_nikon_producer as prod
from check_nikon_stream_wire import schedule
from nikon_display_events import FIELDS, RAM, SITES

Event = namedtuple('Event', ['name', 'line', 'lo', 'hi', *FIELDS])
BASE = 0x10020000
BIT = 0x2000
WAIT = 0xffbbffff
NS = 10**9
VECTORS = ((0x10543617, 0x10545201, 0x105452dd, 0x105452dd, 0x1054530f),
           (0x1053fa9f, 0x10541649, 0x10541725, 0x10541725, 0x10541757))


def stamp(e):
    return [e.lo, e.hi]


def only(items, why):
    require(len(items) == 1, f'{why}: expected one, got {len(items)}')
    return items[0]


def rows(events, name, **values):
    return [e for e in events if e.name == name and all(getattr(e, k) == v for k, v in values.items())]


def one(events, name, **values):
    return only(rows(events, name, **values), name)


def chain(events, *names):
    subset = [e for e in events if e.name in names]
    require(tuple(e.name for e in subset) == names, 'wrong sequence: '+' '.join(names))
    return subset


def parse(lines, i):
    """Bound each event by adjacent TP lines, not by an invented interpolation."""
    names = {p[i]: name for name, p in SITES.items()}
    last, pending, result = 0, [], []
    for pos, line in enumerate(lines):
        if line.startswith('EV37 '):
            v = tuple(int(x, 16) for x in line.split()[1:])
            require(len(v) == len(FIELDS) and v[0] in names and v[1] in (0, 1), 'foreign EV37')
            pending.append((pos, v))
        elif line.startswith('TP '):
            now = int(line.split()[1])
            require(now >= last, 'clock reversal')
            result.extend(Event(names[v[0]], n, last, now, *v) for n, v in pending)
            last, pending = now, []
    require(last <= 48*NS and result, 'missing trace or wrong clock')
    result.extend(Event(names[v[0]], n, last, 48*NS, *v) for n, v in pending)
    return result


def code(image, i):
    """Check stock table directions, vetoes and dispatch semantics independently of the trace."""
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
    from struct import unpack_from
    thumb, arm = (Cs(CS_ARCH_ARM, mode) for mode in (CS_MODE_THUMB, CS_MODE_ARM))

    def words(addr, n=1):
        return unpack_from(f'<{n}I', image, addr-BASE)

    def verify(pc, mnemonic, operands, decoder=thumb):
        op = next(decoder.disasm(image[pc-BASE:pc-BASE+4], pc))
        require((op.mnemonic, op.op_str) == (mnemonic, operands), f'unexpected instruction {pc:x}')

    table, = words((0x1042ff38, 0x1042f050)[i])
    p = {tag: pair[i] for tag, pair in SITES.items()}
    require(table == (0x118b6010, 0x1189d758)[i] and
            words(table+8)[0] == p['guard']-7 and words(table+16)[0] == p['down']-7 and
            words(table+20)[0] == p['up']-7 and words(table-12)[0] == p['action']-15,
            'channel table direction')
    verify(p['action']-2, 'ldr', 'r0, [r0, #0x10]')
    verify(p['row_read']-4, 'ldr.w', 'r2, [r0, #0x108]')
    for offset, state in enumerate((6, 5, 7)):
        pc = p['row_read']+4*offset
        verify(pc, 'cmp', f'r2, #{state}')
        verify(pc+2, 'beq', f'#{p["row_read"]+16:#x}')
    verify(p['row_read']+16, 'movs', 'r0, #0')
    verify(p['set']-4, 'orr', 'r0, r0, r6', arm)
    verify(p['reset']-4, 'and', 'r0, r0, r6', arm)
    movie_lr = (0x104ad349, 0x10637c91)[i]
    verify(movie_lr-7, 'movs', 'r1, #0x80')
    verify(movie_lr-5, 'bl', f'#{p["signal"]:#x}')
    verify(p['notify']+0x2c, 'cmp', 'r4, #2')
    verify(p['notify']+0x2e, 'movw', 'r5, #0x2000')
    verify(p['notify']+0x34, 'cmp', 'r4, #5')
    verify(p['post']+4, 'b.w', f'#{p["signal"]:#x}')
    verify(p['test']-0x32, 'movs', 'r1, #3')
    verify(p['test']-0x24, 'movs', 'r1, #5')
    verify(p['test']-0x14, 'movs', 'r1, #8')
    verify(p['test']-6, 'movs', 'r1, #7')
    if i == 1:
        verify(0x10575c92, 'bl', '#0x1035c4a6')
        verify(0x1035c4ba, 'movs', 'r2, #0')
        verify(0x1035c4bc, 'blx', '#0x101049e0')
    verify(p['test'], 'lsls', 'r0, r4, #0x12')
    verify(p['test']+2, 'bpl', f'#{p["after6"]:#x}')
    verify(p['event6']-2, 'movs', 'r1, #6')
    verify(p['event9']-4, 'movs', 'r1, #9')
    verify(p['defer'], 'cbz', f'r0, #{p["continue"]:#x}')
    verify(p['repost']-4, 'movw', 'r1, #0x2000')
    verify(p['repost'], 'b.w', f'#{p["signal"]:#x}')
    verify(p['write'], 'strb', 'r4, [r0, #3]')
    verify(p['write']+8, 'ldrb', 'r0, [r0, #3]')
    for pc in ((0x10543dce, 0x10540256)[i], (0x1054183a, 0x1053dd2a)[i],
               (0x10543e64, 0x105402ec)[i], (0x105453ec, 0x10541832)[i]):
        verify(pc, 'bl', f'#{p["setter"]:#x}')
    require(words((0x10623594, 0x10623a44)[i])[0]-0x88+3 == RAM['app'][i]+0xd7,
            'D7 literal')

    src, dst, size, copier = words(0x10034000, 4)
    app = RAM['app'][i]
    require(copier == 0x1002006c and dst <= app < dst+size-0xd7 and
            words(src+app-dst+0x70, 5) == VECTORS[i] and image[src+app-dst+0xd7-BASE] == 0, 'wrong dispatch vector')
    # Two distinct tail branches, plus a separate conditional call from event 5.
    for mode, displacement in ((1, 10), (2, 8)):
        t = VECTORS[i][mode]-1+displacement
        verify(t-4, 'tbb', '[pc, r0]')
        case6 = t+2*image[t-BASE+6]
        verify(case6+(4 if mode == 1 else 0), 'b.w', f'#{p["handler"]:#x}')
    t = VECTORS[i][1]+9
    alt = (0x105440ee, 0x10540576)[i]
    verify(t+2*image[t-BASE+5]+6, 'b.w', f'#{alt:#x}')
    verify(alt+0xc6, 'movw', 'r0, #0x110')
    verify(alt+0xce, 'str', 'r0, [sp, #0x150]')
    verify(alt+0x69c, 'ldr', 'r0, [sp, #0x150]')
    verify(alt+0x73c, 'bl', f'#{p["handler"]:#x}')
    src, dst, length, copier = words(0x10034020, 4)
    require(dst == words((0x104abd24, 0x1063666c)[i])[0] == 0xc2b91080 and
            length >= 8*445 and copier == 0x1002006c, 'dirty table provenance')
    keys = [unpack_from('<IH', image, src-BASE+8*j) for j in range(445)]
    require([key for key, index in keys if index == 0x110] == [0x2014] and
            (0x3300, 0xd3) in keys, 'mixed property indices')


def envelope(root):
    from relink_nikon_display import EXPECTED
    build = json.loads((root/'replay/fixture.json').read_text())['build']
    i = ('C1.70', 'C1.62').index(build)
    with patch.object(prod, 'EXPECTED', EXPECTED):
        cfg, folder, lines, stops = prod.observed(root, build)
    run = json.loads((folder/'run.json').read_text())
    spec = json.loads((root/'replay/stream.json').read_text())
    kind = root.name[3:]
    expected = {'A': ('late', 'after_wide', 'off', 'v@20,r@35,r@38'),
                'B': ('drop', 'after_wide', 'off', 'v@20,r@35,r@38'),
                'R': ('drop', 'single_162', 'nlog', 'v@20,r@36.086,r@36.35')}
    require(kind in expected and root.name[:3] == cfg['lane'] and (kind != 'R' or i == 1),
            'foreign run id')
    arm, keys, tone, presses = expected[kind]
    require(cfg['arm'] == arm and cfg['schedule'] == keys and run['keys'] == presses and
            cfg['settings'] == list(map(list, prod.ddc.request(1, 10, tone))) and
            schedule(spec)[0] == 37_600_000_000 and prod.ddc.host_status(cfg) == 'PASS' and
            [s for s in lines if s.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD %d 36000' % (kind == 'A')] and
            not any(s.startswith(('LN fault', 'DC36 fault', 'PR ', 'BR ')) for s in lines),
            'wrong request, timing or observer')
    code(prod.master(folder, build), i)
    require([s['phase'] for s in prod.pick(stops, 'phase')] == list(range(8)),
            'different REC phases')
    start, stop = (prod.one(stops, tag) for tag in ('accepted', 'finished'))
    prod.order(start, stop)
    require(start['phase'] == 2 and stop['phase'] == 4, 'missing accepted REC')
    return i, kind, cfg, lines, stops


def mailbox(events, i, report):
    """A waiting task takes the packet directly. Otherwise require a matching queue pop."""
    tx, rx = ('report_send', 'report_rx') if report else ('send', 'receive')
    queue = RAM['monitor' if report else 'queue'][i]
    put, sent, got = one(events, tx), one(events, 'sent'), one(events, rx)
    push = one(events, 'enqueue')
    require(put.task and put.queue == queue == put.r0 and put.r1 == put.pkt == got.r0 and
            put.mailbox and put.box and put.pkt and put.task == push.task == sent.task and
            got.task and got.task != put.task and put.line < push.line < sent.line < got.line and
            push.r4 == sent.r4 == put.box and sent.r6 == 0 and
            all((e.pkt, e.code, e.data, e.queue, e.mailbox, e.box) ==
                (put.pkt, put.code, put.data, queue, put.mailbox, put.box) for e in events),
            'wrong mailbox, packet or recipient')
    if push.head != push.box:
        direct = one(events, 'handoff')
        require(push.line < direct.line < sent.line and direct.r0 == push.head == got.task
                and direct.task == push.task and direct.r4 == push.r4 == put.box
                and direct.r5 == put.pkt and not rows(events, 'pop')
                and push.pending == sent.pending == 0, 'not a direct handoff')
    else:
        pop = one(events, 'pop')
        require(sent.line < pop.line < got.line and pop.task == got.task and
                pop.r4 == sent.box and pop.pending == put.pkt == pop.r1 and
                not rows(events, 'handoff'), 'no matching dequeue')
    return dict(queue=hex(queue), handle=hex(put.mailbox), packet=hex(put.pkt),
                sender=hex(put.task), receiver=hex(got.task), direct=push.head != push.box)


def disconnect(events, i, retries):
    """One initial 2D can re-enter through command 45, not through another 2D."""
    reads = rows(events, 'row_read')
    attempts = rows(events, 'guard')
    require(len(reads) == len(attempts) == retries+1, 'disconnect attempt count')
    slot = RAM['slot'][i]
    callback = SITES['retry'][i]+1
    channel = RAM['channel'][i]
    for j, (read, ret) in enumerate(zip(reads, attempts)):
        require(read.line < ret.line and read.r0 == read.row == (0xc1819614, 0xc18193b4)[i]
                and read.method == SITES['row_read'][i]-7 and read.r1 == 4
                and read.r2 == read.index108 and ret.r0 == int(j == retries)
                and read.live == ret.live == 1 and read.channel == 6 and
                (read.r2 in (5, 6, 7) if j < retries else read.r2 == 0), 'wrong veto')
        if j == retries:
            break
        gap = [e for e in events if ret.line < e.line < reads[j+1].line]
        write, timer, call, entry = chain(gap, 'retry_arm', 'timer', 'slot', 'retry')
        require(write.r1 == slot and write.r6 == call.r4 == 5 and timer.r0 == 0x45
                and write.r4 == call.r0 == entry.r0 == channel and write.r5 == call.r1 == callback
                and entry.r14 == SITES['slot'][i]+3 and
                all((e.slot, e.retry, e.arg) == (1, callback, channel) for e in (write, call, entry)),
                'wrong retry slot or callback')
    last, action, down, done = chain(events, 'disconnect', 'action', 'down', 'down_done')
    require(attempts[-1].line < last.line and last.r1 == SITES['action'][i]-15
            and action.r0 == SITES['down'][i]-7 and (down.r0, down.r1) == (0x3300, 0)
            and down.live == 1 and done.live == 0, 'wrong property call')
    if retries:
        clear = one(events, 'retry_clear')
        require(done.line < clear.line and clear.r0 == slot and clear.r4 == 5
                and (clear.slot, clear.retry, clear.arg) == (0, 0, 0), 'retry not cleared')
    require(all(e.task == last.task for e in reads+attempts+[action, down, done])
            and last.task == one(events, 'controller').task, 'different disconnect controller')
    return dict(rows=dict(Counter(e.r2 for e in reads)), retries=retries,
                phases=dict(Counter(e.phase for e in reads)), success=stamp(attempts[-1]))


def report(events, i, level):
    events = [e for e in events if e.name != 'report_send' or e.code == 0x4206101e]
    changed = [e for e in rows(events, 'sample') if e.r0 != e.r2]
    pins = rows(events, 'pin')
    stable, edge, producer, sent, got, handler, store, cb, cmd, tx, rx, ctrl = chain(
        events, 'stable', 'edge', 'produce', 'report_send', 'report_rx', 'report',
        'state', 'callback', 'command', 'send', 'receive', 'controller')
    require([e.extra for e in changed] == [0, 1, 2, 3] and changed[-1].line < stable.line
            and all((e.r0, e.r2, e.r5) == (level, 1-level, 3) for e in changed)
            and stable.r0 == level, 'debounce')
    for s in changed:
        prev = max((e for e in pins if e.line < s.line), key=lambda e: e.line)
        require(prev.r0 == 0x2016c010 and (prev.r6 >> 1) & 1 == level
                and prev.task == s.task == edge.task, 'different HPD sample')
    require(stable.task == edge.task == producer.task == sent.task and
            edge.r2 == SITES['produce'][i]+1 and producer.r0 == 1 and
            producer.r1 == edge.r1 == sent.data and sent.value == got.value == level
            and sent.pkt == handler.r0 and sent.code == 0x4206101e and
            handler.task == store.task == cb.task == cmd.task == tx.task == got.task
            and store.r5 == store.display == cb.display and store.r0 == cb.state == level
            and (cb.r0, cb.r1, cb.r2) == (0x42061200, level, SITES['callback'][i]+1)
            and store.subscriber == cb.r2, 'report, display or registered callback')
    require((cmd.r0, cmd.r1) == (0x2d-level, 0) and tx.code == cmd.r0 and
            tx.data == ctrl.data == 0 and tx.pkt == ctrl.r0 and ctrl.task == rx.task
            and ctrl.code == tx.code, 'controller packet')
    return [mailbox([e for e in events if e.code == code], i, k == 0)
            for k, code in enumerate((sent.code, tx.code))]


def wake_turn(turn, i):
    """Check actual wait data, not the current contents of a flag at some later poll."""
    # A nested operation can wait on and clear a different bit of the same
    # kernel object. Bind only the outer clear to the outer wait.
    entry = one(turn, 'worker')
    turn = [e for e in turn if e.name != 'reset' or e.line < entry.line]
    wait, wake, clear, reset, worker, poll, after, test, leave = chain(
        turn, 'wait', 'wake', 'clear', 'reset', 'worker', 'event9', 'after9', 'test', 'after6')
    task = wait.task
    flag = wait.flag
    require(task and flag and wait.handle == wait.flag_id and wait.handle and
            all(e.task == task and e.flag == flag and e.handle == wait.handle
                for e in (wake, clear, reset, worker, poll, after, test, leave)) and
            wait.r0 == clear.r0 == RAM['signal'][i] and wake.r5 == wait.r1 == WAIT and
            (wake.r0 & WAIT) == clear.r1 == worker.r0 and
            (reset.r4, reset.r6, reset.r0) == (flag, ~clear.r1 & 0xffffffff, reset.bits & reset.r6)
            and poll.r0 == RAM['app'][i] and poll.r1 == 9 and
            (test.r4 & BIT) == (wake.r0 & BIT), 'wrong wait, clear or event 9')
    sixes = rows(turn, 'event6')
    require(len(sixes) == int(bool(test.r4 & BIT)), 'missing or duplicated event 6')
    if sixes:
        call = sixes[0]
        vector = one(turn, 'vector', r0=6)
        require(test.line < call.line < vector.line < leave.line and
                (call.r0, call.r1, call.r2) == (RAM['app'][i], 6, 0) and
                vector.r14 == call.pc+5 and vector.r3 == call.vector == VECTORS[i][call.mode]
                and vector.task == task and call.r4 == test.r4, 'different event vector')
    return wake.r0


def posted(events, i):
    """Demand an actual OR on the targeted object, and account for every bit-13 sender."""
    requests = [e for e in rows(events, 'signal') if e.r1 & BIT]
    commits = [e for e in rows(events, 'set') if e.r6 & BIT]
    require(len(commits) == len(requests), 'unmatched bit-13 request')
    for call, write in zip(requests, commits):
        require(call.line < write.line and call.task == write.task and
                call.r1 == write.r6 == BIT and call.r0 == RAM['signal'][i] and
                write.r4 == call.flag == write.flag and write.flag_id == call.handle == write.r5
                and write.r0 == (write.bits | BIT), 'foreign set or unrelated mask')
    return commits


def clocked(event, stop, tag):
    require(stop['tag'] == tag and event.lo <= stop['t'] <= event.hi and
            event.cpu == stop['cpu'] and event.pc == stop['regs'][15] and
            event.r0 == stop['regs'][0]
            and event.r1 == stop['regs'][1] and event.r13 == stop['regs'][13]
            and event.phase == stop['phase'] and event.live == stop['0x3300'],
            'unbound passive and stopped observations at '+tag)


def check_dispatch(events, stops, i, name):
    """Match the two-word cause, not just common (1,1,0) at the dispatcher."""
    pc = SITES[name][i]
    calls = rows(events, name)
    candidates = [s for s in prod.pick(stops, 'dispatch_in') if s['stack'][9] == pc+5]
    require(len(calls) == len(candidates), 'missing or duplicated '+name+' cause')
    for call, entry in zip(calls, candidates):
        ret = next(e for e in events if e.line > call.line and
                   e.name == dict(start='started', stop='stopped', build='built')[name])
        require(entry['cpu'] == call.cpu == ret.cpu == 0 and entry['regs'][13]+0x28 == call.r13 == ret.r13
                and ret.task == call.task and ret.r14 == pc+5 and entry['t'] <= ret.hi
                and entry['regs'][:3] == [1, 1, 0] and entry['phase'] == call.phase
                and entry['0x3300'] == call.live and call.lo <= entry['t'],
                'wrong caller or dispatch state')
    return [s['t'] for s in candidates]


def check_queues(events, stops, i, kind):
    levels = (1,) if kind == 'A' else (1, 0)
    reports = rows(events, 'report')
    require([e.value for e in reports] == list(levels) and
            [s['report'] for s in prod.pick(stops, 'handler')] == [[level, 18] for level in levels]
            and [s['0x3300'] for s in prod.pick(stops, '0x3300')] == list(levels), 'extra edge')
    for tag, name in (('handler', 'report'), ('display_write', 'state'), ('callback', 'callback'),
                      ('send', 'send'), ('receive', 'receive'), ('controller', 'controller')):
        typed = [s for s in prod.pick(stops, tag) if 'packet' not in s or s['packet'][4] in (0x2c, 0x2d)]
        require(len(typed) == len(rows(events, name)) == len(levels), 'extra '+tag)
        for event, stop in zip(rows(events, name), typed):
            clocked(event, stop, tag)
    result = []
    for level in levels:
        span = [e for e in events if (e.lo >= 36*NS) == (level == 0)]
        result.append(report(span, i, level))
        transition = [(e.r6, e.r5) for e in rows(span, 'transition', r4=RAM['channel'][i]+4)]
        require(transition == ([(0, 1), (1, 2), (2, 3), (3, 4)] if level else [(4, 6), (6, 7), (7, 1)]),
                'different channel transitions')
    return result


def delivery(turn, wake):
    """Distinguish a parked waiter from consuming a previously posted flag."""
    begin = [e for e in turn if e.line < wake.line]
    wait = one(begin, 'wait')
    if rows(begin, 'park'):
        park, deliver = chain(begin, 'park', 'deliver')
        require(not rows(begin, 'ready') and park.r1 == park.task == wait.task == deliver.r0
                and park.r4 == deliver.r4 == wait.flag and deliver.r1 == deliver.bits == wake.r0,
                'different blocked waiter')
        return 'delivered'
    ready = one(begin, 'ready')
    require(ready.r1 == ready.task == wait.task and ready.r4 == wait.flag
            and ready.r3 == ready.bits == wake.r0 and not rows(begin, 'deliver'),
            'different queued flag')
    return 'ready'


def turns(events):
    begin = None
    for j, e in enumerate(events):
        if e.name == 'wait':
            require(begin is None, 'missing exit')
            begin = j
        elif e.name == 'exit' and begin is not None:
            yield events[begin:j+1]
            begin = None


def notifications(events, i, levels):
    status = rows(events, 'status', r0=4)
    notices = rows(events, 'notify', r0=4)
    posts = rows(events, 'post', r1=BIT)
    signals = rows(events, 'signal', r1=BIT)
    sets = posted(events, i)
    require([e.r1 for e in status] == [e.r1 for e in notices] == list(range(3*len(levels)))
            and len(posts) == len(sets) == len(levels), 'wrong notification sequence')
    for s, n in zip(status, notices):
        require(s.line < n.line and s.task == n.task and s.live == n.live, 'wrong subscriber')
    for n, post, signal, commit, level in zip(notices[2::3], posts, signals, sets, levels):
        require(n.line < post.line < signal.line < commit.line and
                n.task == post.task == signal.task == commit.task and post.r4 == n.r1
                and post.r5 == BIT and post.r0 == signal.r0 and n.live == commit.live == level,
                'wrong status origin')
    return sets


def services(events):
    """Match potentially blocking SVC6 invocations on this TCB across context switches."""
    stack = []
    calls = []
    for e in events:
        if e.name == 'svc':
            stack.append(e)
        if e.name == 'resume' and stack:
            call = stack.pop()
            require((call.extra, call.task, call.r4, call.caller) == (e.extra, e.task, e.r4, e.caller),
                    'mismatched service return')
            calls.append((call, e))
    return calls


def pauses(events, begin, end):
    """Include all completed service intervals with a provable duration of at least 1 ms."""
    return [dict(svc=hex(c.extra), lr=hex(c.caller), obj=hex(c.r0), arg=hex(c.r1),
                 ret=hex(r.r0), enter=stamp(c), leave=stamp(r))
            for c, r in services(events) if c.hi + 1_000_000 <= r.lo
            and c.line < end.line and r.line > begin.line]


def history(events, i, read):
    """Last actual byte store, not merely an entry into the conditional setter."""
    writes = [e for e in rows(events, 'write') if e.line < read.line]
    require(read.r0 == read.d7 and read.r14 == read.pc+1, 'wrong D7 read')
    if not writes:
        require(read.d7 == 0, 'not CRT value without a known writer')
        return dict(value=0, source='CRT; no observed setter store')
    last = writes[-1]
    setter = max((e for e in rows(events, 'setter', task=last.task) if e.line < last.line),
                 key=lambda e: e.line, default=None)
    require(setter and setter.r0 == last.r4 and last.r0 == RAM['app'][i]+0xd4
            and setter.r14 == last.caller and read.d7 == (last.r4 & 255)
            and all(e.d7 == read.d7 for e in events if last.line < e.line < read.line),
            'wrong D7 author')
    return dict(value=read.d7, source=hex(last.caller), written=stamp(last))


def display(events, i, turns_, commit, level):
    """Trace one non-reposted event through its own outer worker turn."""
    turn = only([t for t in turns_ if rows(t, 'event6') and one(t, 'event6').live == level],
                'bit-13 turn')
    wake, call, handler, read, accepted, build, built = chain(
        turn, 'wake', 'event6', 'handler', 'defer', 'continue', 'build', 'built')
    require(not rows(turn, 'repost') and not rows(turn, 'skip') and commit.line < wake.line
            and not commit.bits & BIT and wake.r0 & BIT and read.r0 == 0
            and all(e.task == wake.task and e.live == level for e in
                    (call, handler, read, accepted, build, built))
            and handler.r14 == call.pc+5 and handler.r3 == VECTORS[i][1]
            and handler.mode == 1 and (handler.r0, handler.r1) == (6, 0), 'not original bit-13 call')
    require(not any(e.name == 'reset' and not e.r6 & BIT
                    for e in events if commit.line < e.line < wake.line), 'lost bit 13')
    busy = [t for t in turns_ if t[0].line < commit.line < t[-1].line and
            one(t, 'wake').line < commit.line]
    how = delivery(turn, wake)
    result = dict(post=stamp(commit), old=hex(commit.bits), state=how,
                  wait=stamp(turn[0]), wake=stamp(wake), word=hex(wake.r0),
                  at_wake=hex(wake.bits), handler=stamp(handler), d7=history(events, i, read),
                  before9=stamp(one(turn, 'event9')), after9=stamp(one(turn, 'after9')),
                  test=stamp(one(turn, 'test')), test_word=hex(one(turn, 'test').r4),
                  call=stamp(build), ret=stamp(built), exit=stamp(turn[-1]), phase=handler.phase)
    if busy:
        prior = only(busy, 'concurrent worker turn')
        result.update(prior_word=hex(one(prior, 'wake').r0), prior_begin=stamp(one(prior, 'wake')),
                      prior_end=stamp(prior[-1]))
    return result


def movie(events, i, turns_, name, index, pending=False):
    tag = 0x0410003c if index == 3 else 0x0410003f
    message = one(events, 'movie', r0=tag)
    latch = one(events, 'latch', r0=index)
    # The same subscriber can send 80 again while the first latch is
    # pending. Follow its first call after the store, not a random 80.
    sender = [e for e in events if latch.line < e.line and e.task == message.task]
    signal, commit = rows(sender, 'signal')[0], rows(sender, 'set')[0]
    require(message.line < latch.line and message.task == latch.task
            and message.r2 == message.pc+1 and latch.r4 == RAM['latch'][i] and latch.r3 == 1
            and not getattr(latch, name) and getattr(signal, name) == 1
            and signal.line < commit.line and signal.r0 == RAM['signal'][i]
            and signal.r14 == (0x104ad349, 0x10637c91)[i] == latch.r14+10
            and signal.r1 == commit.r6 == 0x80 and commit.r4 == signal.flag
            and commit.r0 == commit.bits | 0x80, 'wrong movie signal')
    if pending:
        require(index == 5 and not rows(events, 'take', r0=5) and not rows(events, 'stop')
                and events[-1].lo > 44*NS and all(e.stop for e in events if e.line >= signal.line),
                'STOP not pending')
        return dict(published=stamp(latch), consumed=None, last_pending=stamp(events[-1]))
    take = one(events, 'take', r0=index)
    require(take.line > commit.line and take.r3 == latch.r4 and take.r2 == getattr(take, name) == 1,
            'movie latch was not taken')
    turn = only([t for t in turns_ if t[0].line < take.line < t[-1].line], 'movie turn')
    poll, done = one(turn, 'event9'), one(turn, 'after9')
    vector = one(turn, 'vector', r0=9)
    require(poll.line < vector.line < take.line < done.line and not getattr(done, name)
            and poll.task == take.task and vector.r14 == poll.pc+5
            and vector.r3 == poll.vector == VECTORS[i][1], 'not event 9')
    call = one(turn, name)
    require(take.line < call.line < done.line, 'wrong movie trigger')
    return dict(published=stamp(latch), consumed=stamp(take), word=hex(one(turn, 'wake').r0),
                phase=take.phase, call=stamp(call))


def timer_packets(events, stops, i):
    """The original stop observer also sees the command-45 packets."""
    traffic = [s for s in stops if s['tag'] in ('send', 'receive') and s['packet'][4] == 0x45]
    n = len(rows(events, 'retry'))
    require(len(traffic) == 2*n, 'wrong timer packet count')
    for tag, name in (('retry_arm', 'retry_arm'), ('retry_call', 'slot'), ('retry', 'retry')):
        hits = prod.pick(stops, tag)
        require(len(hits) == len(rows(events, name)) == n, 'wrong timer callbacks')
        for s, e in zip(hits, rows(events, name)):
            clocked(e, s, tag)
    for j, (tx, rx) in enumerate(zip(traffic[::2], traffic[1::2])):
        require(tx['tag'] == 'send' and rx['tag'] == 'receive' and
                tx['regs'][0] == rx['regs'][4] == RAM['queue'][i]
                and tx['regs'][1] == rx['regs'][0] and tx['packet'][4:] == rx['packet'][4:] == [0x45, 0, 0],
                'foreign retry message')
        prod.order(prod.pick(stops, 'retry_arm')[j], tx, rx,
                   prod.pick(stops, 'retry_call')[j], prod.pick(stops, 'retry')[j])


def scheduler(events, i, kind):
    writes = rows(events, 'row_write')
    require([(e.index108, e.r1) for e in writes] == [(0, 5), (5, 6), (6, 7), (7, 0)]
            and all(e.r0 == e.row == (0xc1819614, 0xc18193b4)[i] for e in writes),
            'wrong row writer')
    set_mask, clear = rows(events, 'mask_set'), one(events, 'mask_clear')
    require(len(set_mask) == (2 if kind == 'R' else 1) and not set_mask[0].mask & 0x80 and
            all(e.r1 == RAM['mask'][i] and e.r0 == 0x80 and e.line < clear.line for e in set_mask)
            and clear.r2 == RAM['mask'][i] and clear.r0 == 0x80 and clear.mask & 0x80
            and one(events, 'latch', r0=5).mask & 0x80 and not writes[-1].mask & 0x80,
            'wrong scheduler inhibit')
    if kind == 'B':
        take = one(events, 'take', r0=5)
        require(take.slot == 1 and take.retry == SITES['retry'][i]+1 and take.mask & 0x80
                and take.live == 1 and take.line < clear.line < writes[-1].line < one(events, 'down').line,
                'wrong pending slot during STOP')
    return [[e.name, stamp(e), hex(e.mask)] for e in set_mask+[clear]]


def coalescing(events, commit, turn):
    """Reconstruct every OR on this object until the outer wake."""
    wake = one(turn, 'wake')
    flags = commit.bits
    changes = []
    for e in events:
        if commit.line <= e.line < wake.line and e.name in ('set', 'reset'):
            require(e.name == 'set' and e.flag == e.r4 == commit.flag and e.flag_id == commit.flag_id
                    and e.bits == flags and e.r0 == flags | e.r6, 'unaccounted flag change')
            if flags != e.r0:
                changes.append(e.r0)
            flags = e.r0
    require(flags == wake.bits, 'wrong flag at return')
    return changes


def service_time(calls, begin, end):
    selected = [(c, r) for c, r in calls if begin.line < c.line and r.line < end.line
                and c.extra == 0x80300500 and c.r0 in (0x1000157, 0x1000158)]
    require(all(a.line < b.line for (_, a), (b, _) in zip(selected, selected[1:]))
            and all(c.caller == 0x1035c4c1 and c.r2 == r.r0 == 0
                    and c.r1 == c.r0-0x1000156 for c, r in selected),
            'overlapping services, wrong wait or nonzero return')
    return dict(counts=dict(Counter(hex(c.r0) for c, _ in selected)),
                min_ns=sum(max(0, r.lo-c.hi) for c, r in selected))


def active(events, turns_, triggers, commit, result):
    """Single 162R. Bracket non-stop observations, subtract only paired clocks."""
    turn = only([t for t in turns_ if rows(t, 'event6', live=0)], 'active turn')
    start = one(turn, 'start')
    after = one(turn, 'after9')
    wake, test = one(turn, 'wake'), one(turn, 'test')
    states = coalescing(events, commit, turn)
    require(states == [0x2000, 0x2004, 0x2104, 0x2106, 0x2186]
            and wake.r0 == test.r4 == 0x2186 and result['event6'][-1]['prior_word'] == '0x4'
            and wake.line < start.line < after.line < test.line and start.phase == 3,
            'not one coalesced active turn')
    last = rows(events, 'svc')[-1]
    packet = rows(events, 'report_send')[-1]
    stop = one(events, 'latch', r0=5)
    require(last.extra == 0x80300500 and last.r0 == 0x1000160 and last.r1 == 0x40
            and last.r2 == 0 and last.caller == 0x1035c4c1 and packet.code == 0x42061001
            and packet.task == last.task == wake.task and packet.line < last.line < stop.line
            and rows(events, 'event9')[-1].line < packet.line and rows(events, 'after9')[-1].line < packet.line
            and rows(events, 'resume')[-1].line < last.line, 'wrong pending worker service')
    a, b = triggers['start'][0], triggers['build'][-1]
    require(wake.hi <= a <= after.lo and after.hi <= test.lo and test.hi <= b,
            'unexpected TP bounds')
    calls = services(events)
    return dict(states=[hex(x) for x in states], write_to_start_ns=a-result['write'],
                start_to_display_ns=b-a, pending_svc=stamp(last),
                before_wake=service_time(calls, commit, wake),
                after_poll=service_time(calls, after, test))


def ownership(events, i):
    """Bind the whole causal chain to the objects sampled in this guest, not a PC or a CPU."""
    receivers, waiters = rows(events, 'receive'), rows(events, 'wait')
    require(receivers and waiters, 'missing controller or worker')
    controller, worker = receivers[0].task, waiters[0].task
    flag, handle = waiters[0].flag, waiters[0].handle
    require(controller and worker and controller != worker and flag and handle
            and all(e.signal == RAM['signal'][i]-4 and e.flag == flag
                    and e.handle == e.flag_id == handle for e in events),
            'display flag changed between publication and consumption')
    channel = {'receive', 'controller', 'channel', 'transition', 'up', 'down', 'down_done',
               'row_read', 'guard', 'retry_arm', 'timer', 'slot', 'retry', 'disconnect',
               'action', 'retry_clear', 'post'}
    display_task = {'wait', 'wake', 'clear', 'worker', 'event9', 'vector', 'after9',
                    'take', 'start', 'started', 'stop', 'stopped', 'event6', 'handler',
                    'defer', 'continue', 'build', 'built', 'test', 'after6', 'exit',
                    'setter', 'write', 'svc', 'resume'}
    for e in events:
        if (e.name in channel or (e.name in ('status', 'notify') and e.r0 == 4)
                or (e.name == 'signal' and e.r1 & BIT) or (e.name == 'set' and e.r6 & BIT)):
            require(e.task == controller, 'foreign controller or display post')
        if e.name in display_task:
            require(e.task == worker, 'foreign display worker or movie dispatch')


def analyze(root):
    i, kind, cfg, lines, stops = envelope(root)
    all_events = parse(lines, i)
    events = [e for e in all_events if e.lo >= 20*NS]
    ownership(events, i)
    late = [e for e in events if e.lo >= 36*NS]
    levels = (1,) if kind == 'A' else (1, 0)
    queues = check_queues(events, stops, i, kind)
    commits = notifications(events, i, levels)
    completed = list(turns(events))
    words = [wake_turn(t, i) for t in completed]
    require(sum(bool(word & BIT) for word in words) == len(levels) == len(rows(events, 'handler'))
            == len(rows(events, 'event6')) == len(rows(events, 'build'))
            and not rows(events, 'repost') and not rows(events, 'skip'), 'alternative display entry')
    triggers = {name: check_dispatch(events, stops, i, name) for name in ('start', 'stop', 'build')}
    digest = sha256()
    with root.with_suffix('.log').open('rb') as raw:
        for block in iter(lambda: raw.read(1 << 20), b''):
            digest.update(block)
    result = dict(run=root.name, master=cfg['master'], binary=cfg['binary'], log=digest.hexdigest(),
                  queues=queues, triggers=triggers,
                  turns=len(words), event6=[display(all_events, i, completed, c, level)
                                            for c, level in zip(commits, levels)])
    for name, index in (('start', 3), ('stop', 5)):
        result[name] = movie(events, i, completed, name, index, kind == 'R' and index == 5)
    timer_packets(events, stops, i)
    result['mask'] = scheduler(events, i, kind)
    writes = rows(all_events, 'write')
    authors = ((0x10543dd3, 0x1054183f, 0x10543e69, 0x105453f1),
               (0x1054025b, 0x1053dd2f, 0x105402f1, 0x10541837))[i]
    require([(e.caller, e.d7, e.r4) for e in writes] ==
            list(zip(authors, (0, 1, 0, 2), (1, 0, 2, 0)))[:2*len(levels)]
            and all(e.r0 == RAM['app'][i]+0xd4 for e in writes), 'wrong D7 history')
    require(len(triggers['start']) == 1 and len(triggers['stop']) == int(kind != 'R')
            and len(rows(events, 'latch')) == len(rows(events, 'movie')) == 2,
            'unexpected movie cause')
    result['writers'] = [[stamp(e), hex(e.caller), e.d7, e.r4] for e in writes]
    accepted, finished = (prod.one(stops, tag)['t'] for tag in ('accepted', 'finished'))
    if kind == 'A':
        require(not any(e.name in ('row_read', 'guard', 'slot', 'down', 'event6', 'handler')
                        for e in late), 'not a stable control')
    else:
        retries = len(prod.pick(stops, 'retry'))
        result['disconnect'] = disconnect(late, i, retries)
        report_at, write_at = (prod.pick(stops, tag)[-1]['t'] for tag in ('handler', '0x3300'))
        down, done = one(late, 'down'), one(late, 'down_done')
        require(down.lo <= write_at <= done.hi and done.line < commits[-1].line,
                'wrong property publication')
        result.update(report=report_at, write=write_at,
                      pauses=pauses(events, down, one(late, 'built')))
        phase = result['event6'][-1]['phase']
        if kind == 'B':
            require(retries and accepted < 36*NS < report_at < finished < write_at
                    and one(late, 'controller').phase == 3 and phase == 0
                    and result['event6'][-1].get('prior_word') == '0x4'
                    and result['event6'][-1]['word'] == '0x2184'
                    and result['event6'][-1]['state'] == 'ready', 'not a deferred disconnect')
        else:
            result['active'] = active(events, completed, triggers, commits[-1], result)
            require(not retries and report_at < write_at < accepted < triggers['start'][0]
                    < triggers['build'][-1] < finished and phase == 3, 'wrong active schedule')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', type=Path, nargs='+')
    for root in parser.parse_args().runs:
        print(json.dumps(analyze(root), sort_keys=True))


if __name__ == '__main__':
    main()
