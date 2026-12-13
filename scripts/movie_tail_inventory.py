"""Read the native AVC queues and bank references without running a consumer."""

from contextlib import contextmanager

from unicorn import UC_HOOK_MEM_READ

from analyze_frame_input import HANDLES, NATIVE_ENCODER
from trace_card_avc import AVC_ACTIVE, ENCODER
from trace_card_wait import CALLER
from trace_mipu_wait import (AVC, LR, PC, R0, R1, R2, RAM, code_hooks, ensure_page, registers,
                             return_from_service, word)


def tail_inventory(trace, build, ring):
    queue = ENCODER[build].queue
    lanes, capacity, size, lists, slots = trace.unpack(queue, '5I')
    assert (lanes, capacity, size) == (2, 60, 32)
    inlet = []
    allocated = {i for i in range(capacity) if word(trace, slots + 8 * i)}
    for lane in range(lanes):
        head, tail, count = trace.unpack(lists + 32 * lane, '3I')
        assert count <= capacity
        assert bool(head) == bool(tail) == bool(count)
        node = head
        for position in range(count):
            _, following, index = trace.unpack(node, '3I')
            assert index in allocated
            allocated.remove(index)
            address = word(trace, slots + 8 * index + 4)
            payload = bytes(trace.cpu.mem_read(address, size))
            inlet.append(dict(lane=lane, index=index, address=address, payload=payload.hex()))
            if position == count - 1:
                assert node == tail
            node = following
    assert not allocated  # No allocated payload outside the two lane lists at this checkpoint.

    writer, reader = trace.unpack(ring + 0x258, '2I')
    assert writer < 30 and reader < 30
    entries = []
    for offset in range(1, (writer - reader) % 30 + 1):
        index = (reader + offset) % 30
        record = bytes(trace.cpu.mem_read(ring + 20 * index, 20))
        entries.append(dict(index=index, record=record.hex()))

    wrapper = word(trace, HANDLES + 0x34)
    banks = dict(controller=trace.unpack(HANDLES + 0x40, '2I'), wrapper=wrapper,
                 descriptors=tuple(word(trace, wrapper + i) for i in (0x0c, 0x14)) if wrapper else ())
    return dict(inlet=inlet, ring=dict(write=writer, read=reader, entries=entries), banks=banks,
                outer=trace.unpack(AVC_ACTIVE, 'B')[0], inner=trace.unpack(HANDLES, 'B')[0])


# Call sites, verified in each master: lifecycle pop with a null output,
# zero-fill of ring + cursors, outer reset of the input queue.
CLOSE_CALLS = {
    'C1.62': (0x10487c2a, 0x104a33c6, 0x104874fe),
    'C1.70': (0x10488afa, 0x104a4296, 0x104883ce),
}


@contextmanager
def watch_disposition(service, build):
    """Follow both representations from the movie teardown request to its reply."""
    trace, ring = service.trace, service.ring
    queue = ENCODER[build].queue
    pop, clear, reset = CLOSE_CALLS[build]
    start = tail_inventory(trace, build, ring)
    original = start['inlet']
    retained = [row['index'] for row in original if row['lane'] == 1]
    assert retained in ([0], [0, 1])
    assert sorted(row['index'] for row in original) == [0, 1]
    report = dict(popped=[], ring_discarded=[], queue_reset=[], payload_reads=[], consumer_calls=[])

    def observe(cpu, pc, width, unused):
        if pc == pop:
            assert registers(cpu, R0, R1, R2) == (queue, 1, 0)
            live = tail_inventory(trace, build, ring)['inlet']
            head = next(row for row in live if row['lane'] == 1)
            report['popped'].append(head)
        elif pc == pop + 4:
            assert cpu.reg_read(R0) == 1
            live = tail_inventory(trace, build, ring)['inlet']
            assert report['popped'][-1]['index'] not in [row['index'] for row in live]
        elif pc == clear:
            assert registers(cpu, R0, R1) == (ring, 0x260)
            assert not report['ring_discarded']
            report['ring_discarded'].append(tail_inventory(trace, build, ring)['ring'])
        elif pc == reset:
            assert cpu.reg_read(R0) == queue
            report['queue_reset'].append(tail_inventory(trace, build, ring)['inlet'])
        else:
            report['consumer_calls'].append(pc)

    def read(cpu, access, addr, width, value, unused):
        if any(addr < end and lo < addr + width for lo, end in watched):
            report['payload_reads'].append((cpu.reg_read(PC), addr, width))

    # Watch reads of marked bytes, not of list metadata or the ring cursors.
    watched = [(row['address'], row['address'] + 32) for row in original]
    watched += [(ring + 20 * row['index'], ring + 20 * (row['index'] + 1))
                for row in start['ring']['entries']]
    hooks = [trace.cpu.hook_add(UC_HOOK_MEM_READ, read, begin=lo - 7, end=end - 1)
             for lo, end in watched]
    markers = (pop, pop + 4, clear, reset, AVC[build].ring_take, NATIVE_ENCODER[build].command_issue)
    try:
        with code_hooks(trace, dict.fromkeys(markers, observe)):
            yield report
        assert report['popped'] == [row for row in original if row['lane'] == 1]
        assert report['ring_discarded'] == [start['ring']]
        assert report['queue_reset'] == [[row for row in original if row['lane'] == 0]]
        assert not report['payload_reads'] and not report['consumer_calls']
    finally:
        for hook in hooks:
            trace.cpu.hook_del(hook)


# Original boot slices for the ten-entry work list and its first-record subscription.
# The receipt is live outside AVC: it is not another ring record or an encoded sample.
FIRST_RECORD = {
    'C1.62': (0x103cf26c, 0x103cf43c, 0x103ce9e8, 0x10487482, 0xc2377c54),
    'C1.70': (0x103d009c, 0x103d026c, 0x103cf818, 0x10488352, 0xc237a8d4),
}


class FirstRecordOwner:
    def __init__(self, service, build, *, subscribe=True):
        self.trace = service.trace
        init, register, self.receiver, self.emitter, self.work_list = FIRST_RECORD[build]
        trace, cpu = self.trace, self.trace.cpu
        self.heap_alloc = service.encoder.heap_alloc
        self.heap = RAM + 0xa1000
        self.payloads = []
        self.in_receiver = False
        self.subscribed = subscribe
        ensure_page(trace, self.work_list)
        ensure_page(trace, self.heap)
        # The producer's original fixture allocates its list nodes in model RAM;
        # the kernel heap-registry scan cannot own those nodes.
        ensure_page(trace, CALLER[build].heap_registry)
        old = cpu.context_save()
        with code_hooks(trace, {self.heap_alloc: self.allocate}):
            trace.run(init, stop=init + 10)
        assert trace.unpack(self.work_list, '4I') == (0, 0, 0, 10)
        if subscribe:
            trace.run(register, stop=register + 14)
            assert trace.unpack(service.s.notifications, '2I') == (0x43040200, self.receiver | 1)
        else:
            assert trace.unpack(service.s.notifications, '2I') == (0, 0)
        cpu.context_restore(old)

    def allocate(self, cpu, pc, width, unused):
        count, attr = registers(cpu, R0, R1)
        assert attr == 0 and count in (120, 12, 8)
        address = self.heap
        self.heap += (count + 7) & ~7
        assert self.heap <= RAM + 0xa2000
        cpu.reg_write(R0, address)
        return_from_service(cpu, pc, width, unused)

    @contextmanager
    def observe(self):
        def capture(cpu, pc, width, unused):
            if pc == self.receiver:
                event, payload = registers(cpu, R0, R1)
                assert event == 0x43040200 and not self.in_receiver
                assert (cpu.reg_read(LR) & ~1) == self.emitter + 4
                self.in_receiver = True
                self.payloads.append(bytes(cpu.mem_read(payload, 29)))
            elif pc == self.emitter + 4:
                # This epilogue is also the branch target when no notice is due.
                self.in_receiver = False
            elif self.in_receiver:
                self.allocate(cpu, pc, width, unused)

        markers = (self.receiver, self.emitter + 4, self.heap_alloc)
        with code_hooks(self.trace, dict.fromkeys(markers, capture)):
            yield

    def snapshot(self, slot, pool):
        trace = self.trace
        head, tail, count = trace.unpack(self.work_list, '3I')
        assert count == 1 and head == tail
        receipt = word(trace, head + 8)
        assert trace.unpack(receipt, '2I') == (1, slot)
        assert trace.unpack(pool + 0x10, '3I') == (0, 0, 0)
        first, last, count = trace.unpack(pool + 0x30, '3I')
        assert count == 1 and first == last and word(trace, first + 8) == slot
        return dict(event=0x43040200, notice=self.payloads[0].hex(), list=self.work_list,
                    receipt=receipt, fields=(1, slot), pool_list=pool + 0x30)

    def verify_transfer(self, slot, pool, protected, first_input):
        # The only changed protected fields are the removal from the original
        # pool list and insertion of the same slot in the other list. No
        # allowances for writes to the slot, frame pointer or command register.
        assert not self.in_receiver and self.payloads == [first_input[:28] + bytes(1)]
        snap = self.snapshot(slot, pool)
        assert [addr - pool for _, addr, _, _, _ in protected] == [0x10, 0x14, 0x18, 0x30, 0x34, 0x38]
        assert all(width == 4 for _, _, width, _, _ in protected)
        assert all(old and not new for _, _, _, old, new in protected[:3])
        assert all(not old and new for _, _, _, old, new in protected[3:])
        return snap
