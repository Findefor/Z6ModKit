"""Follow the mode-2 worker's two submissions and observe payloads, not just descriptors."""

import argparse
from contextlib import contextmanager
from functools import partial
import hashlib
import json
from pathlib import Path
from typing import NamedTuple

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ

from analyze_frame_producer import BASE, load_master
from check_movie_mode2 import run_case
from movie_mode2_work import BACKING, NODE, SIZE, SLOT, WORK_TCB, Mode2Work
from movie_worker_resources import MANAGER_STRIDE, prepare_resources
from trace_card_avc import SERIES, source_probe
from trace_card_wait import enter, select_task
from trace_iip_completion import F1, parked_wait, wait_state
from trace_mipu_registration import format_hex
from trace_mipu_wait import (IIP, LR, PC, R0, R1, R4, RAM, REGISTRATION, SET, TIMEOUT, WAIT,
                             code_hooks, ensure_page, registers, return_from_service, word)


class Sites(NamedTuple):
    image_init: int
    image_flag: int
    iip_task: int
    output_init: int
    output_task: int
    plane_pair: int
    job: int
    image_callback: int
    output_callback: int
    device_binding: int
    submit: int
    length_store: int


SITES = {
    'C1.62': Sites(0x102b413c, 0xc1864300, 0xc1d4d960, 0x103c7fc4, 0xc1d4fc10,
                   0xc2bc05d0, 0xc235ab9c, 0x102b48d6, 0x103c8078, 0x103bfb84, 0x102b41ca, 0x102b41b0),
    'C1.70': Sites(0x102b44f0, 0xc1864778, 0xc1d503e0, 0x103c8df4, 0xc1d52690,
                   0xc2bc0778, 0xc235d7dc, 0x102b4c8a, 0x103c8ea8, 0x103c0920, 0x102b457e, 0x102b4564),
}
MAILBOX, OUTPUT_JOB = RAM + 0xe0000, RAM + 0xe1000
TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/movie-worker-pixels.json'
SOURCE = (0x50c6cc00, 0x514b5300)
TARGET = (0xa6c0d800, 0xa73f6800)
SMALL = (0xcea00000, 0xcea38400)
VIEWS = (BACKING, 0x56292200, 0x562a4800, 0x56349200)
LENGTHS = tuple(NODE + 0x68 + 20 * i for i in range(4))
OUTPUT_STATE = 0xc1809590
IIP_TCB = RAM + 0xe2200
# Address programming is a positive control for the guest write hooks.
PORTS = {0x20100564: SOURCE[0], 0x20100568: SOURCE[1],
         0x201005a4: TARGET[0], 0x201005a8: TARGET[1],
         0x24072430: SMALL[0], 0x24072434: SMALL[1], 0x24072440: VIEWS[1]}
BOTH = (0x2d, 0x0c)


class PixelWork(Mode2Work):
    def __init__(self, service, build, timeline, *, enabled, marker=0x5a):
        super().__init__(service, build, timeline)
        self.enabled = enabled
        self.p = SITES[build]
        self.fresh = service.trace.cpu.context_save()
        # One empty packet allocation, then one return-list node per
        # acquired resource. The inherited source pool needs a separate node.
        if enabled == BOTH:
            self.processing_steps = ('transform', 'fill_views')
            self.extra_allocations = ((0xe0, OUTPUT_JOB),)
        self.extra_allocations += tuple((12, OUTPUT_JOB + 0x100 + i * 16) for i in range(len(enabled)))
        trace = service.trace
        with source_probe(trace):
            self.init_workers()
            self.resources = prepare_resources(service, build, timeline, enabled)
        self.sends = []
        self.iip_wait = None
        source = self.source_planes[0]
        self.ranges = {'A': (source, 0x1000000), 'views': (BACKING, SIZE)}
        self.ranges.update({hex(key): span for key, span in self.resources.spans.items()})
        self.counts = {key: [0, 0] for key in self.ranges}
        # Map the entire watched A/B window; only A varies in the paired run.
        trace.cpu.mem_map(source & ~4095, 0x2001000)
        trace.cpu.mem_map(BACKING, SIZE)
        patterns = {'A': marker, 'views': 0x31, '0xc': 0x32, '0x2d': 0x33}
        for key, (base, size) in self.ranges.items():
            trace.cpu.mem_write(base, bytes([patterns[key]]) * size)
        self.seed_payload(trace)
        self.initial = self.digests()
        self.timeline.append(dict(event='payload_start', spans=self.ranges, marker=marker, sha256=self.initial))

    def seed_payload(self, trace):
        pass

    def digests(self):
        return {key: hashlib.sha256(self.service.trace.cpu.mem_read(base, size)).hexdigest()
                for key, (base, size) in self.ranges.items()}

    def payload(self, cpu, action, address, width, value, unused):
        for key, (base, size) in self.ranges.items():
            if base <= address < base + size:
                self.counts[key][int(action != UC_MEM_READ)] += 1
                return
        super().payload(cpu, action, address, width, value, unused)

    def bind_output(self):
        p = self.p
        self.service.trace.run(p.device_binding, stop=p.device_binding + 12)

    def init_workers(self):
        service, p = self.service, self.p
        trace, wait = service.trace, service.wait
        series = SERIES[self.build]
        # Kernel mailbox storage; no posts or replies supplied by the harness.
        for address in (MAILBOX, p.job, p.job + 0x7a8, p.plane_pair, p.plane_pair + 0x3d8):
            ensure_page(trace, address)
        table = word(trace, word(trace, word(trace, 0x10100024) + 0x3c) + 0x1bc)
        for selector in (0x80320100, 0x80340200, 0x80350300):
            service.flags.services[selector] = word(trace, table + 4 * ((selector >> 16) - 0x10000))
        state = wait.pool_state + 0x28
        trace.put(wait.names + 0x1c, 'I', MAILBOX + 0x100)
        trace.put(state, '2I', 2, MAILBOX)
        trace.cpu.reg_write(R0, MAILBOX)
        trace.cpu.reg_write(R4, state)
        trace.advance(series.mailbox_free_init, series.mailbox_free_init + 0x50)
        trace.run(p.image_init)
        trace.run(p.image_init + 0x22)
        # Register device 0x113, not a synthetic encoder response or IRQ.
        self.bind_output()
        ensure_page(trace, 0x24072000)
        queue = F1[self.build].queue_startup[0]
        ctor = REGISTRATION[self.build].task_constructor
        trace.run(queue, stop=ctor + 0x1e)
        trace.run(queue + 0x1a, stop=queue + 0x22)
        trace.run(p.output_init, stop=ctor + 0x1e)
        trace.run(p.output_init + 0x20, stop=p.output_init + 0x30)
        device, methods = trace.unpack(OUTPUT_STATE + 4, '2I')
        assert device == 0xc1801ec0 and methods == word(trace, p.image_flag + 4) != 0
        trace.native_mutex_fields.update((0xc18094dc, 0xc180959c, p.output_task + 0x28))
        self.queues = [word(trace, task + 0x20) for task in (p.iip_task, p.output_task)]
        self.groups = [word(trace, p.image_flag), word(trace, p.output_task + 0x14c)]
        assert self.queues == [0x1000001, 0x1000002], self.queues
        assert all(g and not service.flags.bits(g) for g in self.groups)
        self.timeline.append(dict(event='worker_sync', mailboxes=self.queues, flags=self.groups,
                                  device=device, methods=methods))

    def returned_resources(self):
        trace = self.service.trace
        returns = []
        for key in self.enabled:
            manager = self.s.allocator + key * MANAGER_STRIDE
            head, last, count = trace.unpack(manager + 0x2f2c, '3I')
            assert head == last != 0 and count == 1
            obj = word(trace, head + 8)
            event = 'resource_%02x' % key
            assert obj == next(row['value'] for row in self.timeline if row['event'] == event)
            returns.append((key, head, obj))
        return returns

    def before_free(self, pc):
        trace = self.service.trace
        views = [trace.unpack(word(trace, self.s.record + i) + 8, '2I') for i in range(8, 40, 8)]
        assert views == [(base, 0) for base in VIEWS]
        returns = self.returned_resources()
        pending = None
        if self.iip_wait:
            pending = wait_state(trace, self.service.flags, self.iip_wait)
            assert pending['state'] == 2 and not pending['bits']
            # While parked, result is only the kernel's initial timeout word.
            packet = word(trace, self.bank + 0x28)
            active = trace.unpack(self.bank + 0x1e0, 'H')[0]
            assert active == 1 and packet == self.sends[0]
            job = word(trace, packet + 0x18)
            descriptor = word(trace, job + 0x75c)
            assert job == self.p.job and descriptor == SLOT + 0x18
            pending.update(active=active, packet=packet, image_job=job, descriptor=descriptor)
        final = self.digests()
        assert final == self.initial and not any(any(pair) for pair in self.counts.values())
        self.timeline.append(dict(event='before_free', pc=pc, slot=SLOT, views=views,
                                  returned=returns, iip=pending, reads_writes=dict(self.counts),
                                  sha256=final))

    def submission(self, pc, queue, packet, words):
        p, trace = self.p, self.service.trace
        assert queue == self.queues[len(self.sends)]
        if not self.sends:
            assert packet == p.job + 0x790 and words[6] == p.job
            config = next(r['address'] for r in self.timeline if r['event'] == 'config_cache')
            assert words[3:6] == (p.image_callback | 1, 0x42193009, config + 0x2c)
            assert word(trace, p.job + 0x75c) == SLOT + 0x18
            assert trace.unpack(p.plane_pair, '2I') == SOURCE
            assert trace.unpack(p.plane_pair + 0x3d8, '2I') == TARGET
            src, dst = SOURCE, TARGET
        else:
            assert words[3:] == (p.output_callback | 1, 0x42191801, OUTPUT_JOB, 0)
            src, dst = trace.unpack(OUTPUT_JOB + 0x14, '2I'), trace.unpack(OUTPUT_JOB + 0x1c, '2I')
            assert (src, dst) == (SMALL, (VIEWS[1], 0x12600))
        self.sends.append(packet)
        self.timeline.append(dict(event='worker_send', pc=pc, queue=queue, packet=packet,
                                  words=words, source=src, destination=dst))

    def observe_port(self, width, address, value):
        assert width == 4 and value == PORTS[address]

    def verify_payload_trace(self, ports, lengths):
        assert not any(any(pair) for pair in self.counts.values())
        assert ports == (list(PORTS) if self.processing_steps else []), ports
        assert lengths == ([(self.p.length_store, LENGTHS[1], 4, 0)] if self.processing_steps else []), lengths

    @contextmanager
    def observe(self):
        trace, p, s = self.service.trace, self.p, self.s
        ports, lengths = [], []

        def cache(cpu, pc, width, unused):
            address, length = registers(cpu, R0, R1)
            if length == 0x1d8 and address == {'C1.62': 0xc2375d80, 'C1.70': 0xc2378a00}[self.build]:
                self.timeline.append(dict(event='config_cache', pc=pc, address=address, size=length))
                return_from_service(cpu, pc, width, unused)

        def post(cpu, pc, width, unused):
            queue, packet = registers(cpu, R0, R1)
            if queue not in self.queues:
                return
            words = trace.unpack(packet, '7I')
            assert words[:3] == (0, 2, packet)
            self.submission(pc, queue, packet, words)

        def hit(cpu, pc, width, unused):
            if pc == s.release:
                if cpu.reg_read(R0) == SLOT:
                    self.before_free(pc)
                return
            self.timeline.append(dict(event=sites[pc], pc=pc, value=cpu.reg_read(R0)))

        def store(cpu, action, address, width, value, unused):
            pc = cpu.reg_read(PC)
            if address in LENGTHS:
                # Exclude view construction; count a real zero-to-zero store.
                if not any(r['event'] == 'work_descriptor' for r in self.timeline):
                    return
                lengths.append((pc, address, width, value))
                event = 'view_length_write'
            elif address in PORTS:
                self.observe_port(width, address, value)
                ports.append(address)
                event = 'port_write'
            elif address == 0x24072004:
                event = 'output_control'
            else:
                return
            self.timeline.append(dict(event=event, pc=pc, address=address, value=value))

        sites = {s.descriptor + 0x5a: 'transform_return', s.descriptor + 0x64: 'fill_return',
                 p.submit: 'submit', p.image_callback: 'image_cb', p.output_callback: 'output_cb'}
        markers = {**dict.fromkeys(sites, hit), s.release: hit, s.cache: cache,
                   REGISTRATION[self.build].os_send: post}
        hooks = [trace.cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=lo, end=hi) for lo, hi in
                 ((LENGTHS[0], LENGTHS[-1] + 3), (0x20100560, 0x201005af), (0x24072000, 0x24072443))]
        for base, size in self.resources.spans.values():
            hooks.append(trace.cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, self.payload,
                                            begin=base, end=base + size - 1))
        try:
            with super().observe(), self.resources.observe(), code_hooks(trace, markers):
                yield
            self.verify_payload_trace(ports, lengths)
        finally:
            for hook in hooks:
                trace.cpu.hook_del(hook)

    def verify_accesses(self, accesses):
        if self.processing_steps:
            # Additional slot fields between width selection and source-pool lookup.
            assert accesses[10:-3] == [
                (0x19, 1), (0x30, 4), (0x18, 1), (0x1a, 2), (0x1c, 2),
                (0x22, 2), (0x24, 2), (0x2c, 4), (0x30, 4), (0x22, 2),
                (0x24, 2), (0x1e, 2), (0x20, 2), (0x26, 2), (0x28, 2)], accesses
            accesses = accesses[:10] + accesses[-3:]
        super().verify_accesses(accesses)

    def run_task(self, alarm):
        if not self.processing_steps:
            return super().run_task(alarm)
        service, task = self.service, self.task
        trace, wait = service.trace, service.wait
        assert task.pending() == 0x100000
        context = task.context
        for index, (mask, mode, limit) in enumerate(((1, 0, 3000), (16, 1, 5000))):
            select_task(trace, wait, WORK_TCB)
            trace.cpu.context_restore(context)
            trace.advance(wait.restore_wait, wait.parked)
            group = self.groups[index]
            parked = parked_wait(trace, service.flags, group, mask, mode, task=WORK_TCB, timeout=limit)
            deadline = trace.unpack(WORK_TCB + 0x60, 'Q')[0]
            self.timeline.append(dict(event='worker_wait', group=group, mask=mask, mode=mode,
                                      limit=limit, deadline=deadline, now=alarm.snapshot()['now']))
            context = trace.cpu.context_save()
            trace.on_irq_stack(wait.unlock, wait.lock, thumb=False)
            self.receive(index, alarm)
            if index == 0:
                # The IIP job has an infinite wait, the list worker does not.
                assert not alarm.dispatch_at(deadline)
            else:
                # The receiver's own timeout causes a reply before this deadline.
                assert alarm.snapshot()['now'] < deadline
            state = wait_state(trace, service.flags, parked)
            assert (state['state'], state['result'], state['bits']) == (
                (1, TIMEOUT, 0) if index == 0 else (1, 0, 16))
            self.timeline.append(dict(event='worker_resume', now=alarm.snapshot()['now'], **state))
        select_task(trace, wait, WORK_TCB)
        trace.cpu.context_restore(context)
        assert task.continue_until_park(wait.restore_wait) == (task.handle, 0xffffffff, 0x21)

    def start_thread(self, tcb, stack):
        trace = self.service.trace
        for address in (tcb, stack - 1):
            ensure_page(trace, address)
        trace.put(tcb + 0x2b, 'B', 1)
        trace.cpu.context_restore(self.fresh)
        select_task(trace, self.service.wait, tcb)

    def receive(self, index, alarm, *, packet=None):
        trace, wait = self.service.trace, self.service.wait
        reg = REGISTRATION[self.build]
        task = (self.p.iip_task, self.p.output_task)[index]
        tcb, stack = RAM + 0xe2000 + 0x100 * index, RAM + 0xe5000 + 0x1000 * index
        self.start_thread(tcb, stack)
        if packet is None:
            packet = self.sends[index]
        head = MAILBOX + 0x24 * index + 0x14
        assert word(trace, head) == packet
        enter(trace, reg.task_receive, reg.os_receive, stack, (task,))
        queue, output, lr = registers(trace.cpu, R0, R1, LR)
        assert queue == self.queues[index]
        trace.advance(reg.os_receive, lr & ~1)
        assert trace.cpu.reg_read(R0) == word(trace, head) == 0 and word(trace, output) == packet
        handler = word(trace, task + 0x24) & ~1
        trace.advance(lr & ~1, handler, thumb=True)
        assert trace.cpu.reg_read(R0) == packet
        self.timeline.append(dict(event='receive', pc=handler, queue=queue, packet=packet))
        if not index:
            self.start_iip(handler, packet)
        else:
            self.output_timeout(handler, tcb, alarm)

    def start_iip(self, handler, packet):
        trace, wait = self.service.trace, self.service.wait
        self.bank = word(trace, IIP[self.build].get_callback + 0xc6) + 0x910
        trace.advance(handler, wait.activate_task, thumb=True)
        job, arg = registers(trace.cpu, R0, R1)
        assert word(trace, self.bank + 0x28) == packet and arg == 1
        listing = word(trace, job + 0x3c)
        assert listing == word(trace, word(trace, packet + 0x14) + 0x14)
        nodes, count = trace.unpack(listing, 'IB')
        assert count == 7
        # Model only task activation at the stock boundary. Pass the original
        # job and argument, never a channel status, IRQ or completion flag.
        stack = RAM + 0xe7000
        self.start_thread(IIP_TCB, stack)
        enter(trace, wait.iip_worker, wait.parked, stack, (job, arg))
        handle = word(trace, job + 0x2c)
        self.iip_wait = parked_wait(trace, self.service.flags, handle, 4, 0, task=IIP_TCB)
        self.timeline.append(dict(event='iip_wait', pc=wait.iip_worker, activation=wait.activate_task,
                                  job=job, packet=packet, bank=self.bank, nodes=nodes, count=count,
                                  handle=handle, mask=self.iip_wait['mask'], timeout=self.iip_wait['timeout']))
        trace.on_irq_stack(wait.unlock, wait.lock, thumb=False)

    def park_output(self, handler, tcb, job):
        trace, wait = self.service.trace, self.service.wait
        trace.advance(handler, wait.parked, thumb=True)
        return self.capture_output_wait(tcb, job)

    def capture_output_wait(self, tcb, job):
        trace, wait, flags = self.service.trace, self.service.wait, self.service.flags
        assert word(trace, OUTPUT_STATE + 0x10) == job
        # The caller is already first on this same group, so the single-
        # waiter helper is not applicable. Verify both kernel queue links.
        group = flags.object(self.groups[1])
        _, op, args, timeout = flags.calls[-1]
        assert (op, args[:3], timeout) == (WAIT, (self.groups[1], 5, 1), 1000)
        assert trace.unpack(group, '2I') == (WORK_TCB, tcb)
        assert trace.unpack(WORK_TCB, '2I') == (tcb, group)
        assert trace.unpack(tcb, '2I') == (group, WORK_TCB)
        parked = dict(task=tcb, handle=self.groups[1], group=group, result_word=word(trace, tcb + 0x40))
        assert wait_state(trace, flags, parked)['state'] == 2
        deadline = trace.unpack(tcb + 0x60, 'Q')[0]
        context = trace.cpu.context_save()
        trace.on_irq_stack(wait.unlock, wait.lock, thumb=False)
        return parked, deadline, context

    def output_timeout(self, handler, tcb, alarm):
        trace, wait, flags = self.service.trace, self.service.wait, self.service.flags
        parked, deadline, context = self.park_output(handler, tcb, OUTPUT_JOB)
        assert not alarm.dispatch_at(deadline)
        state = wait_state(trace, flags, parked)
        assert (state['state'], state['result']) == (1, TIMEOUT)
        self.timeline.append(dict(event='output_timeout', mask=5, limit=1000, deadline=deadline, **state))
        select_task(trace, wait, tcb)
        trace.cpu.context_restore(context)
        start = len(flags.calls)
        trace.advance(wait.restore_wait, REGISTRATION[self.build].os_receive)
        posts = [args[:2] for _, op, args, _ in flags.calls[start:] if op == SET]
        assert posts == [(self.groups[1], 0x10)]
        status = trace.unpack(OUTPUT_STATE, 'B')[0]
        assert status == 2
        self.timeline.append(dict(event='output_reply', status=status, posts=posts))


def checkpoint(report, enabled):
    phases, rows = report['following_movie_phases'], report['timeline']
    events = [r['event'] for r in rows]

    def values(event, key):
        return [r[key] for r in rows if r['event'] == event]

    for event in ('owner STOP', 'first_record', 'work_pop', 'before_free', 'work_callback',
                  'higher 0x80 poster', 'common teardown', 'writer ACK 2', 'movie ACK 0x10'):
        assert events.count(event) == 1
    assert values('work_pop', 'fields') == [(1, SLOT)]
    assert values('work_callback', 'message') == [0x041b0060]
    assert values('heap_free_request', 'obj') == [SLOT + 0x70, SLOT, phases['work']['receipt']]
    checked = events.index('before_free')
    assert rows[checked + 1]['obj'] == SLOT and checked < events.index('work_callback')
    assert not values('image_cb', 'value')
    assert values('avc_notice', 'notice') == [0x420c0001, 0x420c0002]
    both = enabled == BOTH
    assert events.count('worker_send') == events.count('receive') == (2 if both else 0)
    assert values('work_callback', 'result') == [0 if both else 1]
    if both:
        assert values('transform_return', 'value') == values('fill_return', 'value') == [0]
        assert values('output_cb', 'value') == [0x42191806, 0x42191803]
        assert values('output_control', 'value') == [0x80000000, 0x80000001]
        assert events.index('iip_wait') < events.index('output_timeout') < events.index('output_reply')
        assert events.index('output_reply') < events.index('view_length_write') < checked
    assert values('higher handles', 'bits') == ([0x20, 0x80] if both else [0x20, 0x40, 0x80])
    assert (events.index('higher 0x80 poster') < events.index('writer ACK 2')) == both
    assert phases['phase4']['close_returns'] == [1] and phases['phase4']['writer_latch'] == 1
    assert phases['higher_idle']['higher_state'] == 0
    # Keep the new path verbatim and enough of the existing STOP to align
    # ingress, ownership and teardown with movie-mode2-trace.json.
    shared = {'worker_sync', 'worker_resource_registered', 'profile', 'payload_start',
              'owner STOP', 'higher handles', 'first_record', 'list_inserted', 'avc_notice',
              'work_views', 'result_test', 'higher 0x80 poster', 'common teardown',
              'movie requests writer stop', 'writer ACK 2', 'movie ACK 0x10'}
    start, end = events.index('work_ready'), events.index('work_callback')
    timeline = [r for i, r in enumerate(rows) if r['event'] in shared or start <= i <= end]
    return dict(movie_posts=phases['movie_posts'], timeline=timeline)


def replay_cases(data, build):
    def run(enabled, marker=0x5a):
        factory = partial(PixelWork, enabled=enabled, marker=marker)
        return checkpoint(run_case(data, build, work_factory=factory), enabled)

    primary, inverse = run(BOTH), run(BOTH, 0xa5)
    # Only the source marker and its two digests may change. The two
    # executions use fresh kernels; compare the complete retained schedule.
    changed = {}
    for entry in inverse['timeline']:
        if 'sha256' in entry:
            changed[entry['event']] = entry['sha256']['A']
            if 'marker' in entry:
                assert entry['marker'] == 0xa5
                entry['marker'] = 0x5a
            original = next(row for row in primary['timeline'] if row['event'] == entry['event'])
            assert entry['sha256']['A'] != original['sha256']['A']
            entry['sha256']['A'] = original['sha256']['A']
    assert inverse == primary and changed['payload_start'] == changed['before_free']
    return format_hex(dict(master_sha256=hashlib.sha256(data).hexdigest(), load_base=BASE,
                           both=primary, inverted_A_sha256=changed,
                           profile2=run((0x0c,)), omit_common_0c=run((0x2d,))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--check-trace', action='store_true')
    output.add_argument('--trace', action='store_true', help='print the per-build reference')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with trace assertions enabled')
    actual = replay_cases(load_master(args.master, args.build), args.build)
    if args.trace:
        print(json.dumps(actual, indent=2))
        return
    if args.check_trace and actual != json.loads(TRACE.read_text(encoding='utf-8'))[args.build]:
        raise SystemExit(f'{args.build}: inspect --trace before changing the reference')
    print(f'{args.build} PASS: two native allocations, IIP wait, output timeout, '
          'unchanged payloads before free request; inverted A and two single-resource controls')
    print(f'{args.build} BLOCKED: DMA, successful device completion, AVC sample and MOV')


if __name__ == '__main__':
    main()
