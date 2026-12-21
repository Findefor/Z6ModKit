"""One-packet, four-deadline HPD 22.5 contrast. No cross-guest causal joins."""

import argparse
from collections import defaultdict, namedtuple
from hashlib import sha256
import json
from pathlib import Path

import check_nikon_hold_origin as origin
from check_nikon_cold import require
from nikon_exmcu_fifo import ledger
from run_nikon_hold_origin import PROBES


ARMS = {316: 'hpd-late', 318: 'hpd-late-318', 319: 'hpd-late-319', 321: 'hpd-late-push-late'}
INPUTS_316 = {
    'C1.70': 'ecc7f5024cf04e9bcdbd7070b58cb5b9c94303293b60b95193380dec4dc9866e',
    'C1.62': '580f3e552c0a00d06fba15d548d371684759d7f7859ec27bf197e0a84e862daa',
}
Probe = namedtuple('Probe', 'line pc cpu r0 r1 r2 r3 r4 r5 r6 r7 sp lr cb arg')
# Independent native addresses, C1.70 then C1.62, not a global relocation.
SITES = {
    'entry': (0x1039942A, 0x10398716), 'clear': (0x1039943A, 0x10398726),
    'send': (0x1039946E, 0x1039875A), 'adapter': (0x10241E66, 0x10241D2A),
    'tx': (0x10241FE0, 0x10241EA4), 'format': (0x10436376, 0x1043548E),
    'sent': (0x10399472, 0x1039875E), 'wait': (0x10399482, 0x1039876E),
    'resume': (0x10399486, 0x10398772), 'decode': (0x10205618, 0x10205618),
    'filter': (0x104363F0, 0x10435508), 'decoded': (0x1020562A, 0x1020562A),
    'rx': (0x10241F66, 0x10241E2A), 'tail': (0x10241FB8, 0x10241E7C),
    'dispatch': (0x10241D66, 0x10241C2A), 'bit2': (0x10241CAE, 0x10241B72),
    'consume': (0x10396B6A, 0x10395E56), 'state': (0x10396E6A, 0x10396156),
    'signal': (0x10396E1A, 0x10396106), 'optional': (0x10397E82, 0x1039716E),
    'wait18': (0x10397E90, 0x1039717C), 'set': (0x1035C98C, 0x1035BA38),
    'source': (0x104924F0, 0x10491620),
    'upper': (0x1045AAFA, 0x10459C26), 'first': (0x1045ACB8, 0x10459DE4),
    'helper': (0x1045C4EE, 0x1045B61A), 'ready': (0x1045C35A, 0x1045B486),
    'wrap': (0x10325C50, 0x103252DC), 'post': (0x1031624C, 0x103158D8),
    'put': (0x1031627A, 0x10315906), 'ack': (0x1031627E, 0x1031590A),
    'get': (0x10315624, 0x10314CB0), 'prepare': (0x10320C76, 0x10320302),
    'choose': (0x10320C8C, 0x10320318), 'call': (0x10320CAE, 0x1032033A),
    'stage': (0x10319978, 0x10319004), 'number': (0x10319988, 0x10319014),
    'four': (0x103199FC, 0x10319088), 'handler': (0x10326E8E, 0x1032651A),
    'notify': (0x10326EC8, 0x10326554), 'stop': (0x1045B990, 0x1045AABC),
    'second': (0x1045ABBA, 0x10459CE6), 'emit': (0x1045ABDE, 0x10459D0A),
    'movie': (0x104774B6, 0x104765E2), 'receive': (0x1031DF24, 0x1031D5B0),
    'queue41': (0x10390C22, 0x1038FF0E),
    'queue42': (0x10390B66, 0x1038FE52), 'deliver': (0x10390792, 0x1038FA7E),
    'transition': (0x1031F668, 0x1031ECF4),
    'six': (0x10326E4A, 0x103264D6), 'six_mode': (0x10326E56, 0x103264E2),
    'event8': (0x10326E72, 0x103264FE), 'table': (0x1031F68C, 0x1031ED18),
    'phase': (0x1031F9C4, 0x1031F050), 'mode': (0x1031FA02, 0x1031F08E),
    'produce': (0x10390C3C, 0x1038FF28), 'finish': (0x1032702E, 0x103266BA),
}


def ordered(*indices):
    require(all(i < j for i, j in zip(indices, indices[1:])), 'wrong native order')


class Trace:
    def __init__(self, build, lines):
        require(build in ('C1.70', 'C1.62'), 'unknown build')
        self.b = int(build == 'C1.62')
        self.pc = {k: v[self.b] for k, v in SITES.items()}
        self.rows = defaultdict(list)
        self.lines = lines
        for line, text in enumerate(lines):
            if text.startswith('XP '):  # ordinal, shape and independent totals validated by ledger()
                row = Probe(line, *(int(v, 16) for v in text.split()[2:]))
                self.rows[row.pc].append(row)

    def matches(self, name, lo, hi, **fields):
        return [r for r in self.rows[self.pc[name]] if lo < r.line < hi
                and all(getattr(r, k) == v for k, v in fields.items())]

    def one(self, name, lo, hi, **fields):
        rows = self.matches(name, lo, hi, **fields)
        require(len(rows) == 1, f'{name}: expected one occurrence, got {len(rows)}')
        return rows[0]

    def job(self, lo, hi, cpu, cb, arg, size, lr):
        """One queue copy, successful return, signal and actual indirect dispatch."""
        put = self.one('put', lo, hi, cb=cb, arg=arg)
        post = self.one('post', lo, put.line, cpu=cpu, r0=cb, r2=size, lr=lr)
        get = self.one('get', lo, hi, cb=cb, arg=arg)
        require((put.cpu, put.r0, put.r1, put.r2, put.r4, put.r5) ==
                (cpu, (0xC23D9F14, 0xC23D7274)[self.b], put.sp, 0x5C, cb, size)
                and put.r6 == post.r1 and get.cpu == 0 and get.r1 == cb,
                'wrong queue, source, copy length or callback')
        ack = self.one('ack', put.line, get.line, cpu=cpu, sp=put.sp, r4=cb, r5=size)
        require(ack.r0 == 1, 'queue copy failed')
        signal = self.one('set', ack.line, get.line, cpu=cpu, sp=put.sp,
                          r0=put.r0-0x2C, r1=1, r4=cb, r5=size)
        ordered(post.line, put.line, ack.line, signal.line, get.line)
        return put, get


def exchange(trace, tx, packet, next_rx, lo, hi, deep):
    b, pc, one = trace.b, trace.pc, trace.one
    obj = (0xC18682AC, 0xC1867E2C)[b]
    entry = one('entry', lo, tx, cpu=0, r1=0, lr=(0x1039C5FB, 0x1039B8E7)[b])
    clear = one('clear', entry.line, tx, cpu=0, r0=obj, r1=4)
    send = one('send', clear.line, tx, cpu=0, sp=clear.sp)
    adapter = one('adapter', send.line, tx, cpu=0, r0=send.r0, lr=pc['sent']+1)
    desc = one('tx', adapter.line, tx, cpu=0, cb=2, arg=send.r0, lr=adapter.lr)
    if deep:
        one('format', desc.line, tx, cpu=0, r0=2)
    rx = packet['rx_line']
    sent = one('sent', tx, rx, cpu=0, r0=1, sp=clear.sp)
    wait = one('wait', sent.line, rx, cpu=0, r0=obj, r1=4, r2=clear.sp, r3=3000, sp=clear.sp)
    require(not trace.matches('consume', wait.line, rx, r0=0x03030001)
            and not trace.matches('resume', wait.line, rx, cpu=0, sp=wait.sp),
            'competing event or earlier return')
    end = min(next_rx, hi)
    decode = one('decode', rx, end, cpu=0, r1=4, r3=(0x104362FF, 0x10435417)[b], r7=9)
    decoded = one('decoded', decode.line, end, cpu=0, r1=(0x10241EA1, 0x10241D65)[b], r7=9)
    if deep:
        one('filter', decode.line, decoded.line, cpu=0, r0=decode.r0, r1=4)
    adapter = one('rx', decoded.line, end, cpu=0, r0=decoded.r0, r4=3, r7=9)
    tail = one('tail', adapter.line, end, cpu=0, r0=0x03030021, r2=pc['dispatch']+1)
    dispatch = one('dispatch', tail.line, end, cpu=0, r0=tail.r0, r1=0)
    bit = one('set', dispatch.line, end, cpu=0, r0=(0xC2B2352C, 0xC2B2086C)[b], r1=2)
    event = one('bit2', bit.line, end, cpu=0, r0=0x03030001, r1=0, r2=pc['consume']+1, r5=2)
    use = one('consume', event.line, end, cpu=0, r0=event.r0, r1=0, r2=event.r2, lr=event.pc+3)
    state = one('state', use.line, end, cpu=0, r0=0, lr=use.lr)
    wake = one('signal', wait.line, end, cpu=0, r0=obj, r1=4)
    resume = one('resume', wait.line, end, cpu=0, sp=wait.sp, r0=1)
    ordered(state.line, wake.line, resume.line)
    require(wake.lr == use.lr and wake.sp == use.sp, 'different event callback')
    return resume.line


def stages(trace, tx, rx, resume, stop, hi):
    one, b, pc = trace.one, trace.b, trace.pc
    obj = (0xC296E230, 0xC296B570)[b]
    source = one('source', tx, stop, cpu=1, r0=0x43040109, r1=3)
    trigger = one('set', source.line, stop, cpu=1, r0=obj, r1=0x1000, lr=source.lr, sp=source.sp)
    first = one('upper', trigger.line, stop, cpu=1, r0=0x1000)
    state = one('first', first.line, stop, cpu=1, r0=1)
    helper = one('helper', state.line, stop, cpu=1, lr=(0x1045C307, 0x1045B433)[b])
    ready = one('ready', helper.line, stop, cpu=1, r0=3)
    message = one('movie', ready.line, stop, cpu=1, r0=0x04180101, r1=3)
    wrap = one('wrap', message.line, stop, cpu=1)
    put, get = trace.job(wrap.line, stop, 1, pc['prepare']+1, 0, 1, wrap.pc+15)
    require(resume < get.line and (put.line < rx or resume < put.line), 'ambiguous readiness')
    prep = one('prepare', get.line, stop, cpu=0, r0=get.r0, r1=get.cb, lr=get.pc+3)
    choose = one('choose', prep.line, stop, cpu=0, r0=0, r1=4)
    call = one('call', choose.line, stop, cpu=0, r0=pc['stage']+1, r2=2)
    push, take = trace.job(call.line, stop, 0, call.r0, 0x400, 2, call.pc+5)
    stage = one('stage', take.line, stop, cpu=0, r0=take.r0, r1=take.cb, lr=take.pc+3)
    number = one('number', stage.line, stop, cpu=0, r0=4)
    four = one('four', number.line, stop, cpu=0, r0=4, lr=stage.lr)
    handler = one('handler', four.line, stop, cpu=0, r0=4, lr=stage.lr)
    one('notify', handler.line, stop, cpu=0, r0=0, r2=4, lr=stage.lr, sp=take.sp)
    notify = one('stop', stop, stop+2, cpu=0, r0=0, r2=4, lr=stage.lr, sp=take.sp)
    set20 = one('set', notify.line, hi, cpu=0, r0=obj, r1=0x20, lr=stage.lr, sp=take.sp)
    upper = one('upper', set20.line, hi, cpu=1, r0=0x20)
    branch = one('second', upper.line, hi, cpu=1, r0=2, r5=0x20)
    emit = one('emit', branch.line, hi, cpu=1, r0=0x04180001, r1=0)
    require(not trace.matches('helper', upper.line, emit.line), 'unexpected second helper')
    movie = one('movie', emit.line, hi, cpu=1, r0=emit.r0, r1=0)
    receive = one('receive', movie.line, hi, cpu=1, r0=emit.r0, r1=0)
    last = receive.line
    for n, cpu, lr in [(5, 1, (0x1031EB25, 0x1031E1B1)[b]), (6, 0, (0x10320D25, 0x103203B1)[b])]:
        _, dispatch = trace.job(last, hi, cpu, take.cb, n << 8, 2, lr)
        callback = one('stage', dispatch.line, hi, cpu=0, r0=dispatch.r0, r1=take.cb, lr=stage.lr)
        require(callback.sp == dispatch.sp, 'different stage callback stack')
        last = one('number', callback.line, hi, cpu=0, r0=n, lr=stage.lr, sp=dispatch.sp-24).line
        require(not trace.matches('get', dispatch.line, last, cpu=0)
                and len(trace.matches('stage', dispatch.line, last, cpu=0)) == 1,
                'different dispatch before stage number')
    return dict(ready_put=put.line, ready_get=get.line, stage4_put=push.line,
                stage4_get=take.line, mask20=set20.line, consumer=upper.line, stage6=last)


def stock_transitions(trace, image):
    """Check every depth TBB visit against the hashed build's actual ROM bytes."""
    base = (0x1190A57C, 0x118F1CC4)[trace.b]
    obj = (0xC1868A70, 0xC18685F0)[trace.b]
    rows = trace.rows[trace.pc['table']]
    require(rows, 'no transition visits')
    for r in rows:
        offset = base-origin.LOAD+20*r.r7+r.r1
        require(r.cpu == 0 and r.r4 == obj and r.arg == obj+0x80 and r.r2 == base
                and r.cb == r.r1 < 20 and r.r7 < 18 and r.r0 < 18
                and 0 <= offset < len(image) and r.r0 == image[offset],
                'wrong state object, event or ROM transition')
    return len(rows)


def state_order(rows, stage6, delivered, closed):
    """Require the complete state-changing prefix, not independent sightings."""
    actual = [(r.r1, r.r7, r.r0) for r in rows]
    expected = [(0x11, 9, 6)]
    if closed:
        expected += [(12, 6, 8), (16, 8, 9), (8, 9, 14)]
    else:
        expected += [(8, 6, 6), (12, 6, 8)]
    require(actual == expected and all(r.cpu == 0 and r.cb == r.r1 and r.r4 == rows[0].r4
                                       for r in rows), 'different transition or instance')
    if closed:
        ordered(rows[0].line, delivered, rows[1].line, rows[2].line, stage6, rows[3].line)
    else:
        ordered(rows[0].line, stage6, rows[1].line, delivered, rows[2].line)
    return actual


def delivery42(trace, resume, optional, six, received):
    # #90 has no physical removal probe. One observed call site is
    # not a slot/generation witness; never pick a duplicate by proximity.
    # Resume is not a queue reset. Reject a pending earlier instance
    # even when its submission precedes the packet under examination.
    events = sorted((r.line, kind, r) for kind, field in (
        ('queue42', 'r5'), ('queue41', 'r5'), ('deliver', 'r0'), ('receive', 'r0'))
        for r in trace.matches(kind, -1, received.line+1, **{field: received.r0}))
    require(events and [k for _, k, _ in events] ==
            ['queue42', 'deliver', 'receive'] * (len(events)//3),
            'AMBIGUOUS: unmatched or overlapping 42 before receive')
    queued = events[-3][2]
    ordered(resume, optional, queued.line)
    target = trace.pc['receive']+1
    require(queued.pc == trace.pc['queue42'] and queued.cpu == 0 and
            queued.r6 == target and queued.r1 == queued.r4 and
            queued.r0 == (0xC21DE2C0, 0xC21DB680)[trace.b], 'different queue42 source')
    call = trace.one('deliver', resume, received.line, r0=received.r0)
    require(call.cpu == received.cpu == 0 and call.r1 == received.r1 == 0
            and call.r5 == target and call.sp == received.sp and received.lr == call.pc+3,
            'different delivery invocation')
    ordered(optional, queued.line, six)
    ordered(queued.line, call.line, received.line)
    return queued, call


def sixth_call(trace, number_line, hi):
    # Only the dispatcher, not arbitrary asynchronous probes, starts a
    # new job. Stage saves six words; its tail restores them. The 6
    # handler saves two words, restores them and tail-calls transition.
    one, pc = trace.one, trace.pc
    number = one('number', number_line-1, number_line+1, cpu=0, r0=6)
    stack, lr = number.sp+24, pc['get']+3
    require(number.lr == lr and number.r1 == (0xC1868A70, 0xC18685F0)[trace.b],
            'wrong sixth job context')
    handler = one('six', number.line, hi, cpu=0, r0=6, r1=number.r1, sp=stack, lr=lr)
    mode = one('six_mode', handler.line, hi, cpu=0, r0=0, r1=number.r1, sp=stack-8, lr=lr)
    event = one('event8', mode.line, hi, cpu=0, r0=8, r1=number.r1, sp=stack, lr=lr)
    entry = one('transition', event.line, hi, cpu=0, r0=8, r1=number.r1, sp=stack, lr=lr)
    require(not any(trace.matches(name, number.line, entry.line, cpu=0)
                    for name in ('get', 'stage', 'number')),
            'new CPU0 dispatch inside sixth call')
    return event, entry


def sixth_decision(trace, entry, hi):
    decision = trace.one('table', entry.line, hi, cpu=0, r1=8)
    require(decision.sp == entry.sp-48 and decision.r4 == entry.r1
            and not any(trace.matches(name, entry.line, decision.line, cpu=0)
                        for name in ('get', 'stage', 'number', 'transition', 'table')),
            'different dispatch or transition at sixth table lookup')
    return decision


def completion(trace, resume, six, hi, closed, deep):
    one, b, pc = trace.one, trace.b, trace.pc
    obj = (0xC296E230, 0xC296B570)[b]
    delivered = one('receive', resume, hi, cpu=0, r0=0x04190042, r1=0)
    require((delivered.line < six) == closed, 'unexpected order of stage 6 and delivery')
    callback_lr = pc['deliver']+3
    require(delivered.lr == callback_lr, 'different event source')
    _, get42 = trace.job(delivered.line, hi, 0, (0x10316371, 0x103159FD)[b], 0, 0, callback_lr)
    result = dict(delivery42=delivered.line, dispatch42=get42.line)
    if deep:
        optional = one('optional', resume, six, cpu=0, r0=0)
        require(not trace.matches('wait18', resume, six), 'alternate wait')
        queued, call42 = delivery42(trace, resume, optional.line, six, delivered)
        result.update(deliver_call42=call42.line, extraction42=None)
        event, entry = sixth_call(trace, six, hi)
        table = trace.matches('table', resume, hi)
        last = one('table', max(delivered.line, event.line), hi, cpu=0, r1=8 if closed else 12)
        result.update(post42=queued.line, transitions=state_order(
            [r for r in table if r.line <= last.line], event.line, delivered.line, closed))
        require(queued.line < table[0].line and event.r1 == last.r4, 'different state object or post')
        step = one('table', delivered.line, hi, cpu=0, r1=12)
        one('transition', get42.line, step.line, cpu=0, r0=12, lr=pc['get']+3, sp=get42.sp)
        sixth_decision(trace, entry, hi)
        if closed:
            phase = one('phase', last.line, hi, cpu=0, r0=6, r4=last.r4)
            mode = one('mode', phase.line, hi, cpu=0, r0=3, r4=last.r4)
            produce = one('produce', mode.line, hi, cpu=0, r4=3, r0=pc['receive']+1)
            queued41 = one('queue41', produce.line, hi, cpu=0, r5=0x04190041, r6=pc['receive']+1)
            dispatch41 = one('deliver', queued41.line, hi, cpu=0, r0=0x04190041, r5=pc['receive']+1)
    if not closed:
        if deep:
            require(not trace.matches('queue41', resume, len(trace.lines), r5=0x04190041)
                    and not trace.matches('finish', six, len(trace.lines)), 'unexpected late finish')
        for name, fields in [('receive', {'r0': 0x04190041}), ('receive', {'r0': 0x041B0060}),
                             ('set', {'r0': obj, 'r1': 0x40}), ('upper', {'r0': 0x40})]:
            require(not trace.matches(name, resume, len(trace.lines), **fields), 'unexpected finish')
        return result

    seen = one('receive', six, hi, cpu=0, r0=0x04190041, r1=0)
    if deep:
        ordered(queued41.line, dispatch41.line, seen.line)
    require(seen.lr == callback_lr, 'different finish event source')
    _, get41 = trace.job(seen.line, hi, 0, (0x1031A23B, 0x103198C7)[b], 0, 0, callback_lr)
    cb = (0x1031A18B, 0x10319817)[b]
    _, sub2 = trace.job(get41.line, hi, 0, cb, 2, 1, (0x1031A20F, 0x1031989B)[b])
    done = one('receive', sub2.line, hi, cpu=0, r0=0x041B0060, r1=(0xC23DBBF0, 0xC23D8F50)[b])
    _, sub3 = trace.job(done.line, hi, 0, cb, 3, 1, (0x1031EB25, 0x1031E1B1)[b])
    signal = one('set', sub3.line, hi, cpu=0, r0=obj, r1=0x40, lr=pc['finish']+5)
    if deep:
        one('finish', sub3.line, signal.line, cpu=0, sp=signal.sp)
    upper = one('upper', signal.line, hi, cpu=1, r0=0x40)
    one('upper', upper.line, hi, cpu=1, r0=0x80)
    return dict(result, delivery41=seen.line, delivery60=done.line, mask40=signal.line)


def bracket(lines, pos):
    """XP is ordered, not timestamped. Bound by neighbouring TP and SIO clocks."""
    def clock(i):
        text = lines[i]
        if text.startswith('TP '):
            return int(text.split()[1])
        if text.startswith('XQ ') and not text.startswith('XQ total'):
            return int(text.split()[2])
    a, b = [next(t for i in indices if (t := clock(i)) is not None)
            for indices in (range(pos-1, -1, -1), range(pos+1, len(lines)))]
    require(a <= b, 'reversed time bracket')
    return a, b


def native(lines, data, due, capture, deep, *, image=None):
    trace = Trace(capture['inputs']['build'], lines)
    if deep:
        require(image and sha256(image).hexdigest() == capture['inputs']['master'], 'wrong state master')
        checked = stock_transitions(trace, image)
    targets = [p for p in data['packets'] if p['due_ns'] == due and p['sha'] == origin.PUSH_SHA]
    require(len(targets) == 1, 'missing or competing scheduled instance')
    packet = targets[0]
    require(packet['rx_line'] is not None and not packet['reuse'] and packet['drop_ns'] is None
            and due <= packet['push_ns'] <= packet['take_ns'] <= packet['rx_ns'] < due+200_000,
            'missing or delayed full SIO transfer')
    ack = capture['result']['start_ns']
    stop_ns = capture['result']['stop_ns']
    requests = [r for r in data['requests'] if ack < r['ns'] < stop_ns and
                (r['op'], r['subtype']) == (0x0109, 2)]
    require(len(requests) == 1 and requests[0]['reply'] is None, 'missing, ambiguous or auto-replied TX')
    request = requests[0]
    tx, rx = request['line'], packet['rx_line']
    other = [r for r in data['requests'] if tx < r['line'] < rx and r['op'] == 0x0208]
    received = [p for p in data['packets']+data['reuse']
                if p['rx_line'] is not None and tx < p['rx_line'] < rx]
    require(other and [r['reply'] for r in other] == [p['id'] for p in received]
            and all(p['sha'] != packet['sha'] and 'take_ns' in p for p in received),
            'missing or competing interposed reply')
    cutoff = capture['writers'][-1]['ns']
    require(cutoff < request['ns'] < due and packet['rx_ns'] < stop_ns, 'not the early-stop request')
    clear, = [i for i, t in enumerate(lines) if t.startswith(f'HO write {cutoff} 2608 ')]
    stop, = [i for i, t in enumerate(lines) if t == f"TP {stop_ns} stop 0 {trace.pc['stop']} 0"]
    hi = next(i for i, t in enumerate(lines) if t.startswith('TP ') and int(t.split()[1]) > 33_000_000_000)
    following = min(p['rx_line'] for p in data['packets']+data['reuse']
                    if p['rx_line'] is not None and p['rx_line'] > rx)
    # CPU1 clears IN_MODE before wire TX, but on C1.62 CPU0 has
    # already prepared the command. Do not order entry after that store.
    lo = max(i for i in range(tx) if lines[i].startswith('XQ '))
    ordered(lo, clear, tx, rx, stop, hi)
    resume = exchange(trace, tx, packet, following, lo, stop, deep)
    route = stages(trace, tx, rx, resume, stop, hi)
    closed = bool(capture['hpd_phase']['close']['mov'])
    require((resume < route['ready_put']) == closed, 'changed readiness order')
    result = completion(trace, resume, route['stage6'], hi, closed, deep)
    indices = dict(route, tx=tx, rx=rx, resume=resume, stop=stop)
    return dict(rom_visits=checked if deep else None, packet_id=packet['id'], request_ns=request['ns'], due_ns=due,
                intervening_0208=[p['id'] for p in received],
                push_ns=packet['push_ns'], take_ns=packet['take_ns'], rx_ns=packet['rx_ns'],
                stop_ns=stop_ns, rx_to_stop_ns=stop_ns-packet['rx_ns'], lines=indices,
                ready_put_ns=bracket(lines, route['ready_put']), resume_ns=bracket(lines, resume),
                completion=result)


def control_projection(lines):
    return [t for t in lines if not t.startswith(('XP ', 'XQ ', 'XT ', 'HC ', '{"arm"'))
            and ' of wall time for ' not in t]


def observe(directory, master, arm, probe):
    cap = origin.capture(directory, master, arm, binary=PROBES[probe])
    require(cap['host'] == 'PASS' and 'hpd_phase' in cap, 'unmatched guest')
    raw = directory.with_suffix('.log').read_bytes()
    require(sha256(raw).hexdigest() == cap['log'], 'log changed during read')
    lines = raw.decode().splitlines()
    lines = lines[lines.index("Case: "+cap['inputs']['build']+" record")+1:]
    phase = cap['hpd_phase']
    for name, rows in [('arm', 6), ('sync', 650 if phase['close']['mov'] else 651)]:
        channel = phase['avc'][name]
        require(channel['rows'] == rows and channel['end'] ==
                ('not_registered' if probe == 'control' else 'absent'), 'wrong AVC coverage or end')
    if phase['close']['mov']:
        origin.confirm_late_hpd(cap)
    else:
        require(not phase['close']['stages'] and not phase['first_active_gate']
                and not phase['iip_after_cutoff'], 'unexpected recovery')
    fingerprints = {file: sha256((directory/'replay'/'record'/file).read_bytes()).hexdigest()
                    for file in ('ddc.jsonl', 'events.jsonl')}
    if probe == 'control':
        require(not any(t.startswith(('XP ', 'XQ ', 'XT ', 'HC ')) for t in lines),
                'unexpected extra probe on parent')
    return cap, lines, fingerprints


def equivalent(original, observed):
    left, before, saved = original
    right, after, actual = observed
    def common(cap):
        phase = {k: v for k, v in cap['hpd_phase'].items() if k != 'avc'}
        return dict(cap, log=None, inputs=dict(cap['inputs'], binary=None), hpd_phase=phase)
    require(left['inputs']['binary'] != right['inputs']['binary'] and saved == actual
            and common(left) == common(right) and control_projection(before) == control_projection(after),
            'observer altered control or self-comparison')


def replay(root, originals, master, build):
    runs = {}
    image = master.read_bytes()
    suffix = build.replace('C1.', '1')
    for key, arm in ARMS.items():
        control = (originals/('hpdlate'+('push' if key == 321 else '')+suffix) if key in (316, 321)
                   else root/f'plain{key}-{suffix}')
        baseline = observe(control, master, arm, 'control')
        require(baseline[0]['inputs']['build'] == build, 'wrong build')
        for probe, prefix in [('phase', 'e'), ('depth', 'd')]:
            if probe == 'depth' and key not in (318, 319):
                continue
            current = observe(root/f'{prefix}{key}-{suffix}', master, arm, probe)
            equivalent(baseline, current)
            cap, lines, fingerprints = current
            if key == 316:
                reference = cap
                inputs = {k: v for k, v in cap['inputs'].items() if k != 'binary'}
                payload = json.dumps(inputs, sort_keys=True, separators=(',', ':')).encode()
                require(sha256(payload).hexdigest() == INPUTS_316[build], 'changed reference inputs')
            else:
                peer = dict(cap, inputs=dict(cap['inputs'], binary=PROBES['phase']))
                contrast = origin.compare(reference, peer, arm)
                require(not contrast['start_delta_ns'] and reference['writers'] == cap['writers']
                        and reference['notification'] == cap['notification']
                        and reference['hpd_phase']['stored_ns'] == cap['hpd_phase']['stored_ns']
                        and reference['hpd_phase']['iip']['cutoffs'] == cap['hpd_phase']['iip']['cutoffs'],
                        'earlier path changed')
                if key == 321:
                    origin.confirm_late_hpd_pair(reference, cap)
            require(bool(cap['hpd_phase']['close']['mov']) == (key in (316, 318)), 'wrong closure')
            data = ledger(lines, cap['inputs']['timed_exmcu'])
            path = native(lines, data, key*100_000_000, cap, probe == 'depth', image=image)
            runs[prefix+str(key)] = dict(capture=cap, control_log=baseline[0]['log'],
                                         files=fingerprints, ledger=data, native=path)
    return runs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=('C1.70', 'C1.62'))
    for arg in ('root', 'originals', 'master'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    print(json.dumps(replay(args.root, args.originals, args.master, args.build), sort_keys=True))
