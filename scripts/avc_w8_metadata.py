"""Mode-6 control: distinguish allocated metadata from a published pair."""

from avc_w8_admit import CFG
from avc_w8_graph import WORK_BASE
from avc_w8_lifetime import BINDINGS
from check_pool_origin import contents
from trace_card_avc import ENCODER, INPUT_SUPPLIER, SERIES, source_probe
from trace_card_controller import SITES, STACK, prepare_controller_buffers
from trace_card_wait import enter, select_task
from trace_iip_completion import parked_wait, wait_state
from trace_mipu_registration import LR, R0, R1, R2, R3, SP, resume
from trace_mipu_wait import (CLEAR, R5, SET, STOP, WAIT, code_hooks, registers, return_from_service,
                             watch_writes, word)

# Auxiliary constructor call, 041B0042 BLX, next event wait BL.
EXTRA = {'C1.62': (0x10430e70, 0x10268c88, 0x10267f3e),
         'C1.70': (0x10431d58, 0x10268dc4, 0x1026807a)}


def prepare_metadata(r):
    """Run both ROM startup calls. Only heap storage and mutex boot are shims."""
    t, build = r.t, r.build
    os = ENCODER[build]
    heap = 0x31500000
    t.cpu.mem_map(heap, 0x3000)
    blocks = []

    def allocate(cpu, pc, width, unused):
        nonlocal heap
        size, arena = registers(cpu, R0, R1)
        assert not arena and size
        blocks.append((heap, size))
        cpu.reg_write(R0, heap)
        heap += (size+7) & ~7
        assert heap <= 0x31503000
        return_from_service(cpu, pc, width, unused)

    with source_probe(t):
        setup = prepare_controller_buffers(t, build)
        start = EXTRA[build][0]
        with code_hooks(t, {os.heap_alloc: allocate, os.mutex_init: return_from_service}):
            enter(t, start, start+4, STACK-0x40, ())
        assert [n for _, n in blocks] == [2*n for n in (0x834, 0x400, 0x400, 0x36, 0x12, 6, 0x400)]
        setup.update(aux_call=start, aux_blocks=blocks)
        # Bind the +54 notification and its forwarding callback, not the
        # notification itself. Use the two adjacent literal/setter pairs.
        binds = BINDINGS[build]
        installs = []
        for key, offset in (('submit', -4), ('graph', 4)):
            pc = binds[key][1]
            cell = binds[key][3]+offset
            assert not word(t, cell)
            t.run(pc, stop=pc+6)
            installs.append((pc, cell, word(t, cell)))
        assert installs[0][-1] == (0x103ce9e9 if build == 'C1.62' else 0x103cf819)
        assert installs[1][-1] == INPUT_SUPPLIER[build].dispatcher | 1
        # A distinct event group for column 1. Never create it by poking
        # a handle or reuse one of the two column-0 groups.
        pc = SERIES[build].last_flag_create-0x7c
        field = r.reg.handler_context+0x24
        assert not word(t, field)
        t.run(pc, stop=pc+10)
        handle = word(t, field)
        assert handle not in r.groups and not r.flags.bits(handle)
        group = r.flags.object(handle)
        assert group+0x20 <= CFG or CFG+0x6000 <= group
        setup.update(bindings=installs, next_group=(pc, field, handle, group))
    return setup


def metadata_input(r, frame, variant):
    """Zero descriptor inputs; select no callback, its last call or its four-call tail."""
    t, s = r.t, SITES[r.build]
    spans = []
    for off in (0x6c, 0x70, 0x74):
        desc = word(t, frame+off)
        record = word(t, desc+4)
        base, length = t.unpack(record, '2I')
        spans.append((off, desc, record, base, length))
    assert [row[-2:] for row in spans] == [(0x88e37000, 0xa000), (0x88e73000, 0x12000),
                                            (0x88edf000, 0x36000)]
    for *_, base, length in spans:
        t.cpu.mem_map(base, length)
    fields = [(s.resource_base+0x18*i+0x14, 4) for i in (1, 2)]
    sites = (s.capture, s.surface_reader, s.surface_reader+12, s.publication, s.publish_pair)
    visits, prefix = [], []
    upstream = INPUT_SUPPLIER[r.build]
    sender = s.process_frame+0x2c6
    gate = sender-12
    helper = 0x10266f56 if r.build == 'C1.62' else 0x10267092
    extra = (sender, gate, sender+0x10, sender+0x28, upstream.dispatcher, helper)
    handle = word(t, r.reg.handler_context+0x24)
    assert not r.flags.bits(handle)
    first = len(r.flags.calls)

    def observe(cpu, pc, width, unused):
        a, b = registers(cpu, R0, R1)
        if pc in extra:
            if pc == sender+0x28:
                assert (a, word(t, b)) == (0x041a0006, frame)
            prefix.append((pc, a, b))
        else:
            visits.append((pc, a, b))

    assert all(not word(t, addr) for addr, _ in fields)
    publish = variant in ('published', 'bundle')
    bundle = variant == 'bundle'
    # This is AFTER a separate list check at ready+0x40. Do not fabricate its caller
    # (041A000A), its result, or the required list membership.
    end = s.process_frame+0x61e
    start = end-(0x18 if bundle else 6)
    with source_probe(t), watch_writes(t, fields) as writes, code_hooks(t, dict.fromkeys(sites+extra, observe)):
        if publish:
            t.cpu.reg_write(SP, STACK-0x40)
            t.cpu.reg_write(R5, frame)
            t.cpu.ctl_flush_tb()
            resume(t, start, end, count=4000000)
            assert [row[0] for row in visits] == list(sites)
            assert visits[0][1] == visits[1][1] == frame and visits[2][1] == spans[1][1]
            assert [(addr, old, new) for _, addr, _, old, new in writes] == [
                (addr, 0, 1) for addr, _ in fields]
        assert [word(t, addr) for addr, _ in fields] == [int(publish)]*2
    sets = [args[:2] for _, op, args, _ in r.flags.calls[first:] if op == SET and args[0] == handle]
    assert sets == ([(handle, 2)] if bundle else [])
    assert r.flags.bits(handle) == (2 if bundle else 0)
    if bundle:
        assert [x[0] for x in prefix[:6]] == list(extra)
        assert prefix[0][1] == prefix[1][1] == prefix[5][1] == frame
        assert prefix[2][1] == word(t, frame+0x270) == 1
        assert prefix[3][1:] == prefix[4][1:]
    else:
        assert not prefix
    return dict(zero_inputs=spans, detached_window=(start, end) if publish else None,
                frame=frame, prefix=prefix, group_24_posts=sets, visits=visits, publication=writes)


def next_wait(r, graph, frame, mail, metadata, bundle):
    """Consume column 1: a parked wait or a real list-count check after the post."""
    t, flags = r.t, r.flags
    _, notify, wait = EXTRA[r.build]
    callback, dispatch = [row[2] & ~1 for row in metadata['bindings']]
    _, field, handle, group = metadata['next_group']
    worker, queue = r.workers[0, 1]
    packet = graph+0xec
    assert (mail['worker'], mail['queue'], mail['packet']) == (worker, queue, packet)
    task = WORK_BASE+0x600
    t.put(task+0x2b, 'B', 1)
    select_task(t, r.wait, task)
    # Use the ROM kernel table, including the failing service on handle 0.
    selector = 0x80470400
    table = word(t, word(t, word(t, 0x10100024)+0x3c)+0x1bc)
    kernel = word(t, table+4*((selector >> 16)-0x10000))
    flags.services[selector] = kernel
    first = len(flags.calls)
    visits = []

    def observe(cpu, pc, width, unused):
        visits.append((pc, *registers(cpu, R0, R1, R2, R3, R5)))

    # After the wait: frame+12C, index-0 count, CMP #4, group poll,
    # CBNZ on its return and the one-tick delay call.
    count = 0x10268d1e if r.build == 'C1.62' else 0x10268e5a
    sites = (kernel+0x5c, notify, callback, dispatch, wait-0x18, wait)
    if bundle:
        sites += (wait+4, count-12, count, count+14, count+18)
    with source_probe(t), code_hooks(t, dict.fromkeys(sites, observe)):
        assert flags.bits(handle) == (2 if bundle else 0)
        t.cpu.reg_write(R0, worker)
        t.cpu.reg_write(SP, WORK_BASE+0x4000)
        t.cpu.reg_write(LR, STOP | 1)
        t.cpu.ctl_flush_tb()
        resume(t, r.gs.receiver, count+22 if bundle else r.wait.parked, count=800000)
        assert [row[0] for row in visits] == list(sites), visits
        assert all(row[1:3] == (0x041b0042, frame) for row in visits[1:4])
        assert visits[1][3] == callback | 1
        assert visits[4][-1] == frame and visits[5][1:] == (field, 2, 0, 1000, 2)
        calls = flags.calls[first:]
        assert calls[0][2][:2] == (queue, WORK_BASE+0x4000-0x18)
        assert calls[1][1] == selector and calls[1][2][:2] == (0, 12)
        assert calls[4][1] == WAIT and calls[4][2][:3] == (handle, 2, 0) and calls[4][3] == 1000
        result = dict(packet=packet, queue=queue, visits=visits, calls=calls)
        if bundle:
            raw = word(t, frame+0x12c)
            n = word(t, raw+0x98)
            assert raw == r.admission['raw_list'] and n == 1
            assert contents(t, raw+0x90) == r.admission['first_descriptors']
            poll = word(t, r.reg.handler_context+0x1c)
            assert visits[6][1] == 1 and calls[5][1] == CLEAR and calls[5][2][:2] == (handle, 0xfffffffd)
            assert flags.bits(handle) == 0 and visits[7][-1] == frame
            assert visits[8][1:3] == (n, raw) and n < 4
            assert visits[9][2] == 0x80000000 and not visits[10][1]
            assert calls[6][1] == WAIT and calls[6][2][:3] == (poll, 0x80000000, 1) and not calls[6][3]
            assert not flags.bits(poll) & 0x80000000 and t.cpu.reg_read(R0) == 1
            result.update(raw=raw, count=n, count_address=raw+0x98, poll=poll, delay=(count+22, 1))
        else:
            parked = parked_wait(t, flags, handle, 2, 0, task=task, timeout=1000)
            state = wait_state(t, flags, parked)
            assert state['bits'] == 0 and state['head'] == task and parked['group'] == group
            assert not any(op == SET and args[0] == handle for _, op, args, _ in flags.calls)
            result.update(parked=parked, state=state)
    return result
