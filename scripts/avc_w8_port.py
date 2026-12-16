"""One uninterrupted mode-6 guest. Vary only the IPCU timer / IRQ schedule or table."""

from contextlib import contextmanager
from copy import deepcopy

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ

from avc_producer_stream import frame_addresses
from avc_w8_graph import MAIL, WORK_BASE, states
from avc_w8_irq import Interrupts
from avc_w8_payload import Payload
from avc_w8_prepared import Prepared, ROUTES
from avc_w8_wake import SOURCE_GATE
from check_pool_origin import contents
from check_w8_admission import Boundary, NODES
from trace_card_wait import select_task
from trace_iip_completion import parked_wait, wait_state
from trace_mipu_wait import CLEAR, PC, R0, R1, SET, SP, TIMEOUT, WAIT, code_hooks, registers, word

REPLY = 0xc1808d24
FRAME, GRAPH, ARG = frame_addresses(12)
NEXT_WAIT = {'C1.62': 0x10269372, 'C1.70': 0x102694ae}
REPLY_WORD = {'C1.62': 0xc1d3f064, 'C1.70': 0xc1d41ae4}
FOLLOW = {'C1.62': (0x10263bcc, 0x102b8256, 0xc1864844, 0xc1864360),
          'C1.70': (0x10263d08, 0x102b860a, 0xc1864cbc, 0xc18647d8)}
PLANE_START, PLANE_SPAN = 0xedb82c00, 0x1a23e00


class Port(Prepared):
    second_ack_only = False

    def init_port(self):
        self.irq.init()

    def init_device(self):
        # Include the 0x14-byte RX clone after the point at which the
        # assignment-only probe stops. Without it the RX unit is still 0.
        t, d = self.t, self.route.device
        clone = self.irq.b.callbacks-0x78
        self.call(d)
        before = t.unpack(clone, '5I')
        self.call(d+0x9c)
        tx = word(t, 0xc1806eb0)
        after = t.unpack(clone, '5I')
        assert not any(before) and after == t.unpack(tx, '5I')
        assert after[0] == 0x154 and after[1] & 255 == 1 and after[3] == d+0x23
        self.irq.init_record.update(tx=tx, rx=clone, copy=d+0xda, cloned=after)

        # The older image initializer ends at POP (before the last tail
        # branch). Is registration alone sufficient for lane 3?
        if self.variant_port == 'bind':
            self.call(self.aux.register_image[1]+4)

    def inspect(self, variant):
        self.irq = Interrupts(self)
        self.variant_port = variant
        self.route = ROUTES[self.build]
        self.steps, self.fields, self.data, self.effects = [], [], [], []
        self.stage = 'boot'
        self.subject = 12
        marked = {'inside': True, 'outside': 'outside'}.get(variant, False)
        callback, setter, _, _ = FOLLOW[self.build]
        self.hits, self.counter = [], []
        self.command_start = None

        def observe(cpu, pc, width, unused):
            self.hits.append((pc, cpu.reg_read(R0)))

        with self.irq.attached(self.peer_device), Payload(self, marked=marked) as self.payload, \
                self.observe(), code_hooks(self.t, {callback: observe, setter: observe}):
            return super().inspect('normal')

    @contextmanager
    def observe(self):
        t, s = self.t, self.payload.s
        status = s.envelope+20
        reply = REPLY_WORD[self.build]
        count = FOLLOW[self.build][3]+0xac
        watched = {FRAME+i for i in (0xc, 0x68, 0x94, 0xa8, 0xac, 0x130)}
        watched.update((ARG+4, ARG+0x6c, ARG+0x74))
        slots = {reply, status, s.envelope}
        hooks = []

        def access(cpu, kind, addr, width, value, unused):
            read = kind == UC_MEM_READ
            pc = cpu.reg_read(PC)
            if addr == count:
                if not read:
                    self.counter.append((pc, value))
            elif addr >= PLANE_START or 0x8af14400 <= addr < 0x8af4a400:
                self.data.append((self.stage, pc, 'R' if read else 'W', addr, width))
            elif addr in slots or addr in watched:
                v = int.from_bytes(cpu.mem_read(addr, width), 'little') if read else value
                target = self.effects if addr in slots else self.fields
                target.append((self.stage, pc, 'R' if read else 'W', addr, width, v))

        try:
            for lo, hi in ((0x8af14400, 0x8af4a400), (PLANE_START, PLANE_START+2*PLANE_SPAN),
                           (FRAME, FRAME+0x2c0), (ARG, ARG+0x78), (reply, reply+4),
                           (s.envelope, status+4), (count, count+4)):
                hooks.append(t.cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, access,
                                            begin=lo, end=hi-1))
            yield
        finally:
            for hook in hooks:
                t.cpu.hook_del(hook)

    def references(self):
        t = self.t
        refs = []
        for row in self.ledger[4:]:
            f, g, a = row['identity']
            ac, w8 = word(t, f+0xac), word(t, f+0x94)
            record = row['w8_record']
            refs.append(dict(n=row['n'], identity=(f, g, a), owner=t.unpack(f+12, 'B')[0],
                             member=word(t, a+0x6c), route=t.unpack(a+0x74, 'B')[0],
                             skip=word(t, a+4), raw68=word(t, f+0x68), mirror130=word(t, f+0x130),
                             card_a8=word(t, f+0xa8), ac=ac, w8=w8))
            if w8:
                assert ac == row['ac'] and w8 == row['w8'] and word(t, w8+4) == record
                assert self.pool_watch.describe(ac) == row['descriptor']
                assert t.unpack(record, '2I') == (row['planes'][0], PLANE_SPAN)
                assert t.unpack(w8+0x2c, '2I') == row['planes']
        balance = self.balance()
        return dict(refs=refs, ac=self.pool_watch.snapshot()['queues'],
                    **{k: v for k, v in balance.items() if k != 'frames'})

    def mark(self, label, **extra):
        # Record the observer's phase, not an alleged firmware generation.
        t, p = self.t, self.peer_device
        self.stage = label
        f, graph, arg = frame_addresses(self.subject)
        self.steps.append(dict(stage=label, frame=f, ns=p.now, irq=p.irq, mmio=len(self.irq.ops),
                               bits=(self.flags.bits(self.port_group), self.flags.bits(self.reply_group)),
                               lanes=states(t, graph)[:4], owner=t.unpack(f+12, 'B')[0],
                               member=word(t, arg+0x6c), skip=word(t, arg+4), **extra))

    def fire(self, ack_only=False):
        peer = self.peer_device
        assert peer.deadline == 50000 * (self.subject - 11)
        peer.fire(ack_only=ack_only)
        # Read-only model observations; not guest reads.
        self.mark('timer', ack_only=ack_only, mbadr=(peer.read(0x80), peer.read(0x84)),
                  ack=peer.read(0x138), dest7=peer.read(0x498), mbstat=peer.read(0x900))

    def interrupt(self, line, label):
        self.stage = label
        edge = self.irq.deliver(line)
        self.mark(label, edge=len(self.irq.edges)-1, intid=edge['intid'])

    def until(self, start, stop):
        # Early control: interrupt immediately AFTER the real SEND helper
        # returns, before either wait. Neither return value is supplied.
        if start == self.route.post and stop == self.wait.parked and self.command_start is None:
            self.command_start = len(self.flags.calls)
        if self.variant_port == 'early' and start == self.route.post and stop == self.wait.parked:
            t, p, s = self.t, self.route.post, self.payload.s
            super().until(start, p+0x3e)
            self.reply_group = word(t, REPLY)
            self.mark('before_wait', pc=p+0x3e)
            self.fire()
            self.interrupt(1, 'rx12')
            self.interrupt(0, 'ack12')
            super().until(p+0x3e, p+0x4a)
            self.mark('inner', result=t.cpu.reg_read(R0))
            super().until(p+0x4a, s.sender+0x4c)
            self.finish_sender()
            self.stop()
        super().until(start, stop)

    def stop(self, **extra):
        assert self.command_start is not None
        services = [(op, args[:3] if op == WAIT else args[:2], limit)
                    for _, op, args, limit in self.flags.calls[self.command_start:]
                    if op in (WAIT, CLEAR, SET) and args[0] in (self.port_group, self.reply_group)]
        raise Boundary(dict(services=services, boot=self.irq.init_record, request=self.payload.report(), steps=self.steps,
                            operations=self.irq.ops, edges=self.irq.edges, effects=self.effects,
                            data=self.data, device_io=len(self.dev.io), **extra))

    def park(self, task, handle, mask=1, timeout=0xffffffff):
        t, k = self.t, self.wait
        wait = parked_wait(t, self.flags, handle, mask, 1, task=task, timeout=timeout)
        state = wait_state(t, self.flags, wait)
        saved = t.cpu.context_save()
        t.on_irq_stack(k.unlock, k.lock, thumb=False)
        self.idle_task()
        return wait, state, saved

    def expire(self, wait):
        # An independent guest kernel clock. Never convert IPCU ns to ticks.
        clock = self.clock
        now = clock.snapshot()['now']
        due = self.t.unpack(wait['task']+0x60, 'Q')[0]
        assert not clock.dispatch_at(due-1)
        assert wait_state(self.t, self.flags, wait)['state'] == 2
        assert not clock.dispatch_at(due)
        state = wait_state(self.t, self.flags, wait)
        assert state['state'] == 1 and state['result'] == TIMEOUT
        self.mark('expired', ticks=(now, due), handle=wait['handle'], state=state)

    def resume_wait(self, parked, after):
        wait, before, saved = parked
        t, k = self.t, self.wait
        state = wait_state(t, self.flags, wait)
        assert before['state'] == 2 and state['state'] == 1
        select_task(t, k, wait['task'])
        t.cpu.context_restore(saved)
        t.advance(k.restore_wait, after)
        result = t.cpu.reg_read(R0)
        assert result == int(not state['result'])
        self.mark('return', pc=after, handle=wait['handle'], state=state, result=result)

    def finish_sender(self):
        t, s = self.t, self.payload.s
        self.mark('upper', result=t.cpu.reg_read(R0), pattern=word(t, t.cpu.reg_read(SP)+0x28))
        self.until(s.sender+0x4c, s.prepare+0x58)
        self.mark('sender', result=t.cpu.reg_read(R0))
        self.until(s.prepare+0x58, s.graph_call+4)
        self.mark('builder', result=t.cpu.reg_read(R0), busy=word(t, s.envelope))
        self.until(s.graph_call+4, self.gs.complete)
        self.mark('lane', completion=registers(t.cpu, R0, R1))

    def progress(self):
        self.stage = 'prefix'
        snap = deepcopy(super().progress())
        self.reply_group = word(self.t, REPLY)
        t, k, peer, s = self.t, self.wait, self.peer_device, self.payload.s
        w = snap['wait']
        task = w['task']
        first = self.park(task, self.port_group)
        assert first[:2] == (w, snap['state'])
        initial = self.references()
        prefix = dict(graph=snap, assignments=self.ledger, markers=list(self.observed),
                      final=deepcopy(self.balance()), accesses=list(self.reads))
        self.mark('parked', deadline=peer.deadline)
        peer.advance(49999)
        assert first[1] == wait_state(t, self.flags, w)
        self.mark('held', state=first[1])
        variant = self.variant_port
        if variant in ('silent', 'inside', 'outside'):
            self.stop(prefix=prefix, initial=initial)

        self.fire(ack_only=variant == 'ack')
        self.interrupt(0, 'ack12')
        self.resume_wait(first, self.route.post+0x4a)
        self.until(self.route.post+0x4a, k.parked)
        second = self.park(task, self.reply_group, timeout=10000)
        self.mark('reply_wait', wait=second[0], state=second[1])
        assert self.references() == initial
        if variant in ('normal', 'bind'):
            self.interrupt(1, 'rx12')
        else:
            self.expire(second[0])
        self.resume_wait(second, s.sender+0x4c)
        self.finish_sender()
        assert registers(t.cpu, R0, R1) == (0x10000000, GRAPH)
        assert self.references() == initial
        self.until(self.gs.complete, self.gs.receiver+0x20)

        # No isolated disposal calls. Continue the existing mailbox schedule
        # through the independent lane-3 barrier and its native timeout arm.
        cut, terminal = len(self.pool_watch.events), len(self.observed)
        graph = self.continue_graph()
        tail = self.references()
        graph.update(operations=self.pool_watch.events[cut:], markers=self.observed[terminal:],
                     changes=[(v['n'], v) for u, v in zip(initial['refs'], tail['refs']) if u != v],
                     active=tail['active'], pending=tail['pending'])
        assert all(tail[k] == initial[k] for k in initial if k not in ('refs', 'active', 'pending'))
        assert states(t, GRAPH) == [3]*11
        if variant not in ('normal', 'bind'):
            self.next_request(variant)
        callback, setter, cell, group = FOLLOW[self.build]
        assert word(t, group) == self.group
        other = dict(callback=callback, setter=setter, cell=cell, value=word(t, cell), hits=self.hits,
                     event_cell=group, counter=word(t, group+0xac), counter_writes=self.counter)
        self.stop(prefix=prefix, initial=initial, fields=self.fields, graph=graph, other=other)

    def receiver(self, n, key, stop):
        # Identical FIFO schedule to Prepared.progress. These TCBs have
        # already run; do not make a blocked task ready for another turn.
        t, k = self.t, self.wait
        f, g, a = frame_addresses(n)
        task, queue = self.workers[key]
        packet = word(t, MAIL+(queue-0x1000001)*0x24+0x14)
        assert packet == g+0xec+key[0]*0x2c and word(t, packet+24) == g
        assert word(t, packet-8) == a and word(t, a+12) == f
        tc = WORK_BASE+0x100*(NODES.index(key)+2)
        assert t.unpack(tc+0x2b, 'B') == (1,)
        select_task(t, k, tc)
        self.call(self.gs.receiver, stop, task, stack=WORK_BASE+0x4000)
        return tc, packet

    def resolve_lane(self, wait):
        self.expire(wait)

    def continue_graph(self):
        t, gs = self.t, self.gs
        release = self.owner.surface.heap_free
        row = self.ledger[4]
        tracked = (row['w8_record'], row['w8'], row['ac'], row['descriptor']['allocation'])
        calls, turns = [], []
        branch = NEXT_WAIT[self.build]

        def watch(cpu, pc, width, unused):
            # At the tail dispatch, R0 has changed to the arena.
            address = cpu.reg_read(R1 if pc == release+0x30 else R0)
            if address in tracked:
                calls.append((pc, address))

        # Observe both exits: no arena matched (+3A) vs heap dispatch (+30).
        with code_hooks(t, dict.fromkeys((release, release+0x3a, release+0x30), watch)):
            for batch in (NODES[2:4], NODES[4:5], ((4, 2), (0, 2), (5, 2)), ((5, 3), (0, 3))):
                for key in batch:
                    self.stage = 'node%d.%d' % key
                    if key == (3, 0):
                        tc, packet = self.receiver(12, key, branch)
                        addr = t.cpu.reg_read(SP)
                        assert registers(t.cpu, R1) == (0x81000000,)
                        self.until(branch, self.wait.parked)
                        barrier = self.park(tc, self.group, 0x81000000, timeout=1000)
                        self.mark('other_wait', pc=branch, wait=barrier[0], state=barrier[1],
                                  pattern=word(t, addr))
                        self.resolve_lane(barrier[0])
                        self.resume_wait(barrier, branch+4)
                        self.mark('check_sign', pattern=word(t, addr))
                        self.until(branch+4, gs.complete)
                    else:
                        tc, packet = self.receiver(12, key, gs.complete)
                    tag, actual = registers(t.cpu, R0, R1)
                    assert actual == GRAPH and tag == key[0] << 28 | key[1] << 24
                    self.until(gs.complete, gs.receiver+0x20)
                    turns.append((tc, packet, tag, word(t, ARG+4)))
                self.stage = 'scheduler'
                self.scheduler()
        self.mark('terminal')
        return dict(turns=turns, heap=release, heap_calls=calls, terminal=self.excluded['terminal'],
                    single=self.pool_watch.s.single_gate, submit=self.excluded['submit'])

    def send_next(self, n=13):
        """Serve the next real FIFO packet up to the transport ACK wait."""
        t, k = self.t, self.wait
        self.stage = f'F{n}'
        self.subject = n
        if self.flags.bits(self.admission['worker_group']):
            self.call(self.d.worker, self.d.worker+0x1c, self.d.worker_context)
        self.scheduler()
        f, g, a = frame_addresses(n)
        assert contents(t, self.s.ready)[0] == f
        self.call(self.cap.entry, SOURCE_GATE[self.build].send+2)
        assert contents(t, self.s.ready+32) == [f]
        for h, obj in zip(self.handles, self.tasks_ready):
            if self.flags.bits(h):
                self.call(self.d.worker, self.d.worker+0x1c, obj)
        self.receiver(n, (0, 0), self.gs.complete)
        self.until(self.gs.complete, self.gs.receiver+0x20)
        tc, packet = self.receiver(n, (1, 0), self.route.post)
        request = self.payload.report()
        assert word(t, request['pack_source']+8) == f
        command = t.unpack(t.cpu.reg_read(R1), '3I')
        assert command == (2, 0, request['payload']['address'])
        self.until(self.route.post, k.parked)
        first = self.park(tc, self.port_group)
        self.mark('next_send', task=tc, packet=packet, identity=(f, g, a), command=command,
                  refs=self.references()['refs'][n-12], raw=word(t, request['pack_source']),
                  busy=word(t, self.payload.s.envelope), wait=first[0], state=first[1])
        return first

    def next_request(self, variant):
        """Hold the *second* reply IRQ. Can F12's first response cross the SEND?"""
        t, k = self.t, self.wait
        s, group = self.payload.s, self.reply_group
        if variant == 'prior':
            self.interrupt(1, 'rx12')
        first = self.send_next()
        tc = first[0]['task']
        g = frame_addresses(13)[1]
        if variant == 'late':
            self.interrupt(1, 'rx12')
            assert wait_state(t, self.flags, first[0]) == first[1]
        self.fire(ack_only=self.second_ack_only)
        self.interrupt(0, 'ack13')
        self.resume_wait(first, self.route.post+0x4a)
        offset = len(self.flags.calls)
        if self.flags.bits(group) & 1:
            self.until(self.route.post+0x4a, s.sender+0x4c)
            self.finish_sender()
            assert registers(t.cpu, R0, R1) == (0x10000000, g)
        else:
            self.until(self.route.post+0x4a, k.parked)
            second = self.park(tc, group, timeout=10000)
            self.mark('next_blocked', wait=second[0], state=second[1])
        assert self.peer_device.irq == (0, int(not self.second_ack_only or variant == 'held'))
        assert [(a[:3], limit) for _, op, a, limit in self.flags.calls[offset:] if op == WAIT] == [
            ((group, 1, 1), 10000)]
