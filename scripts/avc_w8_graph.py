"""Continue the actual mode-6 lane 0 and 5 workers after the #27 cut points."""

from unicorn import UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_R6 as R6

from avc_producer_stream import Producer
from avc_w8_lifetime import (bind_capture_callback, enroll_capture_graph,
                            prepare_capture_graph_queue)
from avc_w8_refill import Stream
from avc_w8_status import ROUTES, STATUS
from check_pool_origin import contents
from trace_card_avc import GRAPH_COMMAND, PARAMETER, SCHEDULER, SCHEDULER_TCB, SERIES
from trace_card_wait import enter, select_task
from trace_iip_completion import parked_wait
from trace_mipu_wait import (PC, R0, R1, R2, R4, R8, RAM, SET, STOP, code_hooks,
                             ensure_page, registers, return_from_service, word)

# Graph init, end of per-lane loop, post-submit BLX, all-lane retry call,
# terminal graph callback installed by the mode selector.
SITES = {
    'C1.62': (0x10245672, 0x102456ec, 0x1026b106, 0x10245340, 0x103d24be),
    'C1.70': (0x102457ae, 0x10245828, 0x1026b242, 0x1024547c, 0x103d32ee),
}
MAIL = RAM + 0x3f000
SCHED_STACK = SCHEDULER + 0xf00
WORK_BASE = 0x31100000


class FirstWait(Exception):
    """Detached control starts with the graph's first column, not node 2."""


def states(t, graph):
    return [t.unpack(graph + 0x8c + 8*i, 'B')[0] for i in range(11)]


class Graph(Producer):
    initial_mailboxes = 4

    def bind(self):
        super().bind()
        t, g = self.t, self.gs
        self.sites = SITES[self.build]
        self.bindings = bind_capture_callback(t, self.build)
        self.submits, self.completed, self.queued = [], [], {0: [], 5: []}
        self.visits = []
        self.tasks = {}
        self.initial = self.case in ('column0', 'uninitialized')
        t.cpu.mem_map(WORK_BASE, 0x6000)
        self.capture = prepare_capture_graph_queue(t, self.build, WORK_BASE+0x5000)
        for lane in (0, 5):
            t.put(WORK_BASE+lane*0x100+0x2b, 'B', 1)
        setup, register, create, self.loop = g.register_scheduler
        t.put(SCHEDULER_TCB+0x2b, 'B', 1)
        for offset in (0x2c, 0x2c+5*12, 0x1b8):
            t.run(g.list_init, SCHEDULER+offset)
        t.run(setup, stop=register, regs=((R4, SCHEDULER), (R6, 0x077ff7ff), (R8, PARAMETER)))
        t.advance(register, create, thumb=True)
        assert registers(t.cpu, R0, R1, R2) == (SCHEDULER, self.loop | 1, PARAMETER)
        self.handle = word(t, SCHEDULER+0x20)
        assert not self.flags.bits(self.handle)
        # Native mailbox bootstrap, like trace_card_avc.prepare_terminal_worker.
        # The two next nodes have different tasks; do not post their packets by hand.
        table = word(t, word(t, word(t, 0x10100024)+0x3c)+0x1bc)
        for selector in (0x80320100, 0x80340200, 0x80350300):
            self.flags.services[selector] = word(t, table + 4*((selector >> 16)-0x10000))
        site = SERIES[self.build].mailbox_free_init
        field = self.wait.pool_state+0x28
        assert t.unpack(field, '2I') == (0, 0)
        ensure_page(t, MAIL)
        t.put(self.wait.names+0x1c, 'I', RAM+0x2c00)
        t.put(field, '2I', self.initial_mailboxes if self.initial else 2, MAIL)
        t.cpu.reg_write(R0, MAIL)
        t.cpu.reg_write(R4, field)
        t.advance(site, site+0x50)
        s = SERIES[self.build]
        field = self.reg.handler_context + 0x40
        assert t.unpack(field, '2I') == (0, 0)
        t.run(s.last_flag_create-0x36, stop=s.last_flag_create-0x22)
        self.groups = t.unpack(field, '2I')
        assert len(set(self.groups)) == 2 and all(self.groups)
        self.first_call = len(self.flags.calls)

    def acquire(self, n):
        super().acquire(n)
        t, g = self.t, self.gs
        frame, graph, arg = self.frames[-1][:3]
        tab = word(t, graph+4)
        assert word(t, graph+0x2c8) == self.sites[-1] | 1
        assert word(t, arg+8) == SCHEDULER
        with self.src['owner'].services():
            enroll_capture_graph(t, self.build, frame, graph, arg)
        if n == 1:
            for lane in (range(4) if self.initial else (0, 5)):
                column = 0 if self.initial else 3
                node = word(t, tab+4*(15*lane+column))
                task = word(t, node+4)
                ensure_page(t, task)
                t.run(g.worker+0x3c, task, PARAMETER, stop=g.worker_constructor+0x1e)
                queue, worker = t.unpack(task+0x20, '2I')
                assert worker == g.worker | 1 and queue == 0x1000001+len(self.tasks)
                self.tasks[lane] = (task, queue)
        if self.initial:
            self.first_column(graph)
        # Use the caller's own lane presence scan, not 11 synthetic done flags.
        t.run(self.sites[0], graph, stop=self.sites[1])
        assert states(t, graph) == [0]*6 + [3]*5

    def first_column(self, graph):
        """Earlier entry control. Do not splice a wake or timeout into the movie."""
        t, g = self.t, self.gs
        field = self.reg.handler_context + 0x40
        for lane in (1, 2, 3):
            t.run(g.list_init, SCHEDULER+0xb0+lane*12)
        init = 0x102e8f94 if self.build == 'C1.70' else 0x102e8c88
        pool = word(t, init + 0x264)
        ensure_page(t, pool)
        if self.case == 'column0':
            with code_hooks(t, {t.s.copy - 0x88: return_from_service}):
                enter(t, init, init+0x60, WORK_BASE+0x4000, ())
        credits = t.unpack(pool+0x40, '15I')
        assert credits == ((0,) if self.case == 'uninitialized' else (0xffffffff,))*15
        t.run(self.sites[0], graph)
        assert self.flags.bits(self.handle) == 1
        select_task(t, self.wait, SCHEDULER_TCB)
        enter(t, self.loop, g.scheduler_sleep, SCHED_STACK, (SCHEDULER,))
        result = dict(credit_init=init, pool=pool, credits=credits, pending=self.flags.bits(self.handle),
                      after=t.unpack(pool+0x40, '15I'), states=states(t, graph))
        if self.case == 'uninitialized':
            assert result['pending'] == 1 and result['states'] == [0]*6 + [3]*5
            assert word(t, SCHEDULER+0x2c) == graph+8
            raise FirstWait(result)
        assert result['pending'] == 0 and result['states'] == [1]*4 + [0]*2 + [3]*5
        for lane in self.tasks:
            self.queued[lane] = [graph+0xec+lane*0x2c]
            self.verify_queue(lane)
        waits = []
        idle = t.cpu.context_save()
        for lane in (0, 1):
            task, _ = self.tasks[lane]
            context = WORK_BASE + 0x100*lane
            t.put(context+0x2b, 'B', 1)
            select_task(t, self.wait, context)
            enter(t, g.receiver, self.wait.parked, WORK_BASE+0x2000+lane*0x1000, (task,))
            handle = word(t, field+4*lane)
            assert handle and not self.flags.bits(handle)
            node = word(t, word(t, graph+4)+60*lane)
            op = word(t, word(t, node+0x14)+8) & ~1
            wait = parked_wait(t, self.flags, handle, 2, 0, task=context, timeout=1000)
            waits.append(dict(wait, field=field+4*lane, operation=op, lane=lane))
            t.on_irq_stack(self.wait.unlock, self.wait.lock, thumb=False)
            t.cpu.context_restore(idle)
        raise FirstWait(dict(result, waits=waits))

    def submit(self, n, trigger):
        result = super().submit(n, trigger)
        t, g = self.t, self.gs
        frame, graph, arg = self.frames[n-1][:3]
        start, call = t.s.event_a8+0x56, self.sites[2]
        assert t.cpu.reg_read(PC) == start
        t.advance(start, call, thumb=True)
        message, receiver, dest = registers(t.cpu, R0, R1, R2)
        assert (message, receiver, dest) == (0x041b0080, frame, self.bindings['submit']['target'])
        forward = self.bindings['submit_forward']['target'] & ~1
        t.advance(call, forward, thumb=True)
        assert registers(t.cpu, R0, R1) == (message, frame)
        t.advance(forward, g.complete, thumb=True)
        self.submits.append((message, frame, word(t, frame+0x94)))
        self.finish(n, 5)
        return result

    def finish(self, n, lane):
        t, cpu, g = self.t, self.t.cpu, self.gs
        frame, graph, arg = self.frames[n-1][:3]
        tag = (lane << 28) | 2 << 24
        assert registers(cpu, PC, R0, R1) == (g.complete, tag, graph)
        assert not self.flags.bits(self.handle)
        t.advance(g.complete, STOP, thumb=True)
        assert self.flags.bits(self.handle) == (1 << lane)
        assert word(t, graph+0x90+lane*8) == 3
        old = word(t, self.wait.current)
        select_task(t, self.wait, SCHEDULER_TCB)
        enter(t, self.loop, g.scheduler_sleep, SCHED_STACK, (SCHEDULER,))
        assert not self.flags.bits(self.handle)
        packet = graph+0xec+lane*0x2c
        task, _ = self.tasks[lane]
        assert t.unpack(packet+8, '5I') == (packet, g.complete|1, GRAPH_COMMAND, packet-8, graph)
        self.queued[lane].append(packet)
        self.verify_queue(lane)
        select_task(t, self.wait, old)
        if lane == 5 or n == 1:
            # Keep the first lane-0 receiver at its real sleep call. Do not
            # re-enter it to process the remaining queued graph packets.
            select_task(t, self.wait, WORK_BASE+lane*0x100)
            enter(t, g.receiver, g.complete, WORK_BASE+(0x2000 if lane == 0 else 0x3000), (task,))
            assert registers(cpu, R0, R1) == (tag+0x1000000, graph)
            assert self.queued[lane].pop(0) == packet
            self.verify_queue(lane)
            stop = self.sites[3] if lane == 0 else g.receiver+0x20
            if lane == 0:
                self.comparisons = []

                def compare(cpu, pc, width, unused):
                    self.comparisons.append(registers(cpu, R0, R1))

                with code_hooks(t, {stop-0xe: compare}):
                    t.advance(g.complete, stop, thumb=True)
                assert self.comparisons == [(0, 3), (1, 0)]
            else:
                t.advance(g.complete, stop, thumb=True)
            assert states(t, graph)[lane] == 3
            if lane == 0:
                assert cpu.reg_read(R0) == 10
                self.blocked = states(t, graph)
                assert self.blocked == [3] + [0]*4 + [3]*6
                assert word(t, SCHEDULER+0x1b8) == graph+8
                self.parked = cpu.context_save()
            self.completed.append((lane, n))
            select_task(t, self.wait, old)

    def balance(self):
        t = self.t
        for lane in (0, 5):
            self.verify_queue(lane)
        assert self.queued[0] == [graph+0xec for _, graph, *_ in self.frames[1:]]
        assert not self.queued[5] and not self.visits
        graphs = contents(t, self.capture['header'])
        assert graphs == [graph for _, graph, *_ in self.frames]
        assert len(graphs) == 120 and states(t, graphs[0]) == self.blocked
        assert all(states(t, g) == [1] + [0]*4 + [3]*6 for g in graphs[1:])
        assert word(t, SCHEDULER+0x1b8) == graphs[0]+8
        assert all(word(t, arg+0x6c) == 1 for _, _, arg, *_ in self.frames)
        assert self.completed == [(5, 1), (0, 1)] + [(5, i) for i in range(2, 121)]
        owner = self.src['owner']
        dynamic = sum(size == 12 for size in owner.allocations.values())
        assert dynamic == len(graphs)-self.capture['capacity']
        posts = [(pc, args[:2]) for pc, op, args, _ in self.flags.calls[self.first_call:]
                 if op == SET and args[0] in self.groups]
        assert not posts and not any(self.flags.bits(group) for group in self.groups)
        return dict(comparisons=self.comparisons, column0_groups=self.groups, column0_sets=posts,
                    first=self.blocked, later=states(t, graphs[-1]), lane0_mail=len(self.queued[0]),
                    lane5_mail=len(self.queued[5]), lane5_finished=len(self.submits),
                    sleep_call=self.sites[3], sleep_argument=self.parked.reg_read(R0),
                    graph_callback=self.sites[-1], callback_visits=len(self.visits),
                    capture=self.capture, pending=len(graphs), heap_nodes=dynamic,
                    first_graph=graphs[0], last_graph=graphs[-1])

    def verify_queue(self, lane):
        _, queue = self.tasks[lane]
        address = MAIL + (queue-0x1000001)*0x24
        assert word(self.t, address+8) == queue
        check_chain(word(self.t, address+0x14), self.queued[lane], lambda ptr: word(self.t, ptr))


def check_chain(cursor, expected, next_pointer):
    """Match the whole mailbox by identity; a count cannot detect replay."""
    if len(set(expected)) != len(expected):
        raise ValueError('repeated packet in expected queue')
    for packet in expected:
        if not cursor or cursor != packet:
            raise ValueError(f'expected packet {packet:#x}, found {cursor:#x}')
        cursor = next_pointer(cursor)
    if cursor:
        raise ValueError(f'unexpected tail or cycle at {cursor:#x}')


class Coordinator(Stream):
    """Observe the device's real cursor around each transfer, not n modulo four."""

    def __init__(self, r):
        super().__init__(r)
        self.samples = []

    def step(self, n):
        self.start_pos = divmod(self.lib.bank_position(), 256)
        super().step(n)

    def deliver_irq(self, status):
        t = self.t
        route = ROUTES[self.r.build]
        before = self.lib.w8_read(0x24)
        end = divmod(self.lib.bank_position(), 256)
        observed = []

        def capture(cpu, access, addr, size, value, unused):
            observed.append((cpu.reg_read(PC), size, word(t, addr)))

        hook = t.cpu.hook_add(UC_HOOK_MEM_READ, capture, begin=STATUS[0], end=STATUS[0]+3)
        try:
            super().deliver_irq(status)
        finally:
            t.cpu.hook_del(hook)
        assert observed == [(route.read, 4, status)]
        assert self.writes[-1] == (route.acknowledge[0], 0x24, status)
        assert not self.lib.w8_read(0x24)
        if not before:  # Redelivery control: no device transfer.
            assert self.r.case == 'redelivery' and self.start_pos == end and not self.io
        else:
            assert before == status and self.io
            bank, cursor = self.start_pos
            assert end == ((1-bank, 0) if cursor == 3 else (bank, cursor+1))
            assert self.ordinals[-1][1] == bank
        self.samples.append((*self.start_pos, *end, before, status))

    def run_worker(self, n):
        super().run_worker(n)
        self.r.finish(n, 0)
