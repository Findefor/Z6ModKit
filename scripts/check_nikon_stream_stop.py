"""One accepted stock REC: distinguish the movie-owner request, UI key and actual stage job."""
import argparse
import json
from collections import namedtuple
from pathlib import Path
from struct import pack
from unittest.mock import patch

import check_nikon_exmcu_phase as xp
import check_nikon_producer as producer
from check_nikon_producer import (KEYS, ddc, fidelity, life, observed, one, order, pick,
                                  require, verify_flow)
from nikon_stream_stop_probe import SITES

# After a BLX, GDB can stop on the callee in the single step itself. Only
# normalize a logged step at one of these destinations for the old binder.
STEPS = {
    's35_pop': ('s35_done', 's35_work', 'dispatch'),
    's35_get': ('phase', 's35_prepare'),
    's35_call': ('s35_post',),
    's35_select': ('s35_wrap',),
}


def bind(lines, trace, sites, cells, key4, base=life.bind):
    names = {pc: tag for tag, pc in sites.items()}
    require(len(names) == len(sites), 'duplicate site')
    previous = None
    joined = []
    for line in lines:
        joined.append(line)
        s = line.split()
        if s[:1] == ['TP'] and s[2] == 'stop':
            cpu, pc, step = map(int, s[3:])
            name = names.get(pc)
            if step == 7 and previous and name in STEPS.get(previous[1], ()):
                require(cpu == previous[0] and previous[2] == 0, 'foreign single step')
                joined[-1] = ' '.join(s[:-1] + ['0'])
            previous = cpu, name, step
    return base(joined, trace, sites, cells, key4)


def task(row):
    tcb, tid = row['tasks35'][row['cpu']]
    require(tcb and tid, 'no task')
    return row['cpu'], tcb, tid


def same(cpu, *rows):
    first = task(rows[0])
    require(first[0] == cpu and all(task(r) == first for r in rows), 'different CPU or task')
    return hex(first[2])


def match(rows, tag, **regs):
    return [s for s in rows if s['tag'] == tag and
            all(s['regs'][int(k[1:])] == v for k, v in regs.items())]


def only(rows, tag, **regs):
    return one(match(rows, tag, **regs), tag)


def owner_ring(rows, source, target, i, data):
    """Match one 36-byte owner-ring record, not just the callback pointer."""
    cb = SITES[target][i]+1
    put = only(rows, 's35_ring', r5=cb)
    get = only(rows, 's35_pop', r1=cb)
    dest = one(rows, target)
    order(source, put, get, dest)
    count, head, last, slot, fn, byte = put['ring35']
    base = (0xc23e3344, 0xc23e06a0)[i]
    require(last == fn == cb and 0 <= head < 80 and 0 <= count < 79 and
            slot == base+36*((head+count) % 80) and byte == data and
            put['regs'][0] == count+1 and put['regs'][4] == base and
            put['regs'][8:11] == [0, source['regs'][1], 1] and
            source['regs'][:3] == [cb, put['regs'][9], 1], 'owner source or slot')
    require(get['ring35'][3:] == [slot, cb, data] and
            get['ring35'][1] == (head+count+1) % 80 and get['regs'][0] == slot+4 and
            get['regs'][:14] == dest['regs'][:14] and dest['regs'][14] == SITES['s35_pop'][i]+3,
            'owner dispatch')
    same(source['cpu'], source, put)
    same(1, get, dest)
    return dest


def stage_job(rows, i, callback, data, lr, cpu):
    """Bind the byte source through the exact 5C-byte copy and actual dequeue."""
    cb = callback['regs'][15]+1
    queue = (0xc23d9f14, 0xc23d7274)[i]
    post = only(rows, 's35_post', r0=cb)
    put = only(rows, 's35_put', r4=cb)
    ack = only(rows, 's35_ack', r4=cb)
    signal = only(rows, 's35_signal', r4=cb)
    get = only(rows, 's35_get', r1=cb)
    pulls = [s for s in pick(rows, 's35_receive') if signal['t'] < s['t'] < get['t']]
    require(pulls, 'missing dequeue')
    pull = pulls[-1]
    order(post, put, ack, signal, pull, get, callback)
    r = post['regs']
    require(r[14] == lr and r[2] == len(data) and post['data35'] == data.hex() and
            put['regs'][:3] == [queue, r[13]-0x70, 0x5c] and
            all(s['regs'][13] == put['regs'][1] and
                s['regs'][4:8] == [cb, len(data), r[1], r[3]] for s in (put, ack, signal)) and
            ack['regs'][0] == 1 and signal['regs'][:2] == [queue-0x2c, 1],
            'callback source, copy, return or signal')
    record = (pack('<II', cb, r[3])+data).ljust(0x5c, b'\0').hex()
    require(all(s['job35'] == record for s in (put, ack, signal, get, callback)), 'changed job')
    base, width, cap, count, head = put['queue35']
    require((base, width, cap) == (queue+24, 0x5c, 60) and 0 <= count < cap and
            0 <= head < cap, 'queue shape')
    slot = (head+count) % cap
    require(ack['queue35'] == [base, width, cap, count+1, head] and
            pull['regs'][0] == queue and pull['queue35'][:3] == [base, width, cap] and
            pull['queue35'][4] == slot and pull['queue35'][3] > 0 and
            get['queue35'] == [base, width, cap, pull['queue35'][3]-1, (slot+1) % cap] and
            get['regs'][0] == base+slot*0x5c and get['regs'][:14] == callback['regs'][:14] and
            callback['regs'][14] == SITES['s35_get'][i]+3, 'wrong queue slot or callback')
    same(cpu, post, put, ack, signal)
    same(0, pull, get, callback)
    return post, put, ack, get


def check_key(rows, key, i, auto):
    """Actual +118 load and tail, reason byte, phase veto, reservation and owner work."""
    obj = (0xc1819614, 0xc18193b4)[i]
    reason = 5 if auto else 1
    can, test, tail, handle, store, request, check, result, send = (
        one(rows, tag) for tag in ('can', 's35_test', 's35_tail', 's35_handle', 's35_reason',
                                   's35_request', 's35_check', 's35_result', 's35_send'))
    order(key, can, test, tail, handle, store, request, check, result, send)
    require(key['phase'] == 3 and key['args'] == [2 if auto else 0, reason]
            and key['regs'][0] == key['obj35'][0] == obj and
            key['regs'][14] == (0x1020d26d, 0x1020d23f)[i] and not can['regs'][0] and
            key['obj35'] == test['obj35'] == handle['obj35'] and
            test['regs'][4:6] == [key['regs'][1], obj] and
            test['regs'][0] == key['obj35'][3] == 1 and not pick(rows, 's35_empty') and
            tail['regs'][0] == key['args'][0] and key['obj35'][1:3] == [6, 0] and
            handle['regs'][:2] == [obj, reason] and handle['regs'][13:15] == key['regs'][13:15]
            and store['regs'][4:6] == [obj, reason], 'key object or +118 branch')
    require(request['regs'][14] == (0x1024704f, 0x10246f13)[i] and request['byte35'] == 0
            and request['phase'] == 3 and not check['regs'][0] and not result['regs'][0] and
            send['regs'][1] == request['regs'][0] and send['byte35'] == 0, 'STOP request veto')
    ui = same(0, key, can, test, tail, handle, store, request, check, result, send)
    work = owner_ring(rows, send, 's35_work', i, 0)
    return ui, work


def stages(rows, work, stop, i, auto):
    edge = only(rows, 'movie_edge', r1=5)
    store = only(rows, 'movie_store', r4=5)
    admit, select, wrap, prepare, choose, call, phase, four, state, notify = (
        one(rows, k) for k in ('s35_admit', 's35_select', 's35_wrap', 's35_prepare', 's35_choose',
                                's35_call', 'phase', 's35_four', 's35_state', 's35_notify'))
    number = only(rows, 's35_number', r0=4)
    order(work, edge, store, admit, select, wrap, prepare, choose, call, phase,
          number, four, state, notify, stop)
    require(work['byte35'] == 0 and edge['regs'][0] == (4 if auto else 3) and
            edge['regs'][0] == store['movie35'] and store['regs'][5] == (0xc23e2bbc, 0xc23dff1c)[i]
            and admit['regs'][0] == 1 and admit['movie35'] == 5 and
            wrap['regs'][14] == select['regs'][15]+5 and wrap['byte35'] == 0, 'movie owner edge')
    first = stage_job(rows, i, prepare, b'\0', SITES['s35_wrap'][i]+15, 1)
    job = stage_job(rows, i, phase, b'\0\4', SITES['s35_call'][i]+5, 0)
    order(wrap, *first, prepare, choose, call, *job, phase)
    require(first[0]['regs'][1] == wrap['regs'][0] and first[0]['regs'][3] == wrap['regs'][1]
            and choose['regs'][:2] == [0, 4]
            and call['regs'][:4] == job[0]['regs'][:4] and call['regs'][1] == call['regs'][13]
            and number['regs'][0] == four['regs'][0] == 4 and state['regs'][2] == 4
            and state['regs'][0] == (0xc1868a70, 0xc18685f0)[i] and state['phase'] == 3
            and notify['phase'] == stop['phase'] == 4 and notify['regs'][:15] == stop['regs'][:15]
            and stop['regs'][0] == 0 and stop['regs'][2] == 4
            and stop['regs'][13:15] == phase['regs'][13:15], 'stage 4 tail')
    return dict(owner_task=same(1, work, edge, store, admit, select, wrap, first[0]),
                phase_task=same(0, prepare, choose, call, job[0], phase, number, four, state, notify, stop),
                owner5=store['t'], ready_ack=first[2]['t'], ready_slot=hex(first[3]['regs'][0]),
                ready_depth=first[2]['queue35'][3], prepare=prepare['t'], choose=choose['t'],
                post=job[0]['t'], slot=hex(job[3]['regs'][0]), depth=job[2]['queue35'][3],
                put=job[1]['t'], ack=job[2]['t'], dispatch=job[3]['t'], store=state['t'], stop=stop['t'])


def key_copy(copy, copied, device, key):
    """The device queue changes linkage and priority. The key payload must survive."""
    order(copy, copied, device, key)
    ptr = copied['regs'][0]
    require(ptr == device['regs'][1] == key['regs'][7] and key['regs'][1] == ptr+0x1c
            and key['regs'][5] == device['regs'][0] and
            len(copy['record35']) == 17 and copy['record35'] == copied['record35']
            and device['record35'][3:] == copied['record35'][3:] and
            device['record35'][:10] == key['msg35'] and key['msg35'][2] == ptr
            and key['msg35'][4] == 0x05000000 and key['msg35'][7] & 0xffff ==
            int.from_bytes(bytes(key['args']), 'little'), 'different UI record')
    same(0, key, device)
    same(copy['cpu'], copy, copied)


def device_message(rows, key, i, automatic):
    """Both origins call the same copier. Bind its input, allocation, send and receipt."""
    lr = ((0x1020e893, 0x1020e867) if automatic else (0x1020eea9, 0x1020ee63))[i]
    ptr = key['regs'][7]
    copy = only(rows, 's35_copy', r1=0x05000000)
    copied = only(rows, 's35_copied', r0=ptr)
    delivery = only(rows, 's35_device_send', r1=ptr)
    device = only(rows, 's35_device', r1=ptr)
    order(copied, delivery, device)
    require(copy['regs'][14] == delivery['regs'][14] == lr
            and copy['regs'][13] == copied['regs'][13] == delivery['regs'][13]-8
            and copy['regs'][0] == delivery['regs'][13]+4
            and copy['regs'][4] == delivery['regs'][0] == device['regs'][0]
            and delivery['record35'] == copied['record35'], 'different device message')
    same(int(automatic), copy, copied, delivery)
    key_copy(copy, copied, device, key)
    return copy, copied, delivery, device


def manual(rows, key, i):
    require(not match(rows, 'movie_store', r4=4) and not match(rows, 's35_ui', r0=0x0410003e)
            and not match(rows, 's35_movie', r0=0x04180101) and not pick(rows, 's35_form'),
            'prior automatic owner path')
    path = [r for r in rows if r['t'] < key['t']]
    copy, copied, delivery, device = device_message(path, key, i, False)
    require(40_000_000_000 <= copy['t'] < key['t'] < 40_100_000_000
            and key['args'] == [0, 1] and key['movie35'] == 3
            and copy['regs'][7] == 1 and same(0, copy, copied, delivery) == '0x100001f',
            'wrong manual sender or reason')
    return dict(sender=copy['t'], sender_task=hex(task(copy)[2]), copied=copied['t'],
                message=hex(copied['regs'][0]), device=device['t'])


def origin(rows, key, i):
    sender = only(rows, 's35_sender', r0=0, r1=0x43040109, r2=3)
    source = only(rows, 's35_source', r0=0x43040109, r1=3)
    upper = only(rows, 's35_upper', r0=0x1000)
    first = only(rows, 's35_first', r0=1)
    helper = one(rows, 's35_helper')
    ready = only(rows, 's35_ready', r0=3)
    movie = only(rows, 's35_movie', r0=0x04180101, r1=3)
    relay = only(rows, 's35_relay', r0=0x04180101, r1=3)
    bound = only(rows, 's35_bound', r0=0x15, r2=SITES['s35_event'][i]+1)
    event = only(rows, 's35_event', r0=0x04160015)
    enqueue = only(rows, 's35_enqueue', r0=SITES['s35_done'][i]+1)
    order(sender, source, upper, first, helper, ready, movie, relay, bound, event, enqueue)
    require(sender['input35'] == 1 and sender['regs'][5] & 0x4000
            and source['regs'][14] == sender['regs'][15]+5 and source['regs'][13] == sender['regs'][13]
            and ready['input35'] == 3 and ready['regs'][5] == movie['regs'][13]+4, 'wrong upper sender')
    require(event['regs'][1] == bound['regs'][13] and event['payload35'] == 3 and
            enqueue['payload35'] == 3 and enqueue['regs'][1] == event['regs'][1],
            'not the owner relay')
    done = owner_ring(rows, enqueue, 's35_done', i, 3)
    code = one(rows, 's35_code')
    change = one(rows, 's35_change')
    edge = only(rows, 'movie_edge', r1=4)
    store = only(rows, 'movie_store', r4=4)
    ui = only(rows, 's35_ui', r0=0x0410003e)
    guard, form = (one(rows, k) for k in ('s35_guard', 's35_form'))
    order(done, code, change, edge, store, ui, guard, form, key)
    require(done['payload35'] == code['regs'][1] == change['regs'][0] == 3
            and code['regs'][0] == store['regs'][5] == (0xc23e2bbc, 0xc23dff1c)[i]
            and code['movie35'] == edge['regs'][0] == store['movie35'] == 3
            and ui['movie35'] == key['movie35'] == 4 and ui['phase'] == 3
            and ui['payload35'] == 3 and ui['regs'][1] == code['regs'][0]+13 and
            guard['regs'][0] == 1 and form['regs'][9] == 2 and form['regs'][11] == 0x0410003e,
            'not owner 3 to 4, or UI veto')
    path = [r for r in rows if form['t'] < r['t'] < key['t']]
    copy, copied, delivery, device = device_message(path, key, i, True)
    require(copy['regs'][0] == form['regs'][13]+4, 'wrong UI source')
    order(form, copy, copied, device, key)
    return dict(sender=sender['t'], recipient=source['t'], ready=movie['t'], owner4=store['t'], code=code['t'],
                ui=ui['t'], copied=copied['t'], device=device['t'],
                source_task=same(1, sender, source),
                relay_task=same(1, upper, first, helper, ready, movie, relay, bound, event, enqueue),
                sender_task=same(1, done, code, change, edge, store, ui, guard, form, copy, copied, delivery))


def reject_early(prior, stage):
    for r in prior:
        if r['tag'] == 's35_post' and r['regs'][0] == stage:
            require(r['data35'] != '0004', 'stage 4 already requested')
        if r['tag'] in ('s35_put', 's35_ack', 's35_get', 'phase'):
            job = bytes.fromhex(r['job35'])
            require(len(job) == 0x5c and not (job[:4] == pack('<I', stage) and job[8:10] == b'\0\4'),
                    'stage 4 already in queue')


def analyze(rows, i, auto):
    start, stop = one(rows, 'accepted'), one(rows, 'finished')
    phases = pick(rows, 'phase')
    require([s['phase'] for s in phases] in (list(range(6)), list(range(8))), 'not one recording')
    order(start, phases[2], phases[3], stop)
    active = [r for r in rows if phases[2]['t'] < r['t'] <= stop['t']]
    key = one(active, 'key')
    prior = [r for r in rows if start['t'] <= r['t'] < key['t']]
    reject_early(prior, phases[3]['regs'][15]+1)
    ui, work = check_key(active, key, i, auto)
    before = origin(active, key, i) if auto else manual(active, key, i)
    result = stages(active, work, stop, i, auto)
    require(result['owner_task'] == '0x100001d' and ui == '0x100001e'
            and result['phase_task'] == '0x100001b', 'different active tasks')
    if auto:
        require(before['source_task'] == '0x10000ce' and before['relay_task'] == '0x10000a0'
                and before['sender_task'] == result['owner_task'], 'different automatic sender')
    mask = one(rows, 's35_mask')
    order(stop, mask, phases[4])
    require(mask['regs'][:2] == [(0xc296e230, 0xc296b570)[i], 0x20]
            and mask['regs'][13:15] == stop['regs'][13:15], 'wrong STOP mask')
    same(0, mask, stop)
    return dict(start=start['t'], **before, key=key['t'], key_task=ui, obj=key['obj35'],
                request=one(active, 's35_request')['t'], work=work['t'], **result)


# The translated observer records line order; XP/SC35 are not clock samples.
WIRE = 'e34abab26f90e23914b0348879cb89f8f89d44d8a0365b967a384e38da11f60c'
Sample = namedtuple('Sample', 'line cpu owner phase regs ptr words')


def samples(lines, lo, hi, key_ptr):
    tags = {SITES['s35_'+name][1]: name for name in
            ('done', 'change', 'form', 'copy', 'copied', 'test', 'handle', 'request', 'send', 'select')}
    tags[0x10247232] = 'key'
    records = {}
    for j in range(lo+1, hi):
        if not lines[j].startswith('SC35 '):
            continue
        # The copy probe requested memory at command R1, not source R0.
        # Its diagnostic can interrupt the line; use ONLY the register prefix.
        s = lines[j].split()
        tag = tags.get(int(s[1], 16))
        if not tag:
            continue
        cpu, _, _, owner, phase, *regs = (int(t, 16) for t in s[2:22])
        require(len(regs) == 15, 'incomplete SC35 registers')
        if tag == 'copy':
            if regs[1] != 0x05000000:
                continue
            ptr, words = None, []
        else:
            ptr, n, *words = (int(t, 16) for t in s[22:])
            require(n == len(words), 'incomplete SC35 memory')
            if tag == 'copied' and regs[0] != key_ptr:
                continue
        require(tag not in records, 'ambiguous SC35 '+tag)
        records[tag] = Sample(j, cpu, owner, phase, regs, ptr, words)
    return records


def stamp(lines, row):
    t, cpu, pc = row['t'], row['cpu'], row['regs'][15]
    return life.color.once([j for j, line in enumerate(lines) if line == f'TP {t} stop {cpu} {pc} 0'],
                           'missing native timestamp')


def work_ring(trace, end):
    """Cold C1.62 X/D prefix. Reject interleaved copies: XP does not sample the header."""
    pc = trace.pc
    events = sorted(r for tag in ('put', 'ack', 'get') for r in trace.matches(tag, -1, end))
    pending, jobs, failed = [], {}, []
    active = None
    for r in events:
        if r.pc == pc['put']:
            require(active is None and r.r0 == 0xc23d7274 and r.r1 == r.sp
                    and r.r2 == 92 and r.cb == r.r4, 'overlap or unexpected work copy')
            active = r
        elif r.pc == pc['ack']:
            require(active is not None and r.cpu == active.cpu and r.sp == active.sp and
                    (r.r4, r.r5, r.r6, r.r7) == (active.r4, active.r5, active.r6, active.r7)
                    and r.r0 == int(len(pending) < 60),
                    'unmatched copy return or unexpected queue capacity')
            if r.r0:
                pending.append((active, r, len(pending)))
            else:
                failed.append(r)
            active = None
        else:
            require(active is None and pending and r.cpu == 0, 'unbound work dispatch')
            put, ack, ahead = pending.pop(0)
            require((r.r1, r.cb, r.arg) == (put.cb, put.cb, put.arg)
                    and r.r0 == 0xc23d728c + 92*(len(jobs) % 60),
                    'different work order, payload or slot')
            jobs[put.line] = dict(ack=ack.line, get=r.line, ahead=ahead, behind=len(pending), cb=put.cb)
    require(active is None and not pending, 'work still pending at STOP')
    return jobs, failed


def contrast(trace, result, packet):
    """Compare each observed branch with its own RX, never an RX from the other arm."""
    at = result['lines']
    rx, due = packet['rx_line'], packet['due_ns']
    require(rx is not None and packet['sha'] == xp.origin.PUSH_SHA and not packet['reuse']
            and due in (37_600_000_000, 38_100_000_000), 'wrong packet')
    jobs, failed = work_ring(trace, at['stop'])
    ready, stage = (jobs[at[tag]] for tag in ('submit', 'push'))
    require(ready['get'] == at['get'] and stage['get'] == at['take']
            and len(failed) == 44 and all(r.line < at['start'] for r in failed),
            'wrong dispatch or failed work copies')
    require(not any(put < rx < j['ack'] for put, j in jobs.items()), 'RX inside a work copy')
    waiting = [j for j in jobs.values() if j['ack'] < rx < j['get']]
    shape = (len(jobs), len(waiting), ready['ahead'], ready['behind'], stage['ahead'], stage['behind'])
    if due == 37_600_000_000:
        xp.ordered(at['source'], rx, at['movie'], at['key'], ready['ack'], at['get'])
        require(result['decision'] is not None and shape == (869, 13, 0, 0, 0, 0)
                and max(j['get'] for j in waiting) < at['movie'], 'different X queue or owner read')
    else:
        xp.ordered(at['source'], at['movie'], at['key'], ready['ack'], rx, at['get'])
        require(result['decision'] is None and shape == (880, 29, 15, 13, 13, 0)
                and waiting[15] is ready and all(j['cb'] == 0x10321ad5 for j in waiting[16:])
                and all(stage['ack'] < j['get'] < stage['get'] for j in waiting[16:]),
                'different D queue or owner read')
    return dict(rx=packet['rx_ns'], depth_at_rx=len(waiting), dispatches=len(jobs),
                ahead=[ready['ahead'], stage['ahead']], copy_bounds=xp.bracket(trace.lines, ready['ack']),
                key_to_stop=result['stop']-result['key'])


def wire(lines, rows, packet=None):
    """C1.62 translated-code arm: check the key and both jobs within this boot."""
    start, stop = one(rows, 'accepted'), one(rows, 'finished')
    key = pick(rows, 'key')[-1]
    order(start, key, stop)
    require(key['regs'][0] == 0xc18193b4 and key['args'] == [2, 5] and key['phase'] == 3
            and stop['phase'] == 4, 'wrong key')
    lo, kt, hi = (stamp(lines, r) for r in (start, key, stop))
    x = xp.Trace('C1.62', lines)
    pc = x.pc
    source = x.one('source', lo, hi, cpu=1, r0=0x43040109, r1=3, lr=0x1048834b)
    trigger = x.one('set', source.line, hi, cpu=1, r0=0xc296b570, r1=0x1000,
                    lr=source.lr, sp=source.sp)
    upper = x.one('upper', trigger.line, hi, cpu=1, r0=0x1000)
    first = x.one('first', upper.line, hi, cpu=1, r0=1)
    helper = x.one('helper', first.line, hi, cpu=1, lr=0x1045b433)
    ready = x.one('ready', helper.line, hi, cpu=1, r0=3)
    msg = x.one('movie', ready.line, hi, cpu=1, r0=0x04180101, r1=3)
    wrap = x.one('wrap', msg.line, hi, cpu=1)
    sc = samples(lines, msg.line, wrap.line, key['regs'][7])
    order_tags = 'done change form copy copied key test handle request send select'.split()
    require(list(sc) == order_tags and [r.cpu for r in sc.values()] == [1]*5+[0]*5+[1] and
            [r.owner for r in sc.values()] == [3]*2+[4]*8+[5] and
            all(r.phase == 3 for r in sc.values()), 'not an internal owner path')
    done, change, form, copy, copied, entry, test, handle, request, send, select = sc.values()
    require(done.regs[1] == 0x103ef365 and change.regs[0] == 3 and
            form.regs[9] == 2 and form.regs[11] == 0x0410003e and copy.regs[0] == form.regs[13]+4
            and copy.regs[13] == copied.regs[13] and copied.regs[0]+28 == entry.regs[1],
            'not the original message')
    require(copied.line < kt < entry.line and entry.regs == key['regs'][:15] and
            entry.ptr == entry.regs[1] and len(entry.words) == 1 and entry.words[0] & 0xffff == 0x502
            and test.regs[4:6] == [entry.ptr, entry.regs[0]] and test.ptr == entry.regs[0]+0x118
            and test.words == [1] and test.regs[0] == 1 and handle.regs[:2] == [entry.regs[0], 5]
            and handle.regs[13:] == entry.regs[13:] and request.regs[14] == 0x10246f13
            and send.regs[:3] == [0x103f2ef7, request.regs[0], 1]
            and select.regs[:2] == [wrap.r0, wrap.r1] and select.regs[13] == wrap.sp
            and wrap.lr == SITES['s35_select'][1]+5, 'wrong +118 path or worker')
    decision = [r for r in match(rows, 'decision', r0=4) if start['t'] < r['t'] < stop['t']]
    if decision:
        seen = one(decision, 'decision')
        dispatch = one([r for r in rows if start['t'] < r['t'] < seen['t']
                        and r['tag'] == 'dispatch' and copied.line < stamp(lines, r)], 'dispatch')
        require(seen['phase'] == 3 and seen['cpu'] == dispatch['cpu'] == 1
                and dispatch['regs'][0] in range(0xc23e06a4, 0xc23e06a4+36*80, 36)
                and dispatch['regs'][1] == seen['regs'][1] == 0x103eed7f
                and dispatch['regs'][14] == 0x10228aad and seen['regs'][14] == 0x103eed85
                and copied.line < stamp(lines, dispatch) < stamp(lines, seen) < kt,
                'different movie byte observation')
    stage = pc['stage']+1
    require(not any(x.matches(tag, -1, kt, cb=stage, arg=0x400) for tag in ('put', 'get'))
            and not x.matches('number', -1, kt, r0=4) and not x.matches('choose', -1, kt, r1=4), 'early stage 4')
    put, get = x.job(lo, hi, 1, pc['prepare']+1, 0, 1, wrap.pc+15)
    prep = x.one('prepare', get.line, hi, cpu=0, r0=get.r0, r1=get.cb, lr=get.pc+3)
    choose = x.one('choose', prep.line, hi, cpu=0, r0=0, r1=4)
    call = x.one('call', choose.line, hi, cpu=0, r0=stage, r2=2)
    push, take = x.job(lo, hi, 0, stage, 0x400, 2, call.pc+5)
    phase = x.one('stage', take.line, hi, cpu=0, r0=take.r0, r1=take.cb, lr=take.pc+3)
    number = x.one('number', phase.line, hi, cpu=0, r0=4)
    four = x.one('four', number.line, hi, cpu=0, r0=4, lr=phase.lr)
    handler = x.one('handler', four.line, hi, cpu=0, r0=4, lr=phase.lr)
    notice = x.one('notify', handler.line, hi, cpu=0, r0=0, r2=4, lr=phase.lr, sp=take.sp)
    end = x.one('stop', hi, len(lines), cpu=0, r0=0, r2=4, lr=phase.lr, sp=take.sp)
    invocation = only(rows, 'phase', r0=take.r0, r1=stage)
    require(invocation['phase'] == 3 and invocation['regs'][13:15] == [phase.sp, phase.lr],
            'not the observed phase job')
    xp.ordered(kt, wrap.line, put.line, get.line, call.line, push.line, take.line,
               stamp(lines, invocation), phase.line, notice.line, hi, end.line)
    require(put.r6 == wrap.r0 and push.r6 == call.r1 and end.sp == stop['regs'][13]
            and end.lr == stop['regs'][14], 'wrong queue source or stop')
    positions = dict(start=lo, source=source.line, movie=msg.line, key=kt, submit=put.line,
                     get=get.line, choose=choose.line, push=push.line, take=take.line, stop=hi)
    result = dict(start=start['t'], key=key['t'], obj=hex(entry.regs[0]), active=test.regs[0],
                  decision=decision[0]['t'] if decision else None, dispatch=invocation['t'],
                  message=hex(copied.regs[0]), ready_slot=hex(get.r0), slot=hex(take.r0),
                  stop=stop['t'], lines=positions)
    if packet is not None:
        result['queue'] = contrast(x, result, packet)
    return result


def check(root, build, control=None):
    stream = json.loads((root/'replay'/'stream.json').read_text())
    passive = stream['observer'] == 'wire'
    if passive:
        require(build == 'C1.62' and stream['deadline'] in (37600, 38100), 'unknown passive arm')
        with patch.object(producer, 'EXPECTED', WIRE):
            cfg, folder, lines, rows = observed(root, build)
        data = xp.ledger(lines, stream['timed'])
        packet, = [p for p in data['packets'] if p['due_ns'] == stream['deadline']*1_000_000
                   and p['sha'] == xp.origin.PUSH_SHA]
    else:
        require(stream['observer'] == 'stop' and stream['deadline'] == 37600, 'wrong observer')
        with patch.object(life, 'bind', bind):
            cfg, folder, lines, rows = observed(root, build, SITES)
    run = json.loads((folder/'run.json').read_text())
    auto = cfg['schedule'] == 'single_162'
    press = (36086, 36350) if auto else (39000, 40000)
    require((build == 'C1.62' if auto else cfg['schedule'] == 'brief')
            and (auto or not passive)
            and run['keys'] == KEYS[cfg['schedule']] and cfg['arm'] == ('drop' if auto else 'late')
            and cfg['settings'] == list(map(list, ddc.request(1, 10, 'nlog' if auto else 'off')))
            and not cfg['quit_resets'] and not any(l.startswith(('PR ', 'BR ')) for l in lines)
            and [l for l in lines if l.startswith('LAB-HPD ')] ==
            (['LAB-HPD 1 22000', 'LAB-HPD 0 36000'] if auto else ['LAB-HPD 1 22000', 'LAB-HPD 1 36000'])
            and [l for l in lines if l.startswith('expeed6.keys: movie-record ')] ==
            [f'expeed6.keys: movie-record {edge} at {t/1000:.3f} s' for p in press
             for edge, t in (('down', p), ('up', p+100))], 'wrong REC input or schedule')
    start = one(rows, 'accepted')
    require(start['0x1688'] == int(auto) and
            [r['args'] for r in pick(rows, 'key')] == ([[0, 1], [0, 1], [2, 5]] if auto else [[0, 1], [0, 1]]),
            'wrong profile or incoming keys')
    result = wire(lines, rows, packet) if passive else analyze(rows, int(build == 'C1.62'), auto)
    if run['files']:
        verify_flow(run['events'], build)
        close = life.close_times(lines, build, result['stop'])['close']
        require(len(pick(rows, 'phase')) == 8, 'incomplete phase recovery')
    else:
        events = run['events']
        req = fidelity.cold.exactly(events, 'request')
        after = events[events.index(req):]
        require(len(pick(rows, 'phase')) == 6 and
                [e for e in after if e[0] in ('start', 'stop', 'fs_close', 'switch', 'moov', 'join', 'joined', 'close')]
                == [['start', req[1], 1], ['stop', 0]], 'not a bounded STOP without closure')
        close = None
    if passive:
        require(bool(run['files']) == (stream['deadline'] == 37600), 'different X/D closure branch')
    if control:
        original, _, other, ref = observed(control, build)
        require(cfg['initial'] == original['initial'] and cfg['schedule'] == original['schedule']
                and cfg['settings'] == original['settings'] and cfg['arm'] == original['arm'],
                'unmatched baseline')
        baseline = {k: one(ref, v)['t'] for k, v in [('start', 'accepted'), ('stop', 'finished')]}
        baseline.update(key=pick(ref, 'key')[-1]['t'], close=life.close_times(other, build, baseline['stop'])['close'])
        result['control'] = dict(**baseline, movie=original['final']['DSC_0001.MOV'])
        if not auto:
            keys = pick(ref, 'key')
            phases = pick(ref, 'phase')
            require(len(keys) == 2 and [k['args'] for k in keys] == [[0, 1], [0, 1]]
                    and [k['phase'] for k in keys] == [0, 3]
                    and [p['phase'] for p in phases] == list(range(8))
                    and all(k['cpu'] == 0 and k['regs'][0] == result['obj'][0] and
                            k['regs'][14] == pick(rows, 'key')[-1]['regs'][14] for k in keys)
                    and close is not None, 'different H1 key or closure branch')
            order(keys[0], one(ref, 'accepted'), keys[1], phases[3], one(ref, 'finished'))
            same_movie = cfg['final']['DSC_0001.MOV'] == result['control']['movie']
            require(same_movie == (build == 'C1.70') and close != baseline['close']
                    and result['stop'] != baseline['stop'], 'different H1 observer contrast')
        if passive and stream['deadline'] == 37600:
            require(result['decision'] is not None and
                    all(result[k] == baseline[k] for k in ('start', 'key', 'stop')) and
                    close == baseline['close'] and cfg['final'].get('DSC_0001.MOV') == result['control']['movie']
                    and [r for r in rows if r['tag'] in ('key', 'decision', 'phase', 'finished')] ==
                    [r for r in ref if r['tag'] in ('key', 'decision', 'phase', 'finished')],
                    'translated probe altered the historical chain')
    return dict(build=build, schedule=cfg['schedule'], **result, close=close,
                movie=cfg['final'].get('DSC_0001.MOV'), log=fidelity.digest(root.with_suffix('.log').read_bytes()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=('C1.62', 'C1.70'))
    parser.add_argument('root', type=Path)
    parser.add_argument('--control', type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.root, args.build, args.control), indent=2))
