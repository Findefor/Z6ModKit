"""Replay the movie list worker's real IIP jobs inside one mode-2 STOP."""

import argparse
from contextlib import contextmanager
from functools import partial
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

import analyze_frame_producer
from analyze_frame_producer import BASE, load_master
from check_movie_mode2 import run_case as run_stop
from check_movie_worker_pixels import BOTH, IIP_TCB, LENGTHS, OUTPUT_JOB, OUTPUT_STATE, VIEWS, PixelWork
import movie_iip_model
from movie_mode2_work import SLOT, WORK_TCB
from movie_worker_resources import MANAGER_STRIDE
from trace_card_format import ALLOCATOR
from trace_card_wait import enter, select_task
from trace_iip_completion import F1, IDLE_GROUP, parked_wait, parsed_channels, wait_state
from trace_mipu_registration import format_hex
from trace_mipu_wait import (IIP, LR, PC, R0, R1, R2, R4, R5, RAM, REGISTRATION, SET, TIMEOUT, WAIT,
                             code_hooks, registers, word)

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/movie-iip-deadline.json'
CASES = ('no_irq', 'pinned', 'dram_no_irq', 'dram_early', 'dram_late', 'dram_output', 'dram_jpeg_only')
JPEG_CASES = ('dram_output', 'dram_jpeg_only')
MMIO = 0x20100000
IRQ_STATUS = tuple(MMIO + offset for offset in (0x18, 0x1c, 0x20))
RETURN_SLOT = {'C1.62': 0x102ce018, 'C1.70': 0x102ce3cc}
IIP_TASK_START = {'C1.62': 0x103ddcee, 'C1.70': 0x103debc6}
OUTPUT_IRQ = {'C1.62': 0x103bf97a, 'C1.70': 0x103c0716}
OUTPUT_NATIVE_STORES = {
    'C1.62': (0x103bf8e6, 0x103bfaf0, 0x103bfb30, 0x103c7e60, 0x103c7e66),
    'C1.70': (0x103c0682, 0x103c088c, 0x103c08cc, 0x103c8c90, 0x103c8c96),
}


class DeadlineWork(PixelWork):
    def __init__(self, service, build, timeline, *, case, inverted=False, phase_y=False, chroma=False):
        self.inverted = inverted
        self.case = case
        if case.startswith('dram_'):
            self.source_planes = (0x90c6cc00, 0x914b5300)
        super().__init__(service, build, timeline, enabled=BOTH)
        self.output_packets = 0
        self.output_results = []
        self.output_jpeg = {}
        if case in JPEG_CASES:
            self.extra_allocations = tuple(pair for pair in self.extra_allocations if pair[0] != 0xe0)
        self.alarm = None
        self.worker_wait = None
        self.jobs = []
        self.device = None
        self.iip_enabled = case in ('pinned', 'dram_early', 'dram_late', 'dram_output')
        if self.iip_enabled or case in JPEG_CASES:
            self.device = movie_iip_model.device(service.trace, phase_y=phase_y, chroma=chroma)
        self.init_iip_task()

    def seed_payload(self, trace):
        movie_iip_model.seed(trace, inverted=self.inverted)

    def bind_output(self):
        if self.case not in JPEG_CASES:
            return super().bind_output()
        p, trace = self.p, self.service.trace
        # Stop just before architectural registration; retain the exact ID
        # and handler passed by the firmware for the modeled IRQ entry.
        pc = p.device_binding + 0x14
        trace.run(p.device_binding, stop=pc)
        assert registers(trace.cpu, R0, R1) == (0x69, OUTPUT_IRQ[self.build] | 1)
        self.timeline.append(dict(event='output_irq_binding', pc=pc, intid=0x69, handler=OUTPUT_IRQ[self.build]))

    def allocate_work_packet(self, size):
        if self.case in JPEG_CASES and size == 0xe0:
            assert self.output_packets < 4
            packet = OUTPUT_JOB + self.output_packets * 0x200
            self.output_packets += 1
            return packet
        return None

    def init_iip_task(self):
        service = self.service
        trace, wait, flags = service.trace, service.wait, service.flags
        job = word(trace, IIP[self.build].job_context + 0x8c)
        saved, current = trace.cpu.context_save(), word(trace, wait.current)
        # The existing fixture stops after creating the job's channel group.
        # Resume the remaining constructor, stopping only at task creation.
        trace.run(wait.iip_init_stop - 0x12, stop=IIP_TASK_START[self.build],
                  regs=((R4, 0), (R5, job)))
        obj, loop = registers(trace.cpu, R0, R1)
        assert obj == job and loop & 1
        self.activation = word(trace, job + 0x20)
        assert trace.unpack(job + 0x24, '2I') == (wait.iip_worker | 1, 3)
        assert flags.bits(self.activation) == 0
        stack = RAM + 0xe7000
        self.start_thread(IIP_TCB, stack)
        enter(trace, loop & ~1, wait.parked, stack, (job,))
        self.park_activation()
        trace.cpu.context_restore(saved)
        select_task(trace, wait, current)

    def park_activation(self):
        trace, wait, flags = self.service.trace, self.service.wait, self.service.flags
        self.activation_wait = parked_wait(trace, flags, self.activation, 3, 0x21, task=IIP_TCB)
        self.iip_context = trace.cpu.context_save()
        trace.on_irq_stack(wait.unlock, wait.lock, thumb=False)

    def log(self, event, **values):
        self.timeline.append(dict(event=event, now=self.alarm.snapshot()['now'], **values))

    def submission(self, pc, queue, packet, words):
        trace, p = self.service.trace, self.p
        descriptor = None
        if queue == self.queues[0]:
            assert (packet, words[3], words[4], words[6]) == (
                p.job + 0x790, p.image_callback | 1, 0x42193009, p.job)
            descriptor = word(trace, p.job + 0x75c)
            src = trace.unpack(p.plane_pair, '2I')
            dst = trace.unpack(p.plane_pair + 0x3d8, '2I')
        else:
            assert words[3:5] == (p.output_callback | 1, 0x42191801) and words[6] == 0
            src = trace.unpack(words[5] + 0x14, '2I')
            dst = trace.unpack(words[5] + 0x1c, '2I')
        self.sends.append(packet)
        self.log('worker_send', pc=pc, queue=queue, packet=packet, words=words,
                 descriptor=descriptor, source=src, destination=dst)

    def observe_port(self, width, address, value):
        assert width == 4

    def verify_payload_trace(self, ports, lengths):
        assert not any(any(pair) for pair in self.counts.values()), self.counts
        if self.case in JPEG_CASES:
            expected = [(self.p.length_store, LENGTHS[VIEWS.index(dst)], 4, length)
                        for dst, length in self.output_results]
            assert ports and lengths == expected, lengths
            return
        assert ports and lengths == [(self.p.length_store, LENGTHS[1], 4, 0)], lengths

    def verify_views(self, views):
        if self.case not in JPEG_CASES:
            return super().verify_views(views)
        assert views == [(base, dict(self.output_results).get(base, 0)) for base in VIEWS]

    def iip_state(self, request):
        trace = self.service.trace
        bank = request['bank']
        active = trace.unpack(bank + 0x1e0, 'H')[0]
        record = trace.unpack(bank, '12I')
        return dict(active=active, packet=record[10], record=record,
                    job_state=trace.unpack(request['job'] + 0x40, 'B')[0],
                    claims=trace.unpack(request['claims'], '19H'))

    @contextmanager
    def observe(self):
        trace, s = self.service.trace, self.s

        def return_slot(cpu, pc, width, unused):
            assert registers(cpu, R0, R1) == (s.pool + 0x10, SLOT)
            self.log('pool_slot_insert_call', pc=pc, slot=SLOT, pool=self.pool_counts())

        def returned_slot(cpu, pc, width, unused):
            head = word(trace, s.pool + 0x10)
            assert word(trace, head + 8) == SLOT
            self.log('pool_slot_insert_return', pc=pc, slot=SLOT, head=head, pool=self.pool_counts())

        def resource_write(cpu, access, addr, width, value, unused):
            if self.alarm is not None:
                self.log('resource_return_write', pc=cpu.reg_read(PC),
                         address=addr, width=width, value=value)

        site = RETURN_SLOT[self.build]
        hooks = []
        try:
            for resource in BOTH:
                begin = s.allocator + resource * MANAGER_STRIDE + 0x2f2c
                hooks.append(trace.cpu.hook_add(UC_HOOK_MEM_WRITE, resource_write,
                                                begin=begin, end=begin + 11))
            with super().observe(), code_hooks(trace, {site: return_slot, site + 4: returned_slot}):
                yield
        finally:
            for hook in hooks:
                trace.cpu.hook_del(hook)

    def before_free(self, pc):
        trace = self.service.trace
        views = [trace.unpack(word(trace, self.s.record + i) + 8, '2I') for i in range(8, 40, 8)]
        request = self.jobs[-1]
        state = self.iip_state(request)
        wait_kind = 'channel' if state['active'] else 'activation'
        current = request['wait'] if state['active'] else self.activation_wait
        self.log('before_free', pc=pc, slot=SLOT, pool=self.pool_counts(), views=views,
                 returned=self.returned_resources(), iip=state,
                 iip_wait_kind=wait_kind, iip_wait=wait_state(trace, self.service.flags, current),
                 image_descriptor=word(trace, self.p.job + 0x75c),
                 view_jpeg=self.verify_output_bytes(views), reads_writes=dict(self.counts),
                 sha256=self.digests())

    def verify_output_bytes(self, views):
        trace = self.service.trace
        readback = []
        for base, length in views:
            if base not in self.output_jpeg:
                assert length == 0
                continue
            result = self.output_jpeg[base]
            assert length == result['length'] and not result['truncated']
            data = bytes(trace.cpu.mem_read(base, length))
            sha = hashlib.sha256(data).hexdigest()
            shape = movie_iip_model.baseline_dimensions(data)
            assert sha == result['sha256'] and shape == result['jpeg_422']
            readback.append(dict(base=base, length=length, jpeg_422=shape, sha256=sha))
        return readback

    def run_task(self, alarm):
        self.alarm = alarm
        service, task = self.service, self.task
        trace, wait = service.trace, service.wait
        assert task.pending() == 0x100000
        context = task.context
        for submission in range(9):
            select_task(trace, wait, WORK_TCB)
            trace.cpu.context_restore(context)
            trace.advance(wait.restore_wait, wait.parked)
            _, selector, args, limit = service.flags.calls[-1]
            assert selector == WAIT
            if (args[:3], limit) == ((task.handle, 0xffffffff, 0x21), 0xffffffff):
                assert task.pending() == 0
                task.context = trace.cpu.context_save()
                return
            assert len(self.sends) == submission + 1
            index = self.groups.index(args[0])
            assert (args[1:3], limit) == (((1, 0), 3000), ((16, 1), 5000))[index]
            parked = parked_wait(trace, service.flags, *args[:3], task=WORK_TCB, timeout=limit)
            deadline = trace.unpack(WORK_TCB + 0x60, 'Q')[0]
            self.worker_wait = dict(parked, deadline=deadline)
            self.log('worker_wait', **self.worker_wait)
            context = trace.cpu.context_save()
            trace.on_irq_stack(wait.unlock, wait.lock, thumb=False)
            self.receive(index, alarm, packet=self.sends[submission])
            state = wait_state(trace, service.flags, parked)
            assert state['state'] == 1, state
            self.log('worker_resume', submission=submission + 1, **state)
        raise AssertionError('list worker has not parked after four IIP passes and output')

    def start_iip(self, handler, packet):
        trace, wait, flags = self.service.trace, self.service.wait, self.service.flags
        bank = word(trace, IIP[self.build].get_callback + 0xc6) + 0x910
        mmio = []

        def observe_mmio(cpu, access, address, width, value, unused):
            mmio.append(dict(pc=cpu.reg_read(PC), address=address, width=width, value=value))
            if self.iip_enabled:
                self.device.write(address, width, value)

        hook = trace.cpu.hook_add(UC_HOOK_MEM_WRITE, observe_mmio, begin=MMIO, end=MMIO + 0x4fff)
        try:
            trace.advance(handler, wait.activate_task, thumb=True)
            job, arg, receiver_return = registers(trace.cpu, R0, R1, LR)
            assert word(trace, bank + 0x28) == packet and arg == 1
            listing = word(trace, job + 0x3c)
            assert listing == word(trace, word(trace, packet + 0x14) + 0x14)
            # Finish the stock activation helper and receiver before dispatching
            # the supplied job and argument on their modeled task stack.
            trace.advance(wait.activate_task, REGISTRATION[self.build].os_receive, thumb=True)
            activated = wait_state(trace, flags, self.activation_wait)
            assert (activated['state'], activated['result']) == (1, 0)
            self.log('iip_activate', pc=wait.activate_task, job=job, packet=packet,
                     argument=arg, receiver_return=receiver_return, flag=self.activation, state=activated)
            select_task(trace, wait, IIP_TCB)
            trace.cpu.context_restore(self.iip_context)
            trace.advance(wait.restore_wait, wait.parked)
        finally:
            trace.cpu.hook_del(hook)
        driver = word(trace, trace.s.channel_writer + 0x4d6)
        channels = parsed_channels(trace, job, driver, listing)
        mask = sum(1 << (channel - 0x30) for channel in channels)
        raw = sum(channels.values())
        assert mask and raw
        handle = word(trace, job + 0x2c)
        parked = parked_wait(trace, flags, handle, mask, 0, task=IIP_TCB)
        nodes, count = trace.unpack(listing, 'IB')
        entries = [trace.unpack(nodes + i * 16, '4I') for i in range(count)]
        claims = word(trace, ALLOCATOR[self.build] + 0x428)
        request = dict(build=self.build, sequence=len(self.jobs) + 1,
                       job=job, packet=packet, bank=bank, claims=claims, listing=listing,
                       nodes=nodes, count=count, entries=entries, channels=channels,
                       driver=driver, descriptor=word(trace, self.p.job + 0x75c),
                       ranges=self.ranges, wait=parked, mmio=mmio,
                       now=self.alarm.snapshot()['now'], deadline=self.worker_wait['deadline'])
        self.jobs.append(request)
        self.log('iip_wait', pc=wait.iip_worker, request=request, state=self.iip_state(request),
                 channel_wait=wait_state(trace, flags, parked))
        parked_context = trace.cpu.context_save()
        trace.on_irq_stack(wait.unlock, wait.lock, thumb=False)
        self.drive_job(request, raw, parked_context)

    def expire_worker(self, deadline):
        assert not self.alarm.dispatch_at(deadline)
        state = wait_state(self.service.trace, self.service.flags, self.worker_wait)
        assert (state['state'], state['result'], state['bits']) == (1, TIMEOUT, 0)
        self.log('worker_deadline', **state)

    def drive_job(self, request, raw, context):
        deadline = request['deadline']
        trace = self.service.trace
        if self.iip_enabled:
            # Drain the initial status from real device writes; the job timer
            # can now make a distinct channel IRQ edge.
            status = self.device.status()
            if any(status):
                self.deliver_irq(request, 'configuration', status)
            if self.case == 'dram_late':
                self.expire_worker(deadline)
            self.alarm.set_time(self.alarm.snapshot()['now'] + 1)
            before = self.digests()
            result = movie_iip_model.complete(trace, request, device=self.device)
            after = self.digests()
            self.log('device_model', sequence=request['sequence'], result=result,
                     before=before, after=after)
            status = self.device.status()
            if status[1] & raw == raw and self.complete_job(request, status, context):
                return
            if self.case != 'dram_late':
                self.expire_worker(deadline)
        else:
            self.expire_worker(deadline)

    def deliver_irq(self, request, label, status):
        trace, flags = self.service.trace, self.service.flags
        assert self.device.status() == status and any(status)
        source = 'device_model'
        if label != 'channel':
            self.alarm.set_time(self.alarm.snapshot()['now'] + 1)
        for addr, value in zip(IRQ_STATUS, status):
            trace.put(addr, 'I', value)
        self.log('iip_status_published', sequence=request['sequence'], phase=label,
                 source=source, values=status)
        writes = []

        def acknowledge(cpu, action, address, width, value, unused):
            writes.append((cpu.reg_read(PC), address, width, value))
            self.device.write(address, width, value)

        hook = trace.cpu.hook_add(UC_HOOK_MEM_WRITE, acknowledge,
                                  begin=IRQ_STATUS[0], end=IRQ_STATUS[-1] + 3)
        pc = IIP[self.build].irq
        self.log('iip_irq_entry', phase=label, pc=pc, source=source)
        first = len(flags.calls)
        try:
            trace.on_irq_stack(pc)
        finally:
            trace.cpu.hook_del(hook)
        # Write-one-to-clear mirror; only after the stock ISR writes its ack.
        assert [(a, w, v) for _, a, w, v in writes] == list(zip(IRQ_STATUS, (4, 4, 4), status))
        assert self.device.status() == (0, 0, 0)
        for _, addr, _, _ in writes:
            trace.put(addr, 'I', 0)
        self.log('iip_irq_return', phase=label, acknowledgements=writes, flags=flags.calls[first:])

    @contextmanager
    def track_mmio(self, event, request):
        trace = self.service.trace
        rows = []

        def observe(cpu, access, addr, width, value, unused):
            rows.append(dict(pc=cpu.reg_read(PC), address=addr, width=width, value=value))
            self.device.write(addr, width, value)

        hook = trace.cpu.hook_add(UC_HOOK_MEM_WRITE, observe, begin=MMIO, end=MMIO + 0x4fff)
        try:
            yield
        finally:
            trace.cpu.hook_del(hook)
        self.log(event, sequence=request['sequence'], mmio=rows,
                 status=self.device.status())

    def complete_job(self, request, channel_status, context):
        service = self.service
        trace, wait, flags = service.trace, service.wait, service.flags
        self.deliver_irq(request, 'channel', channel_status)
        state = wait_state(trace, flags, request['wait'])
        assert (state['state'], state['result'], state['bits']) == (1, 0, request['wait']['mask'])
        self.log('iip_channel_wake', sequence=request['sequence'], state=state)
        s = F1[self.build]
        seen = []

        def checkpoint(cpu, pc, width, unused):
            args = registers(cpu, R0, R1, R2)
            seen.append((pc, *args))
            self.log('iip_completion_step', pc=pc, sequence=request['sequence'], args=args)

        select_task(trace, wait, IIP_TCB)
        trace.cpu.context_restore(context)
        prefix = (wait.iip_worker + 0x7a, s.scheduler_entry)
        with code_hooks(trace, dict.fromkeys(prefix, checkpoint)), self.track_mmio('iip_idle_command', request):
            trace.advance(wait.restore_wait, wait.parked)
        idle = parked_wait(trace, flags, word(trace, IDLE_GROUP), 2, 1, task=IIP_TCB)
        self.log('iip_idle_wait', sequence=request['sequence'], wait=idle,
                 active=self.iip_state(request)['active'])
        context = trace.cpu.context_save()
        trace.on_irq_stack(wait.unlock, wait.lock, thumb=False)
        idle_status = self.device.status()
        if not idle_status[0] & 1:
            self.log('iip_idle_missing', sequence=request['sequence'], status=idle_status)
            return False
        self.deliver_irq(request, 'idle', idle_status)
        idle_state = wait_state(trace, flags, idle)
        assert (idle_state['state'], idle_state['result'], idle_state['bits'] & 2) == (1, 0, 2), (
            idle_state, self.timeline[-3:])
        select_task(trace, wait, IIP_TCB)
        trace.cpu.context_restore(context)
        sites = (s.completion_call, s.translate_event, s.image_dispatch, self.p.image_callback)
        first = len(flags.calls)
        with code_hooks(trace, dict.fromkeys(sites, checkpoint)), self.track_mmio('iip_cleanup_mmio', request):
            trace.advance(wait.restore_wait, wait.parked)
        assert tuple(row[0] for row in seen) == prefix + sites, seen
        assert seen[2][2] == request['packet'] and seen[-1][1:3] == (0x42193009, self.p.job), seen
        posts = [row for row in flags.calls[first:] if row[1] == SET]
        assert [row[2][:2] for row in posts] == [(self.groups[0], 1), (idle['handle'], 1)], posts
        state = self.iip_state(request)
        assert state['active'] == state['packet'] == 0 and not any(state['record'])
        self.park_activation()
        self.log('iip_completed', sequence=request['sequence'], state=state,
                 activation_wait=wait_state(trace, flags, self.activation_wait),
                 worker=wait_state(trace, flags, self.worker_wait), posts=posts)
        self.alarm.dispatch()
        return True

    def output_timeout(self, handler, tcb, alarm):
        trace = self.service.trace
        if not self.output_results:
            y, c = trace.unpack(OUTPUT_JOB + 0x14, '2I')
            # Exact view-1 input; the hash itself is not a device read.
            planes = [hashlib.sha256(trace.cpu.mem_read(addr, size)).hexdigest()
                      for addr, size in ((y, 640 * 360), (c, 640 * 180))]
            self.log('output_boundary', pc=handler,
                     source='JPEG model' if self.case in JPEG_CASES else 'no output device IRQ',
                     input_sha256=self.digests()['0xc'], plane_sha256=planes)
        if self.case in JPEG_CASES:
            return self.complete_output(handler, tcb)
        super().output_timeout(handler, tcb, alarm)
        self.timeline[-1]['now'] = alarm.snapshot()['now']

    def complete_output(self, handler, tcb):
        service = self.service
        trace, wait, flags = service.trace, service.wait, service.flags
        job = word(trace, self.sends[-1] + 0x14)
        destination, capacity = trace.unpack(job + 0x1c, '2I')
        source = trace.unpack(job + 0x14, '2I')
        with self.device.jpeg_bus(), self.observe_output_length(job, destination):
            trace.advance(handler, wait.parked, thumb=True)
            for attempt in range(1, 12):
                parked, deadline, context = self.capture_output_wait(tcb, job)
                self.log('output_device_wait', pc=handler, job=job, source=source, attempt=attempt,
                         destination=destination, capacity=capacity, deadline=deadline,
                         previous_length=word(trace, job + 0x48),
                         samples=word(trace, job + 0x4c))
                if self.device.lib.jpeg_due() >= 0:
                    self.alarm.set_time(self.alarm.snapshot()['now'] + 1)
                    result = self.device.jpeg_complete(destination, capacity)
                    self.log('output_device_result', job=job, destination=destination, result=result)
                    irq = OUTPUT_IRQ[self.build]
                    start = len(flags.calls)
                    self.log('output_irq_entry', intid=0x69, pc=irq)
                    trace.on_irq_stack(irq)
                    state = wait_state(trace, flags, parked)
                    self.log('output_irq_return', source='jpeg_device', state=state, flags=flags.calls[start:])
                if wait_state(trace, flags, parked)['state'] == 2:
                    assert not self.alarm.dispatch_at(deadline)
                    state = wait_state(trace, flags, parked)
                    assert (state['state'], state['result']) == (1, TIMEOUT)
                    self.log('output_timeout', mask=5, limit=1000, deadline=deadline, **state)
                select_task(trace, wait, tcb)
                trace.cpu.context_restore(context)
                start = len(flags.calls)
                if self.resume_output() == wait.parked:
                    continue
                posts = [args[:2] for _, op, args, _ in flags.calls[start:] if op == SET]
                assert posts == [(self.groups[1], 0x10)], posts
                break
            else:
                raise AssertionError('output receiver still waiting after bounded stock reprogramming')
            status = trace.unpack(OUTPUT_STATE, 'B')[0]
            length = word(trace, job + 0x48)
            assert status == 0 and length == result['length'] and not result['truncated']
            pending = self.device.lib.jpeg_due()
            assert pending < 0
            self.log('output_reply', status=status, posts=posts, length=length, pending_device_us=pending)
        assert 0 <= length <= capacity
        self.output_results.append((destination, length))
        self.output_jpeg[destination] = result

    @contextmanager
    def observe_output_length(self, job, destination):
        if destination != VIEWS[1]:
            yield
            return
        trace = self.service.trace
        sites = dict(zip(OUTPUT_NATIVE_STORES[self.build], (0x90, 0x90, 0x98, 0x40, 0x48)))

        def capture(cpu, access, addr, width, value, unused):
            pc = cpu.reg_read(PC)
            if pc not in sites:
                return
            offset = sites[pc]
            assert width == (1 if offset == 0x40 else 4)
            assert addr - offset == (job if offset in (0x40, 0x48) else RAM + 0xe5e88)
            self.log('output_native_write', pc=pc, address=addr, offset=offset, width=width, value=value)

        def read_length(cpu, access, addr, width, value, unused):
            self.log('output_native_length_read', pc=cpu.reg_read(PC), address=addr, width=width,
                     value=self.device.lib.jpeg_read(0x20))

        hook = trace.cpu.hook_add(UC_HOOK_MEM_READ, read_length, begin=0x24072020, end=0x24072020)
        try:
            store = trace.cpu.hook_add(UC_HOOK_MEM_WRITE, capture, begin=job, end=RAM + 0xe5fff)
            try:
                yield
            finally:
                trace.cpu.hook_del(store)
        finally:
            trace.cpu.hook_del(hook)

    def resume_output(self):
        trace, wait = self.service.trace, self.service.wait
        receive = REGISTRATION[self.build].os_receive

        def park(cpu, pc, width, unused):
            cpu.emu_stop()

        # A retry reaches the scheduler's wait boundary before the mailbox
        # receive. Do not execute that wait's return path until it wakes.
        with code_hooks(trace, {wait.parked: park}):
            trace.cpu.ctl_flush_tb()
            trace.cpu.emu_start(wait.restore_wait, receive, count=50_000)
        pc = trace.cpu.reg_read(PC)
        assert pc in (wait.parked, receive), hex(pc)
        return pc


def run_case(data, build, case, *, inverted=False):
    assert case in CASES
    factory = partial(DeadlineWork, case=case, inverted=inverted)
    # The stock pool constructor sees the substituted base and calculates
    # every address. No alteration to the guest descriptor or MMIO writes.
    base = 0x90000000 if case.startswith('dram_') else analyze_frame_producer.PIXELS
    with patch.object(analyze_frame_producer, 'PIXELS', base):
        report = run_stop(data, build, work_factory=factory)
    phases = report['following_movie_phases']
    timeline = report['timeline']
    events = {}
    for ordinal, row in enumerate(timeline):
        events.setdefault(row['event'], []).append(row)
        row['order'] = ordinal

    jobs = [row['request'] for row in events['iip_wait']]
    end = events['before_free'][0]
    completed = events.get('iip_completed', [])
    renders = events.get('device_model', [])
    early = case in ('pinned', 'dram_early', 'dram_output')
    jpeg = case in JPEG_CASES
    late = case == 'dram_late'
    assert len(jobs) == (4 if early else 1)
    assert len(completed) == (4 if early else int(late))
    assert len(renders) == len(completed)
    assert [job['sequence'] for job in jobs] == list(range(1, len(jobs) + 1))
    for job in jobs:
        assert (job['count'], job['channels'], job['wait']['mask']) == (7, {0x32: 2}, 4)
        assert job['deadline'] - job['now'] == 3001  # 3000 requested, plus kernel quantum.
    for completion, job in zip(completed, jobs):
        assert (completion['now'] < job['deadline']) == early
        assert completion['worker']['result'] == (0 if early else TIMEOUT)
    start_payload = events['payload_start'][0]['sha256']
    changed = {region for region in end['sha256'] if end['sha256'][region] != start_payload[region]}
    assert changed == {
        'dram_early': {'0x2d', '0xc'}, 'dram_output': {'0x2d', '0xc', 'views'},
        'pinned': {'0xc'}, 'dram_late': {'0x2d'}, 'dram_jpeg_only': {'views'},
    }.get(case, set())
    assert end['iip']['active'] == int(not completed)
    if not completed:
        assert end['iip']['packet'] == jobs[0]['packet'] and end['image_descriptor'] == SLOT + 0x18
    if renders:
        results = [row['result'] for row in renders]
        assert [row['status'] for row in results] == (
            ['BLOCKED', 'PASS', 'PASS', 'PASS'] if case == 'pinned' else ['PASS'] * len(results))
        if early:
            assert all(p['read_rows'] == 0 and p['write_bytes'] > 0 for p in results[3]['planes'])
            assert all(p['read_rows'] > 0 for r in results[1:3] for p in r['planes'])
        if case != 'pinned':
            assert all(p['read_rows'] > 0 for p in results[0]['planes'])
    assert [r['value'] for r in events['transform_return']] == [int(early)]
    assert [r['value'] for r in events['fill_return']] == [int(jpeg)]
    if jpeg:
        stored = [r['value'] for r in events['view_length_write']]
        assert stored == [r['length'] for r in events['output_reply']]
        expected = [r['result']['length'] for r in events['output_device_result']
                    if r['destination'] == VIEWS[1]]
        # Both ISR reads and both actual stores precede the callback's copy.
        twice = [value for value in expected for _ in range(2)]
        assert twice == [r['value'] for r in events['output_native_length_read']]
        for offset, series in ((0x90, twice), (0x48, expected), (0x98, [3] * len(expected)),
                               (0x40, [0] * len(expected))):
            assert series == [r['value'] for r in events['output_native_write'] if r['offset'] == offset]
        assert bool(any(r['result']['truncated'] for r in events['output_device_result'])) == early
    else:
        assert [r['value'] for r in events['view_length_write']] == [0]
        assert [r['status'] for r in events['output_reply']] == [2]
    assert events['work_callback'][0]['message'] == 0x041b0060
    assert events['work_callback'][0]['result'] == int(jpeg)
    assert end['views'] == events['work_callback'][0]['views']
    assert bool(any(length for _, length in end['views'])) == jpeg
    assert [r['pool'] for r in events['pool_slot_insert_call']] == [(0, 0, 1)]
    assert [r['pool'] for r in events['pool_slot_insert_return']] == [(1, 0, 1)]
    assert [r['pool'] for r in events['pool_cleanup']] == [(1, 0, 1)]
    assert [r['bits'] for r in events['higher handles']] == ([0x20, 0x40, 0x80] if jpeg else [0x20, 0x80])
    assert phases['movie_posts'] == ([2, 4, 8, 4, 0x10] if jpeg else [2, 4, 0x10])
    assert phases['higher_idle']['higher_state'] == 0
    assert phases['work']['pool_after'] == (0, 0, 0)
    assert phases['phase4']['close_returns'] == [1] and phases['phase4']['writer_latch'] == 1
    return compact_report(case, base, timeline, events, phases)


def compact_report(case, base, timeline, events, phases):
    keep = {
        'profile', 'worker_resource_registered', 'payload_start',
        'owner STOP', 'first_record', 'avc_notice', 'work_ready',
        'worker_wait', 'worker_send', 'receive', 'iip_activate', 'iip_wait', 'worker_deadline',
        'device_model', 'iip_status_published', 'iip_irq_entry', 'iip_irq_return',
        'iip_channel_wake', 'iip_completion_step', 'iip_idle_command',
        'iip_idle_wait', 'iip_idle_missing', 'iip_completed', 'worker_resume',
        'transform_return', 'output_boundary', 'output_control', 'output_timeout', 'output_reply',
        'output_irq_binding', 'output_device_wait', 'output_device_result',
        'output_irq_entry', 'output_irq_return', 'output_device_boundary',
        'output_native_write', 'output_native_length_read', 'output_cb', 'work_pop', 'descriptor_return',
        'view_length_write', 'fill_return', 'resource_return_write', 'pool_slot_insert_call',
        'pool_slot_insert_return', 'pool_cleanup', 'before_free', 'heap_free_request',
        'work_callback', 'report_copy', 'upper work result route', 'higher handles', 'higher 0x80 poster',
        'common teardown', 'writer ACK 2', 'movie ACK 0x10', 'higher handler reparked',
    }
    for row in events['iip_wait']:
        request = row['request'].copy()
        row['request'] = request
        request['channels'] = sorted(request['channels'].items())
        mmio = request.pop('mmio')
        request['mmio_write_count'] = len(mmio)
        request['mmio'] = [write for write in mmio
                           if write['address'] - MMIO in (0x4, 0x2c, 0x564, 0x568, 0x5a4,
                                                          0x5a8, 0x960, 0x970, 0xb70, 0xc90)]
    output = events['output_boundary'][0]['plane_sha256']
    return dict(case=case, fixture_pool_base=base, timeline=[row for row in timeline if row['event'] in keep],
                output_input_sha256=output, movie_posts=phases['movie_posts'], work=phases['work'],
                disposition=phases['disposition'])


def replay_cases(data, build):
    cases = {case: run_case(data, build, case) for case in CASES}

    def source(name):
        return cases[name]['output_input_sha256']

    assert source('no_irq') == source('dram_no_irq') == source('dram_late')
    assert source('dram_early') != source('dram_no_irq') and source('dram_early') != source('pinned')
    assert source('dram_output') == source('dram_early')
    assert source('dram_jpeg_only') == source('dram_no_irq')
    # A matched content control: bytewise complement active Y and C only.
    # Retain hashes rather than duplicating the full scheduler timelines.
    inversions = {}
    for case in JPEG_CASES:
        control = run_case(data, build, case, inverted=True)
        pair = [next(r for r in report['timeline'] if r['event'] == 'before_free')
                for report in (cases[case], control)]
        original, inverted = pair
        assert original['sha256']['A'] != inverted['sha256']['A']
        assert original['iip']['active'] == inverted['iip']['active']
        assert [r['base'] for r in inverted['view_jpeg']] == list(VIEWS)
        changed = [i for i, (a, b) in enumerate(zip(original['view_jpeg'], inverted['view_jpeg']))
                   if a['sha256'] != b['sha256']]
        assert changed == ([0, 1, 2] if case == 'dram_output' else [])
        inversions[case] = dict(changed_views=changed, sha256=inverted['sha256'],
                                view_jpeg=inverted['view_jpeg'], work_result=control['work']['result'])
    return format_hex(dict(master_sha256=hashlib.sha256(data).hexdigest(), load_base=BASE,
                           model_pin=movie_iip_model.PIN, cases=cases, inverted_active=inversions))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=IIP)
    parser.add_argument('master', type=Path)
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--trace', action='store_true', help='emit the per-build reference fields')
    output.add_argument('--check-trace', action='store_true', help='compare with the tracked offline trace')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with trace assertions enabled')
    actual = replay_cases(load_master(args.master, args.build), args.build)
    if args.trace:
        print(json.dumps(actual, indent=2))
        return
    if args.check_trace and actual != json.loads(TRACE.read_text(encoding='utf-8'))[args.build]:
        raise SystemExit(f'{args.build}: inspect --trace before changing the reference')
    print(f'{args.build} PASS: stock STOP, IIP and JPEG renderer, and early/late/no-IRQ controls')
    print(f'{args.build} BLOCKED: low window in pinned model, full tag-1 chroma, '
          'physical slot release, AVC sample and MOV')


if __name__ == '__main__':
    main()
