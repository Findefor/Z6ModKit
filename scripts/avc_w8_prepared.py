"""Continue the seven-entry RAW guest through stock mode-6 companion and W8 assignment."""

from contextlib import contextmanager
from typing import NamedTuple

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ

from avc_producer_stream import frame_addresses
from avc_w8_admit import CFG
from avc_w8_companion import observe_companion
from avc_w8_graph import MAIL, SCHED_STACK, WORK_BASE, states
from avc_w8_lifetime import GRAPH_QUEUE
from avc_w8_raw import Capture
from avc_w8_wake import SOURCE_GATE
from check_pool_origin import contents
from check_w8_admission import Boundary, NODES
from trace_card_avc import SCHEDULER, SCHEDULER_TCB
from trace_card_controller import SITES as CONTROLLER
from trace_card_wait import select_task
from trace_iip_completion import parked_wait, wait_state
from trace_mipu_image_wait import run_slice
from trace_mipu_registration import STATE, activate_irq
from trace_mipu_wait import (MIPU, PC, LR, R0, R1, R2, R3, R4, R5, SET, STOP, WAIT,
                             code_hooks, ensure_page, registers, watch_writes, word)


class Route(NamedTuple):
    profile: int
    packed: int
    type8_copy: int
    aux_store: int
    read_aux: int
    normal: int
    switch: int
    running: int
    helper_return: int
    first_start: int
    port: int
    device: int
    post: int
    table: int


ROUTES = {
    'C1.62': Route(0x10314e8a, 0x10314d8a, 0x102653e0, 0x102669ce, 0x102bf8ea,
                   0x103d28ee, 0x103d29aa, 0x103d28ca, 0x103cddf2, 0x10265da4,
                   0x103878ca, 0x102435c0, 0x10243832, 0x1197afac),
    'C1.70': Route(0x103157fe, 0x103156fe, 0x1026551c, 0x10266b0a, 0x102bfc9e,
                   0x103d371e, 0x103d37da, 0x103d36fa, 0x103cec22, 0x10265ee0,
                   0x103885de, 0x102436fc, 0x1024396e, 0x119938f4),
}
CONTROLLER_TASK = WORK_BASE+0x4800
# Keep the suspended original lane, peer and both command-1 stacks disjoint.
SCRATCH = 0x31200000
SEND = 0x80340200


class Prepared(Capture):
    extra_events = 0
    last_factory = 18
    initial_mailboxes = 13
    seed_legacy_config = False  # event 54 lives here, the real config is at CFG
    additional_resources = (0x1f,)

    def select_profile(self, param):
        t, owner, s = self.t, self.owner, self.route
        # The 32-byte caller frame is the profile parameter. Execute the BL
        # selecting a profile and the packer's STRB, not a host result store.
        inputs = [t.unpack(CFG+i, 'B')[0] for i in (0, 0x2795, 0x4d5, 0x4d6)]
        if self.schedule == 'profile2':
            t.put(param, 'I', owner.profile)  # historical, intentionally mismatched control
            table = owner.resource.mode_tables[0]
        else:
            self.call(s.profile, s.packed, CFG, stack=param+32)
            owner.profile = t.unpack(param, 'B')[0]
            assert owner.profile == 4
            table = s.table
        assert inputs == [1, 0, 1, 0]
        common = owner.resource.common_table
        self.selection = dict(inputs=inputs, profile=owner.profile, common=common, table=table,
                              param=param, row19=t.unpack(word(t, common+4*0x19), '6I'),
                              row1a=t.unpack(word(t, table+4*0x1a), '6I'),
                              rows1f=[word(t, base+4*0x1f) for base in (common, table)])
        if self.selection['rows1f'][1]:
            self.selection['row1f'] = t.unpack(self.selection['rows1f'][1], '6I')

    def tasks_start(self):
        super().tasks_start()
        t, reg, a, r = self.t, self.reg, self.aux, self.route
        t.cpu.mem_map(SCRATCH, 0x10000)
        jobs = word(t, self.wait.iip_init+0x3fc)
        run_slice(t, a.init_job, regs=((R4, 9), (R5, jobs)))
        self.job9 = word(t, jobs+36)
        assert registers(t.cpu, R0, R1, R2) == (self.job9, self.worker | 1, 15)
        self.until(a.init_job[1], self.p.job_loop+0x42)
        self.call(a.bind_irq, STOP, self.job9)
        # Platform storage, as for the separate W8 probe. No raw/Y/C data.
        assert word(t, STATE+4)
        activate_irq(t, MIPU[self.build], 0)
        for bank in (0x20380000, 0x203c0000):
            for i in range(0, 0x6000, 4096):
                ensure_page(t, bank+i)
        ensure_page(t, 0x0428700c)
        assert not word(t, 0x0428700c)  # no supplied power-status bit on this path
        for i, index in enumerate((0xe8, 0x156, 0x152)):
            t.put(word(t, reg.device_lookup+8)+4*index, 'I', SCRATCH+0x100*i)
        for pc in (reg.task_setup, reg.task_setup+0x12):
            self.call(pc, reg.task_receive+0x3e)
        self.primary, self.peer = MIPU[self.build].event_object
        # Assignment-only boot omits IRQ registration and the RX clone.
        # Port extends the two initializers; neither probe downloads code.
        for addr in (0x24060000, 0x24061000, 0x15f1fde0, 0x15f20000):
            ensure_page(t, addr)
        self.init_port()
        self.init_device()
        for pc in (r.device+0xfc0, r.device+0xfd6):
            self.call(pc)
        self.call(r.device+0x1022, r.device+0x104c)
        # A live dispatcher already has its handle; no second constructor.
        expected = 0x1000037 - self.reuse_dispatcher + self.extra_events
        assert t.unpack(0xc1808d20, '3I') == (0xc1806ea8, expected, 1), hex(word(t, 0xc1808d24))
        assert word(t, 0xc1806eb0) == 0xc1806ef4
        assert word(t, 0xc1806ef4+12) == ((r.device+0x22) | 1)
        self.port_group = word(t, 0xc1806ec0)
        assert not self.flags.bits(self.port_group)
        self.jobs = (a.job, self.job9)
        groups = [word(t, task+off) for task, off in (
            (self.primary, 0x14c), (self.peer, 0x14c), (self.job9, 0x20), (self.job9, 0x2c))]
        assert len(set(groups)) == 4 and not any(self.flags.bits(h) for h in groups)
        self.selection.update(events=groups, registry1f=word(t, self.owner.resource.registry+4*0x1f),
                              boot=self.admission['boot']['entries'])

    def init_device(self):
        r = self.route
        self.call(r.device, r.device+12)
        self.until(r.device+20, STOP)
        self.call(r.device+0xa8, r.device+0xd0)

    def init_port(self):
        self.call(self.route.port, self.route.port+0x26)

    def inspect(self, variant):
        t, b = self.t, self.build
        self.owner, self.route = self.src['owner'], ROUTES[b]
        self.ctl = CONTROLLER[b].controller
        self.schedule = variant
        self.companion_init = variant != 'omit'
        self.routes, self.transfers, self.control = [], [], []
        self.held = None
        r = self.route

        def observe(cpu, pc, width, unused):
            if pc == r.aux_store:
                self.selection.setdefault('auxiliary', []).append(cpu.reg_read(R0))
            else:
                arg = cpu.reg_read(R5)
                self.routes.append((pc, arg, word(t, arg+12), t.unpack(self.ctl+1, '2B'),
                                    word(t, self.ctl+0x4c), word(t, arg)))

        def verify_store(cpu, pc, width, unused):
            field = 0xac if pc == companion.s.attach+4 else 0x94
            assert word(t, cpu.reg_read(R4)+field) == cpu.reg_read(R0) != 0

        sites = dict.fromkeys((r.aux_store, r.normal, r.running, r.switch), observe)
        with observe_companion(t, b) as companion, \
                code_hooks(t, {**sites, companion.s.attach+4: verify_store,
                               companion.s.attach+0x2e: verify_store}), \
                watch_writes(t, [(self.ctl+0x4c, 4), (self.ctl+1, 1)]) as changes:
            self.pool_watch = companion
            result = super().inspect('7')
            result.update(routes=self.routes, changes=changes, selection=self.selection,
                          companion=companion.report(self.identity[0]), gate=self.allocate_gate,
                          events=[a[:2] for _, op, a, _ in self.flags.calls if op == SET and
                                  a[0] in (self.group, self.admission['worker_group'])])
            if variant == 'delay':
                result['diagnostic'] = self.retirement_control()
        return result

    def retirement_control(self):
        """Destructive *separate* slices AFTER saving all continuous evidence.

        No graph or movie execution resumes. Test the mode-6 distinction
        between clearing a frame field and detaching a pool reference.
        """
        t, w = self.t, self.pool_watch
        s = w.s
        t.on_irq_stack(self.wait.unlock, self.wait.lock, thumb=False)
        self.idle_task()
        cursor = len(w.events)
        before = w.snapshot()
        frames = [frame_addresses(i)[0] for i in range(12, 19)]
        remaining = []
        for f in frames:
            # Take R4 and R5 from the real prologue. Exclude unrelated
            # resources (notably W8) and execute just the +AC arm.
            self.call(s.dispose, s.dispose+10, f, stack=SCRATCH+0x8000)
            self.until(s.clear-0x70, s.clear+4)
            remaining.append([word(t, other+0xac) for other in frames])
        assert w.snapshot() == before
        flush = s.dispose-0x44
        self.call(flush, flush+0x12, stack=SCRATCH+0x8000)
        return dict(entry=s.dispose, arm=s.clear-0x70, remaining=remaining,
                    flush=flush, events=w.events[cursor:], after=w.snapshot())

    def until(self, start, stop):
        # Differential schedule: stop before the fourth append BL. No SET,
        # producer callback, queue edit or entry at the consumer.
        if self.schedule in ('delay', 'early') and self.held is None and stop == self.aux.send:
            t, pool = self.t, self.pool_watch.s.pool
            site = self.route.type8_copy
            append = self.pool_watch.s.refill+0x46
            for i in range(4):
                super().until(start, site)
                assert registers(t.cpu, R0, R1, R4) == (0, pool, i)
                if i < 3:
                    super().until(site, site+4)
                    start = site+4
            super().until(site, append)
            assert t.cpu.reg_read(R0) == pool+0x90
            desc = t.cpu.reg_read(R1)

            def observe_hold():
                return dict(queues=self.pool_watch.snapshot()['queues'],
                            lane=wait_state(t, self.flags, self.waiting),
                            sends=sum(op == SEND and args[0] == 0x100000b for _, op, args, _ in self.flags.calls),
                            count=len(self.pool_watch.events), builder=word(t, self.reg.configuration+4),
                            threshold=word(t, self.ctl+0x4c))
            before = observe_hold()
            assert not before['sends'] and before['lane']['state'] == 2
            if self.schedule == 'early':
                # Separate guest, never resume it. Test the length predicate
                # with three published rows, not just the empty-list check.
                req = self.reg.configuration
                raw = contents(t, self.raw+0x90)
                self.call(self.pool_watch.s.builder, STOP, self.identity[0], 4, req+4,
                          stack=SCRATCH+0x9000)
                assert contents(t, self.raw+0x90) == raw and not word(t, req+8)
                assert self.pool_watch.snapshot()['queues'] == before['queues']
                guard = self.pool_watch.events[before['count']:]
                raise Boundary(dict(before=before, raw=raw, predicate=guard, result=t.cpu.reg_read(R0)))
            super().until(append, append+4)
            self.held = dict(site=append, item=desc, before=before, after=observe_hold())
            start = append+4
        super().until(start, stop)

    def deliver(self, wait):
        self.idle = self.t.cpu.context_save()
        return super().deliver(wait)

    def builder(self, start):
        t, req, c = self.t, self.reg.configuration, self.pool_watch
        call = self.aux.load_callback[0]-0x4a
        self.until(start, call)
        assert registers(t.cpu, R0, R1, R2) == (self.identity[0], 4, req+4)
        before = c.snapshot()
        self.until(call, call+4)
        result = t.cpu.reg_read(R0)
        assert result == int(self.companion_init)
        copies = [e for e in c.events if e['op'] == 'copy']
        for e in copies:
            assert t.unpack(e['destination'], '8I') == e['words']
        return dict(call=call, request=req, before=before, result=result,
                    after=c.snapshot()['queues'], raw=t.unpack(req+8, '4I'),
                    aux=t.unpack(req+0x34c, '4I'), copies_checked=len(copies),
                    w8=self.owner.members(0x50), w8_pending=self.owner.members(0x90))

    def follow_raw(self, variant, boot, inputs):
        row = super().follow_raw(variant, boot, inputs)
        b = row['controller']['builder']
        start = b['call']+4
        t = self.t
        prefix = dict(gate=row['gate'], raw=row['issues'], lane=row['lane'],
                      ctrl=row['controller'], end=row['end'], hold=self.held)
        if not b['result']:
            self.until(start, self.p.serializer+0x34)
            assert not word(t, b['request']+8)
            return dict(prefix, boundary=self.p.serializer+0x34)
        if self.schedule == 'profile2':
            self.until(start, self.route.read_aux)
            assert not t.cpu.reg_read(R3) and not any(b['aux'])
            return dict(prefix, boundary=self.route.read_aux, base=t.cpu.reg_read(R3),
                        enabled=word(t, b['request']+0x370))
        self.ledger, self.reads = [], []
        self.watch_set = [d['address'] for d in b['before']['descriptors']]
        with self.bus():
            self.configure(start)
            self.more(8, 12)
            if self.schedule == 'defer':
                # Move F13 before the controller turn. The first grant is
                # not a durable mode change, even if the ID exceeds 12.
                self.more(13, 13)
                raise Boundary(dict(issued=self.ledger, state=t.unpack(self.ctl+1, 'B')[0],
                                    threshold=word(t, self.ctl+0x4c), route=self.routes[-1]))
            self.start_stream()
            self.more(13, self.last_factory)
            graph = self.progress()
        tail = self.balance()
        return dict(prefix, messages=self.transfers, control=self.control, assignments=self.ledger,
                    markers=self.observed, graph=graph, final=tail, accesses=self.reads)

    @contextmanager
    def bus(self):
        """Observe actual guest transactions, including same-value doorbells."""
        t = self.t
        self.mmio_port, self.go, self.backing_access = [], [], []
        self.calibration = set()

        def watch(cpu, access, addr, size, value, unused):
            pc = cpu.reg_read(PC)
            if 0x24061000 <= addr < 0x24062000:
                self.mmio_port.append((pc, addr, size, value))
            elif addr == 0x20380008:
                self.go.append((pc, value))
            elif 0x15f1f000 <= addr < 0x15f21000:
                self.calibration.add(addr)
            elif 0x8af14400 <= addr < 0x8af4a400:
                self.backing_access.append((pc, addr, size))
            else:
                base = next((p for p in self.watch_set if p <= addr < p+32), None)
                if base:
                    self.reads.append((len(self.ledger)+8, pc, 'R' if access == UC_MEM_READ else 'W',
                                       base, addr-base, size))

        both = UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE
        hooks = [t.cpu.hook_add(kind, watch, begin=lo, end=hi) for kind, lo, hi in (
            (UC_HOOK_MEM_WRITE, 0x24061000, 0x24061fff), (UC_HOOK_MEM_WRITE, 0x20380008, 0x20380008),
            (UC_HOOK_MEM_READ, 0x15f1f000, 0x15f20fff), (both, 0x8af14400, 0x8af4a3ff),
            (both, min(self.watch_set), max(self.watch_set)+31))]
        try:
            yield
        finally:
            for hook in hooks:
                t.cpu.hook_del(hook)

    def switch_out(self, mask):
        t, k = self.t, self.wait
        _, op, args, timeout = self.flags.calls[-1]
        assert (op, args[:3], timeout) == (WAIT, (self.group, mask, 0), 1000)
        tc = CONTROLLER_TASK
        assert t.unpack(tc+0x2b, 'B') == (2,)
        wait = dict(task=tc, handle=self.group, group=self.flags.object(self.group),
                    result_word=word(t, tc+0x40))
        saved = t.cpu.context_save()
        self.control.append(dict(wait=mask, before=wait_state(t, self.flags, wait)))
        t.on_irq_stack(k.unlock, k.lock, thumb=False)
        self.idle_task()
        return saved, wait

    def idle_task(self):
        self.t.cpu.context_restore(self.idle)
        select_task(self.t, self.wait, SCHEDULER_TCB)

    def restore(self, suspended, after):
        saved, wait = suspended
        t = self.t
        awake = wait_state(t, self.flags, wait)
        assert awake['state'] == 1 and not awake['result']
        select_task(t, self.wait, CONTROLLER_TASK)
        t.cpu.context_restore(saved)
        t.advance(self.wait.restore_wait, after)
        assert t.cpu.reg_read(R0) == 1
        self.control[-1].update(awake=awake, returned=after, result=t.cpu.reg_read(R0))

    def receive(self, task, handler, stack):
        t, loop = self.t, self.p.aux_loop
        queue = word(t, task+32)
        _, _, (_, packet, *_), _ = next(call for call in reversed(self.flags.calls)
                                         if call[1] == SEND and call[2][0] == queue)
        self.call(loop, handler, task, stack=stack)
        assert t.cpu.reg_read(R0) == packet
        assert self.flags.calls[-1][1] == 0x80350300 and self.flags.calls[-1][2][0] == queue
        header = t.unpack(packet+8, '5I')
        assert header[0] == packet
        self.transfers.append(dict(task=task, queue=queue, receiver=handler, header=header))
        return header

    def iip_turn(self, job, command):
        t, p, a = self.t, self.p, self.aux
        h = self.receive(p.mailbox, a.receive, SCRATCH+0x2000)
        self.until(a.receive, a.activate)
        assert registers(t.cpu, R0, R1) == (job, command)
        self.until(a.activate, p.aux_loop+0x1e)
        self.call(p.job_loop, self.worker, job, stack=SCRATCH+(0x3000 if job == a.job else 0x4000))
        assert registers(t.cpu, R0, R1) == (job, command)
        callback = h[1] & ~1
        self.until(self.worker, callback)
        assert registers(t.cpu, R0, R1) == (h[2], h[4])
        # START handler publishes the reply before its own wait. Keep that
        # stack suspended; do not model a completed IIP image.
        stop = p.job_loop+0x1e if command == 4 else self.worker+0x102
        self.until(callback, stop)
        self.transfers[-1].update(job=job, command=command, reply=h[2], stop=stop)

    def configure(self, start):
        t, r = self.t, self.reg
        # Caller's mask 2 waits for job 9; the two subscribers have already
        # copied their W8 rows by this point.
        base = r.caller
        self.until(start, base+0x50)
        assert not self.owner.members(0x90)
        self.until(base+0x50, self.wait.parked)
        blocked = self.switch_out(2)
        self.iip_turn(self.job9, 4)
        head = self.receive(self.primary, r.workers[0], SCRATCH+0x5000)
        assert head[2:] == (0x42190802, r.request_base+0x2c, r.configuration)
        self.until(r.workers[0], r.os_send)
        self.until(r.os_send, t.cpu.reg_read(LR) & ~1)
        primary = t.cpu.context_save()
        peer = self.receive(self.peer, r.workers[1], SCRATCH+0x6000)
        assert peer[2] == 0x42190810
        self.until(r.workers[1], r.task_setup-0x19a)
        group = word(t, self.primary+0x14c)
        assert self.flags.bits(group) == 2
        t.cpu.context_restore(primary)
        self.until(t.cpu.reg_read(PC), head[1] & ~1)
        assert registers(t.cpu, R0, R1) == (head[2], head[4])
        self.until(head[1] & ~1, self.p.aux_loop+0x1e)
        assert not self.flags.bits(group)
        self.transfers[-1].update(peer_ack=(group, 2), primary_reply=head[2])
        self.restore(blocked, base+0x54)
        self.until(base+0x54, base+0x7e)
        assert self.flags.calls[-1][2][:3] == (self.group, 1, 0)
        assert t.cpu.reg_read(R0) == 1
        self.until(base+0x7e, self.route.helper_return)
        assert t.cpu.reg_read(R0) == 1
        last = t.cpu.reg_read(R5)
        self.until(self.route.helper_return, self.d.worker+0x1c)
        self.control.append(dict(immediate=1, helper=self.route.helper_return, result=1,
                                 last=last, id=word(t, last), threshold=word(t, self.ctl+0x4c),
                                 lane=wait_state(t, self.flags, self.waiting)))
        self.idle_task()

    def start_stream(self):
        t, r = self.t, self.reg
        before = self.flags.bits(self.admission['worker_group'])
        assert before == 0x5000 and t.unpack(self.ctl+1, 'B') == (1,)
        select_task(t, self.wait, CONTROLLER_TASK)
        pc = self.route.first_start
        self.call(self.d.worker, pc, self.d.worker_context)
        self.until(pc, self.wait.parked)
        saved = self.switch_out(0x20)
        self.iip_turn(self.job9, 1)
        self.restore(saved, pc+4)
        self.until(pc+4, pc+0x116)
        self.until(pc+0x116, self.wait.parked)
        saved = self.switch_out(0x50)
        self.iip_turn(self.aux.job, 1)
        assert wait_state(t, self.flags, saved[1])['state'] == 2
        head = self.receive(self.primary, r.workers[0], SCRATCH+0x5000)
        assert head[2] == 0x42190803
        callback = head[1] & ~1
        self.until(r.workers[0], callback)
        reply = t.cpu.reg_read(R0)
        assert reply == 0x42190804
        self.until(callback, r.task_setup-0xad6)
        self.transfers[-1].update(reply=reply, stop=r.task_setup-0xad6)
        self.restore(saved, pc+0x11a)
        self.until(pc+0x11a, self.d.worker+0x1c)
        self.control.append(dict(pending=before, state=t.unpack(self.ctl+1, 'B')[0], go=self.go))
        self.idle_task()

    def more(self, first, last):
        t, pool = self.t, self.pool_watch
        for n in range(first, last+1):
            self.call(self.admission['factory'], STOP, CFG, 0)
            f, g, a = frame_addresses(n)
            assert word(t, f) == word(t, a) == n and word(t, g) == a and word(t, a+12) == f
            ac, w8 = word(t, f+0xac), word(t, f+0x94)
            self.ledger.append(dict(n=n, identity=(f, g, a), owner=t.unpack(f+12, 'B')[0],
                                    member=word(t, a+0x6c), route=t.unpack(a+0x74, 'B')[0],
                                    frame_raw=word(t, f+0x68), ac=ac,
                                    descriptor=pool.describe(ac) if ac else None,
                                    w8=w8, w8_record=word(t, w8+4) if w8 else None,
                                    planes=t.unpack(w8+0x2c, '2I') if w8 else None,
                                    card=word(t, f+0xa8), queues=pool.snapshot()['queues'],
                                    prior=[i for i in range(12, n) if word(t, frame_addresses(i)[0]+0xac) == ac],
                                    pending=self.flags.bits(self.admission['worker_group'])))

    def scheduler(self):
        select_task(self.t, self.wait, SCHEDULER_TCB)
        if self.flags.bits(self.handle):
            self.call(self.loop, self.gs.scheduler_sleep, SCHEDULER, stack=SCHED_STACK)

    def progress(self):
        """FIFO through the old graphs; never start at the newly attached node."""
        t, k, gs = self.t, self.wait, self.gs
        frame, graph, arg = self.identity
        select_task(t, k, self.waiting['task'])
        t.cpu.context_restore(self.lane_context)
        t.advance(k.restore_wait, gs.complete)
        assert registers(t.cpu, R0, R1) == (0x1000000, graph)
        self.until(gs.complete, gs.receiver+0x20)
        turns = []
        batches = (NODES[:4], NODES[4:5], ((4, 2), (0, 2), (5, 2)), ((5, 3), (0, 3)))
        for n in range(1, 13):
            f, g, a = frame_addresses(n)
            self.scheduler()
            if n > 1:
                assert contents(t, self.s.ready)[0] == f
                self.call(self.cap.entry, SOURCE_GATE[self.build].send+2)
                assert contents(t, self.s.ready+32) == [f]
                for h, obj in zip(self.handles, self.tasks_ready):
                    if self.flags.bits(h):
                        self.call(self.d.worker, self.d.worker+0x1c, obj)
            turn = dict(n=n, graph=g, owner=t.unpack(f+12, 'B')[0], member=word(t, a+0x6c), tags=[])
            turns.append(turn)
            for batch in batches[2 if n == 1 else 0:]:
                for key in batch:
                    task, queue = self.workers[key]
                    lane, col = key
                    packet = word(t, MAIL+(queue-0x1000001)*0x24+0x14)
                    assert packet == g+0xec+lane*0x2c and word(t, packet+24) == g
                    assert word(t, packet-8) == a and word(t, a+12) == f
                    tc = WORK_BASE+0x100*(NODES.index(key)+2)
                    assert t.unpack(tc+0x2b, 'B')[0] in (0, 1)
                    t.put(tc+0x2b, 'B', 1)
                    select_task(t, k, tc)
                    if n == 12 and key == (1, 0):
                        self.call(gs.receiver, self.route.post, task, stack=WORK_BASE+0x4000)
                        command = t.unpack(t.cpu.reg_read(R1), '3I')
                        self.until(self.route.post, k.parked)
                        w = parked_wait(t, self.flags, self.port_group, 1, 1, task=tc)
                        return dict(turns=turns, key=key, queue=queue, packet=packet, task=task,
                                    command=command, post=self.route.post, wait=w,
                                    state=wait_state(t, self.flags, w), writes=self.mmio_port,
                                    table=(min(self.calibration), max(self.calibration), len(self.calibration)),
                                    lanes=states(t, g), peers=self.groups)
                    self.call(gs.receiver, gs.complete, task, stack=WORK_BASE+0x4000)
                    tag, actual = registers(t.cpu, R0, R1)
                    assert actual == g and tag == (lane << 28 | col << 24)
                    turn['tags'].append(tag)
                    self.until(gs.complete, gs.receiver+0x20)
                self.scheduler()
            assert states(t, g) == [3]*11 and not word(t, a+0x6c)
            turn.update(after=t.unpack(f+12, 'B')[0], member_after=word(t, a+0x6c))
            if self.flags.bits(self.admission['worker_group']):
                self.call(self.d.worker, self.d.worker+0x1c, self.d.worker_context)
        raise AssertionError('missing channel wait')

    def balance(self):
        t = self.t
        q = GRAPH_QUEUE[self.build].header
        frames = []
        for n in range(1, self.last_factory+1):
            f, g, a = frame_addresses(n)
            frames.append((f, g, a, t.unpack(f+12, 'B')[0], word(t, a+0x6c),
                           word(t, f+0xac), word(t, f+0x94), word(t, f+0xa8)))
        return dict(frames=frames, pending=contents(t, q), active=contents(t, q+64),
                    sources=[contents(t, h) for h in self.headers],
                    w8=[self.owner.members(h) for h in (0x10, 0x50, 0x70, 0x90)],
                    ac_data_access=self.backing_access, iip_writes=len(self.mmio), model_io=len(self.dev.io))


def _numbers(value):
    """Undo the repository's presentation of runtime addresses as hex."""
    if isinstance(value, dict):
        return {key: _numbers(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_numbers(item) for item in value]
    return int(value, 16) if isinstance(value, str) and value.startswith('0x') else value


def _prefix(run, variant):
    selection, c, ctrl = run['selection'], run['companion'], run['ctrl']
    built = ctrl['builder']
    initialized = variant != 'omit'
    assert selection['inputs'] == [1, 0, 1, 0]
    assert selection['profile'] == (2 if variant == 'profile2' else 4)
    assert selection['row19'] == [32, 0x36000, 0xd800, 0, 0x8af14400, 0x700]
    assert selection['rows1f'][0] == 0 and 0x1f in selection['boot']
    if variant == 'profile2':
        assert not selection['rows1f'][1] and not selection['registry1f']
        assert selection['auxiliary'] == [0, 0] and not run['base'] and run['enabled'] == 1
    else:
        assert selection['row1f'][4] == selection['registry1f'] == 0xf0fca800
        assert len(set(selection['auxiliary'])) == 2 and all(selection['auxiliary'])
    assert [i['resumed'] for i in run['lane']['polls']] == [3, 4]
    assert run['lane']['notify'][1:3] == [0x041b0080, frame_addresses(1)[2]]
    raw = run['raw']
    assert len(raw) == 7 and len({row['base'] for row in raw}) == 4
    for i, item in enumerate(raw):
        assert item['identity'] == list(frame_addresses(i+1)) and item['arg74'] == 1
        for key in ('descriptor', 'record', 'base', 'index'):
            assert item[key] == raw[i % 4][key]
    assert ctrl['shift'] == 3 and ctrl['threshold'] == 12
    assert ctrl['remaining'] == [item['descriptor'] for item in raw[3:]]
    assert [item['owner1'] for item in raw][0::6] == [7, 3]
    assert run['end']['owner'] == 3 and run['end']['member'] == 4
    assert run['end']['fields'] == [0, 0] and not run['end']['model_io']

    def hits(name):
        return [v for v in c['events'] if v['op'] == name]

    before = built['before']
    q = before['queues']
    ids = q['rotation']
    assert len(set(ids)) == len(ids) == 4 and q['staged'] == ids and not q['history']
    assert q['pending'] == (ids if initialized else [])
    assert before['kinds'] == int(initialized)
    assert set(before['reserved_nodes'].values()) == {8 if initialized else 0}
    assert [v['regs'] for v in hits('constructor')] == ([[before['pool'], 1, 8]] if initialized else [])
    assert hits('register')[0]['storage_entry'] == [0x8af14400, 0x36000, 0xd800, 4]
    assert [v['regs'] for v in hits('backing')] == [[CFG, i, p] for i, p in enumerate(ids)]
    assert hits('type8')[0]['regs'][:2] == [frame_addresses(1)[0], 4]
    assert hits('empty')[0]['regs'][0] == int(not initialized)
    assert [e['regs'][0] for e in hits('count')] == ([4] if initialized else [])
    assert built['result'] == int(initialized) and not built['after']['pending']
    assert built['raw'] == (ctrl['remaining'] if initialized else [0]*4)
    copies = hits('copy')
    assert built['copies_checked'] == len(copies) == (8 if initialized else 4)
    assert len({d['allocation'] for d in before['descriptors']}) == 4
    for i, e in enumerate(copies):
        idx = i % 4
        d = e['source']
        assert d['address'] == ids[idx] and d['index'] == idx
        assert d['span'] == [0x8af14400 + 0xd800*idx, 0xd800]
        assert e['words'][1:5] == [d['allocation'], idx, d['span'][0], 0]
        dest = hits('type8')[0]['regs'][2]+0x1c4 if i < 4 else built['request']+0x18
        assert e['destination'] == dest+32*idx
        assert e['words'] == copies[idx]['words']
    if initialized:
        assert built['aux'] == selection['auxiliary']*2
        assert len(built['w8']) == 4 and built['w8_pending'] == built['w8']
    else:
        assert not any(built['raw']) and not built['w8']
    if variant != 'normal':
        assert not hits('attach') and not hits('assignment')
    return ids


def validate_companion(record):
    case = _numbers(record)
    assert case['run'] == case['assignment'] == 'PASS'
    assert case['image_completion'] == case['avc_submit'] == case['second_clip'] == 'BLOCKED'
    assert case['bit10'] == 'OPEN' and case['bench']['generation'] is None
    assert case['bench']['device_response'] is case['bench']['pixels'] is None
    r, route = case['normal'], ROUTES[case['build']]
    for name in ('profile2', 'omit'):
        _prefix(case[name], name)
        assert [x[3] for x in case[name]['gate']] == [1]*7
    assert case['profile2']['boundary'] == route.read_aux
    assert case['omit']['selection'] == r['selection']
    ids = _prefix(r, 'normal')
    assert not set(ids).intersection(r['ctrl']['remaining'] + r['ctrl']['builder']['w8'])
    hold = case['delay']
    before, after = hold['before'], hold['after']
    assert before['queues']['pending'] == ids[:3] and before['queues']['staged'] == ids
    assert before['lane']['state'] == 2 and not before['sends'] and not before['builder']
    assert hold['item'] == ids[3]
    assert after == dict(before, queues=dict(before['queues'], pending=ids), count=before['count']+1)
    events = r['companion']['events']
    append = events[before['count']]
    assert (append['op'], append['queue'], append['descriptor']) == ('append', 'pending', ids[3])
    assert append['return_pc'] == hold['site']+4
    early = case['early']
    assert early['before'] == before and early['raw'] == r['ctrl']['remaining']
    assert [e['op'] for e in early['predicate']] == ['builder', 'empty', 'count']
    start, empty, count = early['predicate']
    assert start['regs'] == [frame_addresses(1)[0], 4, r['ctrl']['builder']['request']+4]
    assert not empty['regs'][0] and count['regs'][0] == 3 < count['needed'] == 4
    assert count['pending'] == ids[:3] and not early['result']
    assert [e['descriptor'] for e in events if e['op'] == 'pop' and e['queue'] == 'pending'] == ids
    assert [e['descriptor'] for e in events if e['op'] == 'pop' and e['queue'] == 'staged'] == ids+ids[:3]
    assert [e['descriptor'] for e in events if e['op'] == 'append' and e['queue'] == 'pending'] == ids+ids[:3]
    assert not [e for e in events if e['op'] in ('clear', 'single_read')]
    assert [e['regs'][0] for e in events if e['op'] == 'assignment'] == [
        frame_addresses(i)[0] for i in range(12, 19)]
    assert [x[-1] for x in r['changes']] == [1, 6, 8, 9, 12, 0, 2]
    assert [x[0] for x in r['routes']] == [route.normal]*12+[route.switch]+[route.running]*6
    for i, row in enumerate(r['routes'][:12]+r['routes'][13:], 1):
        frame, _, arg = frame_addresses(i)
        assert row[1:] == [arg, frame, [1 if i <= 12 else 2, 6], 12 if 8 <= i <= 12 else 0, i]
    assert r['routes'][11][3:] == [[1, 6], 12, 12] and r['routes'][12][1:3] == r['routes'][11][1:3]
    assert [row[1:] for row in r['gate']] == [
        [frame_addresses(i)[2], frame_addresses(i)[0], int(i < 12)] for i in range(1, 19)]
    controls = r['control']
    assert [x['wait'] for x in controls if 'wait' in x] == [2, 0x20, 0x50]
    for x in controls:
        if 'wait' in x:
            assert x['before']['state'] == 2 and x['awake']['state'] == x['result'] == 1
            assert not x['awake']['result'] and x['awake']['bits'] & x['wait'] == x['wait']
    assert controls[1]['result'] == 1 and controls[1]['id'] == 7 < controls[1]['threshold'] == 12
    assert controls[1]['last'] == frame_addresses(7)[2]
    assert controls[1]['lane']['bits'] == 0x10000000 and controls[1]['lane']['state'] == 1
    assert controls[-1]['state'] == 2 and controls[-1]['pending'] == 0x5000
    assert [e[1] for e in controls[-1]['go']] == [1]
    assert [v for h, v in r['events'] if h == r['lane']['group']] == [
        4, 2, 1, 0x10000000, 0x20, 0x40, 0x10, 0x20000000]
    assert [e['header'][2] for e in r['messages']] == [
        0x42193081, 0x42190802, 0x42190810, 0x42193083, 0x42193083, 0x42190803]
    assert r['messages'][-1]['reply'] == 0x42190804
    assert r['messages'][1]['header'][4] == r['ctrl']['builder']['request']
    assert r['messages'][0]['job'] == r['messages'][3]['job'] != r['ctrl']['aux']['job']
    assert r['messages'][4]['job'] == r['ctrl']['aux']['job']

    rows, tail = r['assignments'][4:], r['final']
    defer = case['defer']
    assert defer['state'] == 1 and not defer['threshold']
    assert defer['route'] == [route.normal, *r['routes'][13][1:3], [1, 6], 0, 13]
    missed = defer['f13']
    assert missed['identity'] == rows[1]['identity'] and missed['route'] == 1
    assert missed['pending'] == 0x5000 and missed['queues'] == rows[0]['queues']
    assert not (missed['ac'] or missed['w8'] or missed['card'])
    assert len(r['assignments']) == 11 and [x['route'] for x in r['assignments']] == [1]*4+[0]*7
    assert not any(x[k] for x in r['assignments'][:4] for k in ('ac', 'w8', 'card'))
    assert [x['ac'] for x in rows] == ids+ids[:3]
    assert [x['prior'] for x in rows] == [[], [], [], [], [12], [13], [14]]
    assert [(e['frame'], e['before'], e['after']) for e in events if e['op'] == 'attach'] == [
        (row['identity'][0], 0, row['ac']) for row in rows]
    assert [x['w8'] for x in rows[:4]] == r['ctrl']['builder']['w8']
    for key in ('w8', 'w8_record', 'card'):
        assert len({x[key] for x in rows if x[key]}) == 7
    for i, row in enumerate(rows):
        assert row['identity'] == list(frame_addresses(i+12))
        assert row['descriptor'] == rows[i % 4]['descriptor']
        y = 0xedb82c00+(i % 2)*0x1a23e00
        assert row['planes'] == [y, y+0x22c2c0]
        assert row['queues']['staged'] == ids[i+1:]
        assert row['queues']['history'] == row['queues']['pending'] == ids[:max(0, i-3)]
        assert tail['frames'][11+i][5:] == [row['ac'], row['w8'], row['card']]
    assert [x[1] for x in r['markers'][:7]] == [x['w8'] for x in rows]
    assert [x[2] for x in r['markers'][7:]] == [frame_addresses(i)[1] for i in range(1, 12)]
    assert [x[0] for x in r['accesses']] == [i for i in (16, 17, 18) for _ in range(7)]
    assert all(x[3] == ids[x[0]-16] for x in r['accesses'])
    assert not tail['ac_data_access'] and not tail['model_io'] and tail['iip_writes'] == 264
    frames = [frame_addresses(i)[0] for i in range(1, 19)]
    assert tail['sources'] == [frames[17:], frames[12:17], [], frames[:12]]
    assert not any(any(v[5:]) for v in tail['frames'][:11])
    assert tail['active'] == [frame_addresses(i)[1] for i in range(12, 15)]
    assert tail['pending'] == [frame_addresses(i)[1] for i in range(15, 19)]
    assert [v[3] for v in tail['frames']] == [1]*11+[3]*5+[7, 3]
    assert [v[4] for v in tail['frames']] == [0]*11+[4]*3+[1]*4
    diagnostic, c = case['isolated'], r['companion']
    assert diagnostic['remaining'] == [[0]*i+(ids+ids[:3])[i:] for i in range(1, 8)]
    state = c['state']
    assert state['queues']['rotation'] == ids[3:]+ids[:3]
    assert diagnostic['after'] == dict(state, queues=dict(state['queues'], history=[], pending=[]))
    graph = r['graph']
    assert graph['key'] == [1, 0] and graph['post'] == route.post
    assert graph['packet'] == frame_addresses(12)[1]+0xec+0x2c
    assert [v['graph'] for v in graph['turns']] == [frame_addresses(i)[1] for i in range(1, 13)]
    assert not any(v['member_after'] for v in graph['turns'][:-1])
    assert len(graph['turns']) == 12 and graph['turns'][-1]['tags'] == [0]
    assert [(v['owner'], v['after']) for v in graph['turns'][:-1]] == [(3, 1)]*11
    assert graph['command'][:2] == [2, 0] and graph['command'][2]
    assert [x[1:] for x in graph['writes']] == [
        [0x24061100+offset, 4, value] for offset, value in
        ((0, 1), (4, 3), (16, 4), (64, 0), (68, graph['command'][2]), (8, 1))]
    wait, state = graph['wait'], graph['state']
    assert (wait['mask'], wait['mode'], wait['timeout']) == (1, 1, 0xffffffff)
    assert state['state'] == 2 and not state['bits'] and state['head'] == wait['task']
