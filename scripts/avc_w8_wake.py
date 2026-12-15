"""Bound the frame-supplier wake through original graph receivers and scheduler."""

from typing import NamedTuple

from avc_w8_graph import MAIL, SCHED_STACK, WORK_BASE, check_chain, states
from avc_w8_lifetime import GRAPH_QUEUE
from check_pool_origin import contents
from trace_card_avc import (CAPTURE, GRAPH_COMMAND, INPUT_SUPPLIER, SCHEDULER, SCHEDULER_TCB,
                            SUPPLIER_STACK, source_probe)
from trace_card_wait import enter, select_task
from trace_iip_completion import parked_wait, wait_state
from trace_mipu_wait import (PC, R0, R1, R2, R4, R8, SET, TIMEOUT, code_hooks,
                             ensure_page, registers, watch_writes, word)


class SenderSites(NamedTuple):
    body: int
    calls: tuple[int, int]
    puts: tuple[int, int]
    wait_returns: tuple[int, int]


SENDERS = {
    'C1.62': SenderSites(0x103d29f2, (0x103d2ade, 0x103d2ae4), (0x1026700c, 0x1026701e),
                         (0x1026763c, 0x10267670)),
    'C1.70': SenderSites(0x103d3822, (0x103d390e, 0x103d3914), (0x10267148, 0x1026715a),
                         (0x10267778, 0x102677ac)),
}
FRAME_REQUEST = 0x041a0009
CAPTURE_SAMPLE = 0x04200001
CAPTURE_DISPATCH = 0x041a0001
SUPPLIER_WORKSPACE = WORK_BASE + 0x6000


class SupplySites(NamedTuple):
    list_init: int
    pending_to_ready: tuple[int, int]
    publish_work: tuple[int, int]
    after_delivery: int


SUPPLY = {
    'C1.62': SupplySites(0x1034af68, (0x10233406, 0x10233428),
                         (0x10234c5a, 0x10234c8e), 0x10234e94),
    'C1.70': SupplySites(0x1034be8c, (0x102334c6, 0x102334e8),
                         (0x10234d1a, 0x10234d4e), 0x10234f54),
}


class SourceGateSites(NamedTuple):
    send: int
    gate: int
    reject: int
    state: int
    tail_check: int


SOURCE_GATE = {
    'C1.62': SourceGateSites(0x10398df0, 0x103234fe, 0x103235e2, 0xc18685f7, 0x1031992e),
    'C1.70': SourceGateSites(0x10399b04, 0x10323e72, 0x10323f56, 0xc1868a77, 0x1031a2a2),
}


def source_gate(r, frame):
    """On a fresh graph, run the native capture sender before supplying work."""
    t, s, c = r.t, INPUT_SUPPLIER[r.build], CAPTURE[r.build]
    sites = SOURCE_GATE[r.build]
    admitted, graph, arg = r.admission['identity']
    assert admitted == frame and word(t, graph) == arg and word(t, arg + 0xc) == frame
    pending = s.ready - 0x20
    selected = s.ready + 0x20
    participant = s.callbacks - 0x24
    assert contents(t, pending) == [frame]
    assert not any(contents(t, field) for field in (s.ready, selected, s.work))
    assert not word(t, participant)
    initial = states(t, graph)
    assert initial == [1] * 4 + [0] * 2 + [3] * 5 and not r.flags.bits(r.handle)
    owner = t.unpack(frame + 0xc, 'B')
    observed = {}

    def observe(cpu, pc, width, unused):
        assert pc not in observed
        observed[pc] = registers(cpu, R0, R1, R2)

    targets = (c.read, sites.send, c.callback, s.dispatcher, sites.gate)
    before_calls = len(r.flags.calls)
    with source_probe(t), code_hooks(t, dict.fromkeys(targets, observe)):
        enter(t, c.register, c.register + 6, SUPPLIER_STACK, ())
        assert word(t, c.callback_field) == c.callback | 1
        enter(t, c.entry, sites.reject, SUPPLIER_STACK, ())
        assert list(observed) == list(targets)
        resource_word = observed[c.read][0] + 0xf0
        resource_base = r.admission['boot']['rows']['0x50'][0]
        assert resource_word == resource_base + 0xca0f0
        assert t.unpack(resource_word, 'H') == (0,)
        packet = observed[c.callback][1]
        assert observed[sites.send] == (CAPTURE_SAMPLE, packet, c.callback | 1)
        assert observed[c.callback][0] == CAPTURE_SAMPLE
        event, forwarded, target = observed[s.dispatcher]
        assert event == CAPTURE_DISPATCH and target == s.dispatcher | 1
        assert forwarded not in (frame, packet)
        assert observed[sites.gate][0] == 3 and t.unpack(sites.state, 'B') == (3,)

        # A separate stock feeder check: no active capture session or tail.
        # Neither the rejected dispatcher nor this probe synthesizes work.
        assert not word(t, s.session + 0x30) and not contents(t, s.capture)
        enter(t, s.capture_feeder, sites.tail_check, SUPPLIER_STACK, ())
        no_tail = t.cpu.reg_read(R0)
        assert not no_tail
    remaining = contents(t, pending)
    ready, chosen, work = (contents(t, field) for field in (s.ready, selected, s.work))
    participants = word(t, participant)
    assert remaining == [frame] and not (ready or chosen or work or participants)
    assert states(t, graph) == initial and not r.flags.bits(r.handle)
    assert t.unpack(frame + 0xc, 'B') == owner
    assert not any(op == SET and args[0] in r.groups for _, op, args, _ in r.flags.calls[before_calls:])
    return dict(frame=frame, source=c.entry, resource=(c.read, resource_word, 0),
                send=(sites.send, CAPTURE_SAMPLE, packet), callback=c.callback,
                dispatch=(s.dispatcher, event, forwarded),
                gate=(sites.gate, sites.state, observed[sites.gate][0], sites.reject),
                pending=remaining, ready=ready, selected=chosen, work=work, participant=participants,
                capture_tail=(s.capture_feeder, sites.tail_check, no_tail))


def prepare_supplier_fixture(r, frame):
    """Publish supplied work and migrate the exact pending frame through guest code.

    These are detached list-operation windows: their earlier capture-mode
    decisions and the work object itself have not been produced in this run.
    The resource initializer binds zero-filled model storage, not camera data.
    """
    t, s, sites = r.t, INPUT_SUPPLIER[r.build], SUPPLY[r.build]
    owner = r.src['owner']
    work = SUPPLIER_WORKSPACE
    config = work + 0x2000
    t.cpu.mem_map(work, 0x5000)
    message = work + 0x1800
    t.put(work + 0x2b4, 'I', 1)
    t.put(work + 0x4f4, 'I', config)
    t.put(config + 0x2844, '2I', 1, 1)
    t.put(message, 'I', work)
    pending = s.ready - 0x20
    selected = s.ready + 0x20
    with source_probe(t):
        assert word(t, s.callbacks + 0x14) == s.dispatcher | 1
        cap = CAPTURE[r.build]
        assert word(t, cap.field) == r.admission['boot']['rows']['0x50'][0]
        with code_hooks(t, {owner.surface.heap_alloc: owner.allocate}):
            for field in (s.work, s.ready, selected):
                ensure_page(t, field + 0x1f)
                assert t.unpack(field, '5I') == (0, 0, 0, 0, 0)
                t.run(sites.list_init, field, 1)
        assert contents(t, pending) == [frame]
        start, stop = sites.pending_to_ready
        t.run(start, stop=stop)
        assert contents(t, pending) == [] and contents(t, s.ready) == [frame]
        start, stop = sites.publish_work
        t.run(start, stop=stop, regs=((R4, message), (R8, s.callbacks - 0x80)))
        assert contents(t, s.work) == [work] and word(t, s.callbacks - 0x24) == 0x1f
    return dict(work=work, work_config=config, work_config_gates=(1, 1), work_context=1,
                participant=0x10, frame=frame,
                publish_work=sites.publish_work, pending_to_ready=sites.pending_to_ready)


def wake(r, graph, *, deliver=True):
    """Park both receivers; pause before the first BL and optionally resume in place."""
    t, g, kernel = r.t, r.gs, r.wait
    flags, sender = r.flags, SENDERS[r.build]
    upstream = INPUT_SUPPLIER[r.build]
    dispatcher = upstream.dispatcher
    frame, selected, argument = r.admission['identity']
    assert selected == graph and word(t, graph) == argument and word(t, argument + 0xc) == frame
    assert t.unpack(frame, 'B') == (1,) and t.unpack(frame + 0xd, 'B') == (6,)
    owner_before = t.unpack(frame + 0xc, 'B')[0]
    original_states = [1] * 4 + [0] * 2 + [3] * 5
    assert states(t, graph) == original_states and not flags.bits(r.handle)
    mutex = GRAPH_QUEUE[r.build].mutexes[0]
    assert word(t, mutex) and mutex in t.native_mutex_fields
    idle, idle_task = t.cpu.context_save(), word(t, kernel.current)
    suspended, waiting, observed = {}, {}, []
    field = r.reg.handler_context + 0x40
    for lane in (0, 1):
        task, _ = r.tasks[lane]
        packet = graph + 0xec + 0x2c * lane
        assert r.queued[lane] == [packet]
        context = WORK_BASE + 0x100 * lane
        t.put(context + 0x2b, 'B', 1)
        select_task(t, kernel, context)
        enter(t, g.receiver, kernel.parked, WORK_BASE + 0x2000 + lane * 0x1000, (task,))
        handle = word(t, field + 4 * lane)
        waiting[lane] = parked_wait(t, flags, handle, 2, 0, task=context, timeout=1000)
        waiting[lane]['field'] = field + 4 * lane
        suspended[lane] = t.cpu.context_save()
        assert r.queued[lane].pop() == packet
        r.verify_queue(lane)
        t.on_irq_stack(kernel.unlock, kernel.lock, thumb=False)
        t.cpu.context_restore(idle)

    sender_task = WORK_BASE + 0xc00
    t.put(sender_task + 0x2b, 'B', 1)
    select_task(t, kernel, sender_task)
    before = [wait_state(t, flags, w) for w in waiting.values()]
    assert before == [dict(bits=0, state=2, result=TIMEOUT, head=w['task']) for w in waiting.values()]
    assert states(t, graph) == original_states
    calls = len(flags.calls)
    work = contents(t, upstream.work)
    assert len(work) == 1 and contents(t, upstream.ready) == [frame]
    assert contents(t, upstream.ready + 0x20) == []
    participant = upstream.callbacks - 0x24
    assert word(t, participant) == 0x1f
    middle = []

    def observe(cpu, pc, width, unused):
        observed.append((pc, *registers(cpu, R0, R1)))
        if pc == sender.calls[1]:
            middle.append([wait_state(t, flags, w) for w in waiting.values()])

    targets = (dispatcher, sender.body, *sender.calls, *sender.puts, upstream.take_work,
               upstream.producer + 8, upstream.read_ready, upstream.dispatch_frame)
    with source_probe(t), code_hooks(t, dict.fromkeys(targets, observe)):
        enter(t, upstream.producer, sender.calls[0], SUPPLIER_STACK, ())
        paused = dict(call=t.cpu.reg_read(PC), frame=t.cpu.reg_read(R0), states=states(t, graph),
                      waits=[wait_state(t, flags, w) for w in waiting.values()],
                      participant=word(t, participant), selected=contents(t, upstream.ready+0x20))
        assert paused['frame'] == frame and paused['waits'] == before
        assert paused['states'] == original_states and not flags.bits(r.handle)
        assert paused['selected'] == [frame] and paused['participant'] == 0xf
        assert not any(op == SET and args[0] in r.groups for _, op, args, _ in flags.calls[calls:])
        if deliver:
            t.advance(sender.calls[0], SUPPLY[r.build].after_delivery, thumb=True)
    assert [row for row in observed if row[0] == dispatcher] == [(dispatcher, FRAME_REQUEST, frame)]
    assert [row[1:] for row in observed if row[0] == upstream.dispatch_frame] == [(FRAME_REQUEST, frame)]
    assert contents(t, upstream.ready) == [] and contents(t, upstream.ready + 0x20) == [frame]
    assert [r0 for pc, r0, _ in observed if pc == upstream.take_work] == [0x10]
    assert [r0 for pc, r0, _ in observed if pc == upstream.producer + 8] == work
    assert [r0 for pc, r0, _ in observed if pc == sender.body] == [frame]
    for site in (*sender.calls, *sender.puts):
        assert [r0 for pc, r0, _ in observed if pc == site] == ([frame] if deliver else [])

    after = [wait_state(t, flags, w) for w in waiting.values()]
    assert middle == ([[after[0], before[1]]] if deliver else [])
    posts = [(pc, args[:2]) for pc, selector, args, _ in flags.calls[calls:]
             if selector == SET and args[0] in r.groups]
    assert [args for _, args in posts] == ([(handle, 2) for handle in r.groups] if deliver else [])
    assert after == ([dict(bits=2, state=1, result=0, head=w['group']) for w in waiting.values()]
                     if deliver else before)
    assert contents(t, upstream.work) == work
    assert word(t, participant) == 0xf
    completions, resumed, arg_writes, next_mail = [], [], [], None
    if deliver:
        for lane, w in waiting.items():
            assert word(t, w['pattern_output']) == 2
            select_task(t, kernel, w['task'])
            with source_probe(t), watch_writes(t, ((argument + 4, 4),)) as writes:
                t.cpu.context_restore(suspended[lane])
                returned = sender.wait_returns[lane]
                t.advance(kernel.restore_wait, returned)
                resumed.append((returned, t.cpu.reg_read(R0)))
                assert resumed[-1][1] == 1
                t.advance(returned, g.complete, thumb=True)
                complete = registers(t.cpu, PC, R0, R1)
                assert complete == (g.complete, lane << 28, graph), complete
                t.advance(g.complete, g.receiver + 0x20, thumb=True)
                completions.append(complete)
            arg_writes.extend(writes)
        assert states(t, graph) == [0, 3, 1, 1, 0, 0, 3, 3, 3, 3, 3]
        assert flags.bits(r.handle) == 1
        column = word(t, graph + 0x90)
        assert column == 1
        packet = graph + 0xec
        node = word(t, word(t, graph + 4) + 4 * column)
        worker = word(t, node + 4)
        queue = word(t, worker + 0x20)
        assert worker != r.tasks[0][0]
        select_task(t, kernel, SCHEDULER_TCB)
        first_dispatch = len(flags.calls)
        enter(t, r.loop, g.scheduler_sleep, SCHED_STACK, (SCHEDULER,))
        assert not flags.bits(r.handle)
        assert states(t, graph) == [1, 3, 1, 1, 0, 0, 3, 3, 3, 3, 3]
        assert t.unpack(packet + 8, '5I') == (packet, g.complete | 1, GRAPH_COMMAND, packet - 8, graph)
        assert t.unpack(packet - 8, '2I') == (argument, word(t, node + 0x14))
        r.verify_queue(0)
        r.verify_queue(1)
        sends = [(pc, args) for pc, selector, args, _ in flags.calls[first_dispatch:]
                 if selector == 0x80340200]
        assert len(sends) == 1 and sends[0][1][:2] == (queue, packet)
        assert queue == 0x1000005
        mailbox = MAIL + (queue - 0x1000001) * 0x24
        assert word(t, mailbox + 8) == queue
        check_chain(word(t, mailbox + 0x14), [packet], lambda address: word(t, address))
        next_mail = dict(lane=0, column=column, packet=packet, node=node, worker=worker,
                         queue=queue, send=sends[0], queued=bool(queue))
    select_task(t, kernel, idle_task)
    t.cpu.context_restore(idle)
    assert t.unpack(frame + 0xc, 'B') == (owner_before,)
    return dict(graph=graph, frame=frame, argument=argument, owner=owner_before, paused=paused,
                before=before, after=after, waits=list(waiting.values()), arg_writes=arg_writes,
                participant=(0x1f, word(t, participant)), sender=observed, posts=posts, between_posts=middle,
                returned=resumed, complete=completions, next_mail=next_mail, states=states(t, graph))
