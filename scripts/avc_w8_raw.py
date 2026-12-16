"""One mode-6 guest: stock factory calls, source dispatch and metadata publication."""

from contextlib import contextmanager
from typing import NamedTuple

from unicorn.arm_const import UC_ARM_REG_R6 as R6, UC_ARM_REG_R9 as R9

from avc_producer_stream import frame_addresses
from avc_w8_admit import CFG, STACK, SITES, acquire_first
from avc_w8_graph import WORK_BASE, SCHED_STACK, states
from avc_w8_lifetime import GRAPH_QUEUE, SITES as NOTICES
from avc_w8_metadata import EXTRA, metadata_input, prepare_metadata
from avc_w8_wake import SENDERS, SOURCE_GATE, SUPPLY
from check_pool_origin import contents
from check_surface_producer import initial_data
from check_w8_admission import FirstGraph
from trace_card_avc import (CAPTURE, ENCODER, INPUT_SUPPLIER, SCHEDULER, SCHEDULER_TCB,
                            source_probe)
from trace_card_controller import SITES as CONTROLLER
from trace_card_wait import select_task
from trace_iip_completion import parked_wait, wait_state
from trace_mipu_registration import LR, SP, resume
from trace_mipu_wait import (TIMEOUT, WAIT, R0, R1, R2, R3, R4, R5, R7, R8, SET, STOP, code_hooks, ensure_page,
                             registers, return_from_service, watch_writes, word)


class Sites(NamedTuple):
    scatter: int
    init: int
    selector: int
    mirror: int
    register: int
    start: int
    command: int
    lists: int
    queue: int
    forward: int
    send: int
    shift: int
    aux_task: int
    mailbox: int
    aux_loop: int
    limits: int
    job_loop: int
    serializer: int
    config_init: int
    side_callback: int


SITES_RAW = {
    'C1.62': Sites(0xc1869348, 0x102298e0, 0x102f0b82, 0x10238bc0, 0x102328a2,
                   0x1031e3ea, 0x10232b7e, 0x102359ca, 0x10324112, 0x103158d8,
                   0x1022e092, 0x102ce1c0, 0x102e4472, 0xc1d4ec90, 0x103d56a4,
                   0x1038a378, 0x103a1b64, 0x102bfe5c, 0x1030234e, 0x10321ec4),
    'C1.70': Sites(0xc18697c8, 0x10229988, 0x102f0e8e, 0x10238c80, 0x10232962,
                   0x1031ed5e, 0x10232c3e, 0x10235a8a, 0x10324a86, 0x1031624c,
                   0x1022e156, 0x102ce574, 0x102e477e, 0xc1d51710, 0x103d64d4,
                   0x1038b08c, 0x103a2890, 0x102c0210, 0x10302b86, 0x10322838),
}


class Capture(FirstGraph):
    initial_mailboxes = FirstGraph.initial_mailboxes + 1  # 42193081 receiver
    last_factory = 7
    reuse_dispatcher = False

    def call(self, start, stop=STOP, *args, stack=STACK):
        cpu = self.t.cpu
        for reg, value in [(SP, stack), (LR, STOP | 1), *zip((R0, R1, R2, R3), args)]:
            cpu.reg_write(reg, value)
        self.until(start, stop)

    def until(self, start, stop):
        self.t.cpu.ctl_flush_tb()
        resume(self.t, start, stop, count=4000000)

    @contextmanager
    def heap(self):
        """Continue acquire_first's two storage arenas. No guest objects as inputs."""
        base = ENCODER[self.build].heap_alloc
        owner = self.src['owner']
        sizes = (0x2c0, 0x2cc, 0x3e44)
        blocks = iter(pair for n in range(2, self.last_factory+1) for pair in zip(sizes, frame_addresses(n)))
        self.aligned = []
        self.side_configs = []

        def alloc(cpu, pc, width, unused):
            size, arena = registers(cpu, R0, R1)
            assert size
            if arena == 1 and size == 0x33e8 and self.reuse_dispatcher:
                # Stage 2's movie workspace, separate from the config copy.
                assert cpu.reg_read(R2) == 64
                dest = 0x31900000
                cpu.mem_map(dest, 0x4000)
            elif arena == 1:
                assert size == 0x2f94 and cpu.reg_read(R2) == 64
                if self.extra_cfg:
                    assert self.reuse_dispatcher
                    assert len(self.side_configs) < 60
                    dest = 0x31910000 + 0x3000 * len(self.side_configs)
                    self.side_configs.append(dest)
                else:
                    self.extra_cfg = dest = 0x31700000
                cpu.mem_map(dest, 0x3000)
            elif pc == base+0x12:
                assert not arena
                expected, dest = next(blocks)
                assert size == expected and cpu.reg_read(R2) == 0x40
                self.aligned.append(dest)
            else:
                assert not arena
                dest = max((x+n+7) & ~7 for x, n in owner.allocations.items()
                           if 0x31400000 <= x < 0x31460000)
                assert dest + size <= 0x31460000
                owner.allocations[dest] = size
            cpu.reg_write(R0, dest)
            return_from_service(cpu, pc, width, unused)

        with code_hooks(self.t, {base: alloc, base+0x12: alloc}):
            yield

    def startup(self):
        """Selected boot and command prefixes, NOT an inferred camera START."""
        t, p, s = self.t, self.p, self.s
        ensure_page(t, p.scatter)
        t.cpu.mem_write(p.scatter, initial_data(t, p.scatter, 16))
        self.call(p.init)
        self.call(p.init+0x4e)
        self.call(p.register, p.register+0x106, 1)
        assert word(t, s.callbacks+4) == p.scatter
        self.call(p.selector, p.selector+10)
        # Enable the companion +130/+2C list through its constructor / BL.
        self.call(p.mirror, p.mirror+0x94)
        self.until(p.mirror+0x11a, p.mirror+0x126)

    def command(self, literal):
        t, p, s = self.t, self.p, self.s
        # Two actual caller literals; omit unrelated setup calls. R7 points
        # at the same preset used by acquire_first, not at a made-up request.
        a = p.start
        caller = a + (0xc1e if literal else 0x9aa)
        first = len(self.flags.calls)
        self.call(caller, a+0x26)
        assert t.cpu.reg_read(R5) == literal
        t.cpu.reg_write(R7, CFG)
        self.until(a+0xf8, a+0x108)
        self.until(a+0x122, a+0x13e)
        self.until(a+0x14c, p.command)
        msg = t.cpu.reg_read(R0)
        data = t.unpack(msg, 'IBB')
        assert data[0] == CFG and data[-1] == literal and word(t, msg+16) == 6
        with watch_writes(t, [(s.callbacks-0xfe, 1)]) as stores:
            self.until(p.command, p.command+0x11c)
        assert t.unpack(s.callbacks-0xfe, 'B') == (literal,)
        waits = [(args[:3], limit) for _, op, args, limit in self.flags.calls[first:] if op == WAIT]
        return dict(caller=caller, request=data, copy=p.command+0x11a, changes=stores, waits=waits,
                    wait_error=t.cpu.reg_read(R8), selector=p.selector, scatter=p.scatter)

    def tasks_start(self):
        t, s, p, d = self.t, self.s, self.p, self.d
        self.call(p.register-0xae, d.worker_startup[1])
        self.call(p.mirror-0x11b4, d.worker_startup[1])
        self.call(s.register_literal-8, s.register_literal-2)
        self.call(self.cap.register-6, self.cap.register+6)
        assert word(t, self.cap.callback_field) == self.cap.callback | 1
        self.call(p.lists, p.lists+0x3c)
        assert [word(t, addr+12) for addr in (*self.headers[1:], s.work)] == [3, 2, 5, 1]
        # The state-3 detour queues a different callback. Construct its
        # native 60-record ring too; don't silently drop an unbound send.
        if not self.reuse_dispatcher:
            self.call(0x10201de6, d.worker_startup[1])
            self.call(p.queue+14, p.queue+30)
        self.call(p.aux_task, p.aux_loop+0x3e)
        self.call(p.limits, p.limits+0x84)
        self.call(p.config_init, p.config_init+0x12)
        self.call(d.worker_startup[0]+0x9b4, d.worker_startup[0]+0x9bc)
        self.extra_cfg = None
        table = word(t, word(t, word(t, 0x10100024)+0x3c)+0x1bc)
        for selector in (0x80510100, 0x80470400):
            self.flags.services[selector] = word(t, table+4*((selector >> 16)-0x10000))
        # Producer.bind stopped just before the job task constructor BL.
        job = self.aux.job
        t.cpu.reg_write(R4, word(t, job+0x30))
        t.cpu.reg_write(R5, job)
        self.call(self.aux.init_job[1]-16, p.job_loop+0x42)
        assert t.unpack(job+0x24, '2I') == (self.worker | 1, 15)
        self.tasks_ready = [s.ready-0x4c, self.raw-0x1044]
        self.handles = [word(t, obj+0x20) for obj in self.tasks_ready]
        self.meta_group = word(t, self.reg.handler_context+0x24)
        assert not any(self.flags.bits(h) for h in (*self.handles, self.meta_group, word(t, job+32)))

    def snapshot(self):
        t, s, (frame, graph, arg) = self.t, self.s, self.identity
        assert word(t, graph) == arg and word(t, arg+12) == frame
        return dict(lists=[contents(t, h) for h in self.headers], work=contents(t, s.work),
                    participants=word(t, s.callbacks-0x24), uses=word(t, frame+0x14c),
                    slot=word(t, s.callbacks+0x1f4), decision=word(t, s.callbacks-0xa8),
                    events=[self.flags.bits(h) for h in (*self.handles, self.meta_group)],
                    records=[word(t, h) for h in self.records], skip=word(t, arg+4))

    def issue(self, n):
        t, raw = self.t, self.raw
        if n > 1:
            self.call(self.admission['factory'], STOP, CFG, 0)
        f, g, a = frame_addresses(n)
        assert self.aligned == [x for i in range(2, n+1) for x in frame_addresses(i)]
        assert word(t, f) == n and word(t, g) == a and word(t, a+12) == f
        assert word(t, f+0x12c) == raw and not word(t, f+0x94)
        descriptor = word(t, f+0x68)
        record, index, address = t.unpack(descriptor+4, '3I')
        assert t.unpack(record, '2I') == (address, 0x188dc00)
        assert t.unpack(descriptor+0x34, 'I') == (address,)
        side = word(t, f+0x130)
        current = contents(t, raw+0x90)
        assert len(current) == n and current == contents(t, raw+0xb0)
        assert current[-1] == descriptor and index == (n-1) % 4
        assert contents(t, self.s.ready-32) == [f]
        assert self.t.unpack(a+0x74, 'B') == (1,)
        assert self.raw_stores[-1][1:] == (f, descriptor)
        assert word(t, raw) == 2 and not contents(t, raw+0x50)
        self.issues.append(dict(n=n, identity=(f, g, a), descriptor=descriptor, record=record,
                                index=index, base=address, length=word(t, record+4), raw=current,
                                rotation=contents(t, raw+16), refs70=contents(t, raw+0x70),
                                companion=(side, word(t, f+0x74)),
                                held=word(t, self.admission['held_pair'][0]),
                                owner1=t.unpack(self.identity[0]+12, 'B')[0],
                                ready=contents(t, self.s.ready), arg74=t.unpack(a+0x74, 'B')[0]))

    def park_pair(self):
        t, k = self.t, self.wait
        pair = []
        for lane in (0, 1):
            tc = WORK_BASE+0x100*lane
            t.put(tc+0x2b, 'B', 1)
            with source_probe(t):
                select_task(t, k, tc)
                self.call(self.gs.receiver, k.parked, self.tasks[lane][0],
                          stack=WORK_BASE+0x2000+lane*0x1000)
                wait = parked_wait(t, self.flags, self.groups[lane], 2, 0, timeout=1000, task=tc)
                pair.append((wait, t.cpu.context_save()))
                t.on_irq_stack(k.unlock, k.lock, thumb=False)
        select_task(t, k, SCHEDULER_TCB)
        return pair

    def resume_pair(self, pair):
        t, g = self.t, self.gs
        for lane, (w, ctx) in enumerate(pair):
            select_task(t, self.wait, w['task'])
            t.cpu.context_restore(ctx)
            t.advance(self.wait.restore_wait, SENDERS[self.build].wait_returns[lane])
            assert t.cpu.reg_read(R0) == 1
            self.until(SENDERS[self.build].wait_returns[lane], g.complete)
            assert registers(t.cpu, R0, R1) == (lane << 28, self.identity[1])
            self.until(g.complete, g.receiver+0x20)
        select_task(t, self.wait, SCHEDULER_TCB)
        assert self.flags.bits(self.handle) == 1
        self.call(self.loop, g.scheduler_sleep, SCHEDULER, stack=SCHED_STACK)
        self.advance_all(self.identity[1], peers_only=True)

    def bind_side_profile(self):
        t, p, gate = self.t, self.p, SOURCE_GATE[self.build]
        res = self.src['owner'].resource
        t.cpu.reg_write(R4, 0x15)
        self.call(*res.common_loop)
        start, stop = res.mode_loop
        t.run(start-0x26, stop=start, regs=((R5, WORK_BASE+0x4400),))
        t.run(start, stop=stop, regs=((R4, 0x15),))
        t.run(p.queue+0x276, stop=p.queue+0x282, regs=((R4, gate.state-7+0x3e8),))

    def source_turn(self, literal):
        t, p, s, d, cap = self.t, self.p, self.s, self.d, self.cap
        frame, graph, arg = self.identity
        gate = SOURCE_GATE[self.build]
        group = self.meta_group
        pair = self.park_pair()
        if self.variant != 'empty':
            self.issue(2)

        def waits():
            return [wait_state(t, self.flags, w) for w, _ in pair]

        held = waits()
        before = self.snapshot()
        if self.variant == 'empty':
            assert before['lists'] == [[frame], [], [], []]
            self.call(cap.entry, gate.send+2)
            assert held == waits() and all(w['state'] == 2 for w in held)
            return dict(held=held, before=before, after=self.snapshot(), awake=waits())
        assert before['lists'] == [[frame_addresses(2)[0]], [frame], [], []]
        assert [w['state'] for w in held] == [2, 2]
        first = len(self.flags.calls)
        self.call(cap.entry, p.send)
        paused = self.snapshot()
        assert registers(t.cpu, R0, R1) == (0x041a0009, frame)
        assert waits() == held
        self.until(p.send, gate.send+2)
        awake = waits()
        selected = self.snapshot()
        assert [w['state'] for w in awake] == [1, 1]
        assert selected['lists'][2] == [frame] and selected['events'] == [1, 0, 0]
        detour = s.capture-0x2ae4
        ring = detour+0x2c
        packet, stride, capacity, depth = t.unpack(ring, '4I')
        assert (stride, capacity, depth) == (0x5c, 60, 1)
        packet += stride * word(t, ring+16)  # real read cursor after any previous commands
        assert word(t, packet) == p.side_callback | 1
        self.side = dict(state=t.unpack(gate.state, 'B')[0], ring=ring, packet=packet,
                         callback=word(t, packet), depth=depth, stride=stride, capacity=capacity)
        if self.variant == 'detour':
            # Independent counterfactual schedule: also initialize the 0x15
            # profile row needed by this different frame and bind its table.
            self.bind_side_profile()
            self.call(d.worker, p.side_callback, detour)
            assert word(t, ring+12) == 0 and t.cpu.reg_read(R0) == packet
            self.until(p.side_callback, d.worker+0x1c)
            other = frame_addresses(3)[0]
            assert word(t, other+0x144) == self.extra_cfg != CFG
            assert contents(t, s.ready) == [other] and contents(t, s.ready+32) == [frame]
            assert word(t, other+0x12c) == self.raw
            self.side.update(replaced=contents(t, self.raw+0x90), first=word(t, frame+0x68),
                             new_descriptor=word(t, other+0x68), other=other, config=self.extra_cfg, snapshot=self.snapshot(),
                             next_state=t.unpack(gate.state, 'B')[0], raw=word(t, other+0x12c),
                             number=word(t, other), mode=t.unpack(other+13, 'B')[0])
            return self.side
        self.call(d.worker, d.worker+0x1c, self.tasks_ready[0])
        pending = self.snapshot()
        assert pending['lists'][3] == [frame] and pending['events'] == [0, literal, 0]
        assert pending['slot'] == (frame if literal else 0)
        out = dict(detour=self.side, groups=(*self.groups, *self.handles, group), tasks=self.tasks_ready,
                   before=before, held=held, paused=paused, awake=awake, selected=selected, pending=pending,
                   records=self.records, threshold=word(t, s.callbacks-0x34),
                   cfg2794=t.unpack(CFG+0x2794, 'B')[0],
                   timing=[t.unpack(CFG+i, '2I') for i in (0x2d3c, 0x2d44, 0x2e50, 0x2e58)])
        if literal:
            # One suspended *real* task; isolate the call inside 041A000A
            # from later pair publication without entering a callback tail.
            send = cap.callback-0xe0
            self.call(d.worker, send, self.tasks_ready[1])
            out['inside'] = self.snapshot()
            assert registers(t.cpu, R0, R2) == (0x041a0006, s.dispatcher | 1)
            assert word(t, t.cpu.reg_read(R1)) == frame
            self.until(send, send+2)
            out['after_blx'] = self.snapshot()
            assert self.flags.bits(group) == 2
            self.until(send+2, d.worker+0x1c)
        out['done'] = self.snapshot()
        out['posts'] = [args[:2] for _, op, args, _ in self.flags.calls[first:]
                        if op == SET and args[0] in out['groups']]
        self.resume_pair(pair)
        out['lanes'] = states(t, graph)
        out['skip'] = word(t, arg+4)
        return out

    def inspect(self, variant):
        t, b = self.t, self.build
        self.p, self.d = SITES_RAW[b], SITES[b]
        self.cap, self.s = CAPTURE[b], INPUT_SUPPLIER[b]
        self.headers = [self.s.ready+i for i in (-32, 0, 32, 64)]
        self.records = [CONTROLLER[b].resource_base+0x18*i+0x14 for i in (1, 2)]
        literal = int(variant != 'off')
        self.issues = []
        self.variant = variant
        prepare_metadata(self)
        with source_probe(t):
            self.startup()
        self.observed = []
        self.allocate_gate = []
        check = self.d.callback-0x802
        store = self.src['owner'].s.assign_store
        self.raw_stores = []
        raw_store = self.p.mirror+0x2e00
        # Including F1, before the launch decision. This gate precedes
        # W8 assignment; the earlier +6C membership word is not this byte.
        def observe(cpu, pc, width, unused):
            a = cpu.reg_read(R6)
            if pc == raw_store:
                self.raw_stores.append((pc, *registers(cpu, R4, R0)))
            elif pc == check:
                self.allocate_gate.append((pc, a, word(t, a+12), t.unpack(a+0x74, 'B')[0]))
            else:
                self.observed.append((pc, *registers(cpu, R0, R1, R4)))

        self.excluded = dict(dynamic=store, static=store-24, publish=self.s.publish,
                             supplier=self.s.producer, mask=self.s.mask_event, feeder=self.s.capture_feeder,
                             submit=t.s.submit, post_submit=NOTICES[b].submit_notice,
                             terminal=GRAPH_QUEUE[b].terminal)
        self.markers = dict.fromkeys((raw_store, check, *self.excluded.values()), observe)
        with code_hooks(t, self.markers):
            self.identity = acquire_first(self)
            frame, graph, arg = self.identity
            self.raw = word(t, frame+0x12c)
            self.launch(graph)
        inputs = metadata_input(self, frame, 'delay')
        with source_probe(t), self.heap(), code_hooks(t, self.markers):
            self.tasks_start()
            boot = self.command(literal)
            self.issue(1)
            return self.follow_raw(variant, boot, inputs)

    def follow_raw(self, variant, boot, inputs):
        t, s, p, cap = self.t, self.s, self.p, self.cap
        frame, graph, arg = self.identity
        fields = [(frame+12, 1), (frame+0x14c, 4), (arg+0x6c, 4), (arg+4, 4),
                  (s.callbacks+0x1f4, 4), (s.callbacks-0xa8, 4), (s.work+8, 4),
                  (s.callbacks-0x24, 4), (self.raw+0x98, 4), (self.raw+0xb8, 4),
                  (frame+0x94, 4), (frame+0xa8, 4), *((addr, 4) for addr in self.records)]
        gate = SOURCE_GATE[self.build]
        count = EXTRA[self.build][2]+0xde0
        self.compare = count
        notice = self.admission
        setup = self.aux.load_callback[0]
        events = []
        points = {
            SUPPLY[self.build].pending_to_ready[0]: 'drain', p.shift-0x150: 'append',
            cap.callback: 'capture', s.dispatcher: 'dispatch',
            gate.reject: 'state3', p.forward: 'forward', cap.callback+0x22a: 'member',
            p.register-0x1622: 'command', cap.callback-0xe0: 'send6',
            p.register-0x1556: 'decision', p.mirror-0x1110: 'publish_slot',
            count: 'compare', count+18: 'poll', count+0x2c: 'send80',
            p.shift: 'align', p.shift+0x72: 'repeat', p.shift+0xda: 'scan',
            p.shift+0x13a: 'shift', setup-0xb16: 'callback', self.aux.receive: 'receive',
            self.aux.activate: 'activate', self.worker: 'job', setup-0x7e: 'aux_request',
            self.aux.send: 'os_send', self.d.callback: 'controller',
            self.d.launch_post-0x46: 'threshold', p.shift+0x3c: 'look',
            p.shift+0x5c: 'look', p.shift+0x9e: 'target', p.shift+0xca: 'match',
        }

        def log(cpu, pc, width, unused):
            label = points[pc]
            x, y = registers(cpu, R0, R1)
            if label == 'append' and x not in (self.raw+0x90, self.raw+0xb0):
                return
            if label == 'member':
                assert y == frame and x and word(t, x+8) == frame
            if label in ('look', 'scan', 'target'):
                y = cpu.reg_read(R5)
            if label == 'match':
                x, y = cpu.reg_read(R6), word(t, cpu.reg_read(SP)+4)
            if label == 'shift':
                x, y = cpu.reg_read(R5), word(t, self.raw+0x98)
            if label == 'threshold':
                x, y = word(t, CONTROLLER[self.build].controller+0x4c), cpu.reg_read(R5)
            if label == 'repeat':
                x, y = cpu.reg_read(R8), cpu.reg_read(R5)
            if label == 'align':
                events.append((label, pc, x, y, *registers(cpu, R2, R3), word(t, cpu.reg_read(SP))))
                return
            events.append((label, pc, x, y))

        with code_hooks(t, dict.fromkeys(points, log)), watch_writes(t, fields) as changes:
            source = self.source_turn(int(variant != 'off'))
            result = dict(command=boot, source=source, events=events, writes=changes)
            if variant not in ('empty', 'detour', 'off'):
                self.issue(3)
                result['lane'] = self.lane()
                result['controller'] = self.controller(int(variant))
        assert not self.observed
        q = GRAPH_QUEUE[self.build]
        owner = self.src['owner']
        result.update(issues=self.issues, gate=self.allocate_gate, stores=self.raw_stores, extra=self.observed,
                      end=dict(active=contents(t, q.header+64), pending=contents(t, q.header),
                               owner=t.unpack(frame+12, 'B')[0], member=word(t, arg+0x6c),
                               route=t.unpack(arg+0x74, 'B')[0], uses=word(t, frame+0x14c),
                               states=states(t, graph), fields=[word(t, frame+i) for i in (0x94, 0xa8)],
                               pool=[owner.members(i) for i in (0x10, 0x70, 0x90)],
                               work=contents(t, s.work), participants=word(t, s.callbacks-0x24),
                               iip_writes=len(self.mmio), model_io=len(self.dev.io)))
        if variant == '7':
            result['setup'] = dict(excluded=self.excluded, identity=self.identity, factory=notice['factory'],
                                   owner_requests=notice['owner_requests'], writes=notice['writes'],
                                   source_writes=notice['source_writes'], launch=notice['launch'],
                                   raw=self.raw, list_headers=self.headers, work=s.work,
                                   boot=notice['boot'], omitted=notice['omitted_service'],
                                   input=inputs['zero_inputs'], controller=CONTROLLER[self.build].controller)
        return result

    def lane(self):
        t, cpu, k = self.t, self.t.cpu, self.wait
        frame, graph, arg = self.identity
        task, queue = self.workers[0, 1]
        tc = WORK_BASE+0x600
        idle = cpu.context_save()
        t.put(tc+0x2b, 'B', 1)
        select_task(t, k, tc)
        first = len(self.flags.calls)
        c = self.compare
        self.call(self.gs.receiver, c, task, stack=WORK_BASE+0x4000)
        assert registers(cpu, R0, R1, R5) == (3, self.raw, frame)
        calls = self.flags.calls[first:]
        assert calls[0][2][0] == queue
        assert [(a[:3], limit) for _, op, a, limit in calls if op == WAIT] == [
            ((self.meta_group, 2, 0), 1000)]
        assert not self.flags.bits(self.meta_group)
        data = dict(count=word(t, self.raw+0x98), group=self.group, queue=queue,
                    meta_wait=next(call for call in calls if call[1] == WAIT), compare=c)
        data['polls'] = []
        # At three entries let the actual bounded loop expire. The fourth
        # admission in all other schedules happens during the second sleep.
        limit = cpu.reg_read(R9)
        assert limit == 1000 and not cpu.reg_read(R7)
        exhaust = self.variant == '3'
        for tick in range(limit if exhaust else 2):
            self.until(c, c+22)
            pc, op, args, timeout = self.flags.calls[-1]
            assert op == WAIT and args[:3] == (self.group, 0x80000000, 1) and not timeout
            assert not self.flags.bits(self.group) & 0x80000000 and cpu.reg_read(R0) == 1
            alarm = self.clock
            self.until(c+22, alarm.s.delay_park)
            assert t.unpack(tc+0x2b, 'B') == (2,)
            deadline = t.unpack(tc+0x60, 'Q')[0]
            sleeping = cpu.context_save()
            t.on_irq_stack(k.unlock, k.lock, thumb=False)
            cpu.context_restore(idle)
            select_task(t, k, SCHEDULER_TCB)
            supply = not exhaust and tick == 1
            if supply:
                self.issue(4)
            assert t.unpack(tc+0x2b, 'B') == (2,)
            now = alarm.snapshot()['now']
            assert not alarm.dispatch_at(deadline)
            assert t.unpack(tc+0x2b, 'B') == (1,)
            select_task(t, k, tc)
            cpu.context_restore(sleeping)
            last = tick+1 == limit
            t.advance(alarm.s.delay_resume, c+32 if last else c)
            assert cpu.reg_read(R7) == tick+1 and cpu.reg_read(R5) == frame
            if not last:
                assert registers(cpu, R0, R1) == (3+int(supply), self.raw)
            data['polls'].append(dict(pc=pc, args=args[:3], timeout=timeout, delay=(c+22, 1),
                                       clock=(now, deadline), resumed=None if last else cpu.reg_read(R0)))
        self.until(c+32 if exhaust else c, c+0x2c)
        assert registers(cpu, R0, R1) == (0x041b0080, arg) and word(t, arg+12) == frame
        data['notify'] = (c+0x2c, *registers(cpu, R0, R1, R2))
        self.until(c+0x2c, k.parked)
        self.lane_context = cpu.context_save()
        self.waiting = parked_wait(t, self.flags, self.group, 0x10000000, 1, timeout=1000, task=tc)
        t.on_irq_stack(k.unlock, k.lock, thumb=False)
        cpu.context_restore(idle)
        select_task(t, k, SCHEDULER_TCB)
        ctl = CONTROLLER[self.build].controller
        assert word(t, ctl+0x54) == arg
        return dict(data, waiting=self.waiting, argument=word(t, ctl+0x54),
                    controller_bits=self.flags.bits(self.admission['worker_group']))

    def controller(self, n):
        t, d, k, p = self.t, self.d, self.wait, self.p
        for i in range(5, n+1):
            self.issue(i)
        frame, graph, arg = self.identity
        ctl = CONTROLLER[self.build].controller
        tc = WORK_BASE+0x4800
        t.put(tc+0x2b, 'B', 1)
        select_task(t, k, tc)
        idle = t.cpu.context_save()
        self.call(d.worker, p.shift, d.worker_context)
        assert registers(t.cpu, R0, R1, R2, R3) == (0, self.raw, word(t, frame+0x68), 11)
        assert word(t, t.cpu.reg_read(SP)) == 4
        ret = t.cpu.reg_read(LR) & ~1
        self.until(p.shift, ret)
        shift = t.cpu.reg_read(R0)
        assert shift == (3 if n == 7 else 0xffffffff)
        out = dict(shift=shift, returned=ret, argument=word(t, ctl+0x54),
                   threshold=word(t, ctl+0x4c), state=wait_state(t, self.flags, self.waiting))
        if shift == 0xffffffff:
            self.until(ret, d.callback-0x35e)
            assert t.cpu.reg_read(R0) == 1 and not word(t, ctl+0x4c)
            return dict(out, retry=(d.callback-0x35e, 1), remaining=contents(t, self.raw+0x90))
        assert shift == 3
        task_send = self.aux.send
        self.until(ret, task_send)
        queue, packet = registers(t.cpu, R0, R1)
        send_return = t.cpu.reg_read(LR) & ~1
        self.until(task_send, send_return)
        assert t.cpu.reg_read(R0) == 0
        out['mail'] = (task_send, queue, packet, send_return, t.cpu.reg_read(R0))
        self.until(send_return, ret+0x1f2)
        assert registers(t.cpu, R1, R2, R3) == (4, 0, 1000)
        out.update(remaining=contents(t, self.raw+0x90), mirror=contents(t, self.raw+0xb0))
        self.until(ret+0x1f2, k.parked)
        # Second kernel waiter on the SAME group; parked_wait assumes a
        # singleton. Keep the lane at the head and check both actual links.
        group = self.flags.object(self.group)
        _, op, args, limit = self.flags.calls[-1]
        assert (op, args[:3], limit) == (WAIT, (self.group, 4, 0), 1000)
        assert t.unpack(group, '2I') == (self.waiting['task'], tc)
        w = dict(group=group, handle=self.group, task=tc, result_word=word(t, tc+0x40))
        saved = t.cpu.context_save()
        t.on_irq_stack(k.unlock, k.lock, thumb=False)
        t.cpu.context_restore(idle)
        select_task(t, k, SCHEDULER_TCB)
        out['aux'] = self.deliver(w)
        select_task(t, k, tc)
        t.cpu.context_restore(saved)
        t.advance(k.restore_wait, ret+0x1f6)
        out['builder'] = self.builder(ret+0x1f6)
        out['lane_after'] = wait_state(t, self.flags, self.waiting)
        return out

    def deliver(self, wait):
        t, a, p = self.t, self.aux, self.p
        queue = word(t, p.mailbox+0x20)
        assert queue == 0x100000b
        req = next(args[1] for _, op, args, _ in reversed(self.flags.calls)
                   if op == 0x80340200 and args[0] == queue)
        header = t.unpack(req+8, '5I')
        assert header[0] == req and header[2] == 0x42193081
        self.call(p.aux_loop, a.receive, p.mailbox, stack=WORK_BASE+0x3000)
        assert t.cpu.reg_read(R0) == req
        self.until(a.receive, a.activate)
        assert registers(t.cpu, R0, R1) == (a.job, 4) and word(t, self.cell) == req
        self.until(a.activate, p.aux_loop+0x1e)
        h = word(t, a.job+32)
        assert self.flags.bits(h) == 4
        held = wait_state(t, self.flags, wait)
        assert held['state'] == 2 and held['result'] == TIMEOUT
        t.cpu.mem_map(0x24000000, 0x10000)  # table SRAM; not a RAW or Y/C surface
        self.call(p.job_loop, self.worker, a.job, stack=WORK_BASE+0x3000)
        assert registers(t.cpu, R0, R1) == (a.job, 4)
        self.until(self.worker, header[1] & ~1)
        assert registers(t.cpu, R0, R1) == (header[2], header[4])
        self.until(header[1] & ~1, p.job_loop+0x1e)
        resumed = wait_state(t, self.flags, wait)
        assert resumed['state'] == 1 and resumed['result'] == 0
        return dict(queue=queue, receiver=a.receive, header=header, cell=self.cell,
                    job=a.job, worker=self.worker, command=4, handle=h, held=held, resumed=resumed,
                    lane=wait_state(t, self.flags, self.waiting), sram=(0x24000000, 0x10000))

    def builder(self, start):
        t = self.t
        other = self.src['owner'].pool-0x1d0
        call = self.aux.load_callback[0]-0x4a
        self.until(start, call)
        assert registers(t.cpu, R0, R1) == (self.identity[0], 4)
        request = t.cpu.reg_read(R2)-4
        self.until(call, call-0xca2)
        assert registers(t.cpu, R0, R1) == (1, other)
        guard = dict(check=call-0xca2, header=other, available=contents(t, other+16),
                     pending=contents(t, other+0x90), raw=contents(t, self.raw+0x90))
        self.until(call-0xca2, call+4)
        assert not t.cpu.reg_read(R0)
        self.until(call+4, self.p.serializer+0x34)
        assert t.cpu.reg_read(R5) == request and registers(t.cpu, R1, R2) == (36, 20)
        assert not word(t, request+8)
        return dict(call=call, guard=guard, result=0, request=request, raw0=word(t, request+8),
                    refs70=contents(t, self.raw+0x70), list_ac=word(t, self.identity[0]+0xac),
                    copy=(self.p.serializer+0x34, 36, 20))
