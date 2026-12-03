"""Compare MIPU image-event polling with a natively waiting IIP job."""

import argparse
import json
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

from unicorn import UC_HOOK_INTR, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_CPSR as CPSR, UC_ARM_REG_R5 as R5,
                               UC_ARM_REG_R7 as R7, UC_ARM_REG_R8 as R8,
                               UC_ARM_REG_R10 as R10,
                               UC_ARM_REG_R12 as IP)

from analyze_frame_producer import ARG, BUILDS, CTX, JOB, OBJ, RAM, STACK, STOP, load_master
from compare_hdmi_card import SITES as VIDEO, prepare_job
from trace_card_format import assign_channels, ensure_page, write_terminal
from trace_frame_identity import AVC, IIP, MIPU, code_hooks, return_from_service
from trace_mipu_registration import (LR, PC, R0, R1, R2, R3, R4, SP, RegistrationTrace,
                                     SITES as REGISTRATION, activate_irq, bind_devices,
                                     bind_worker, fixture_word, format_hex, initialise, install,
                                     registers, resume)
from trace_mipu_surface import SITES as SURFACES


class WaitSites(NamedTuple):
    pool_state: int
    pool_init: tuple
    current: int
    unlock: int
    lock: int
    namespace: int
    names: int
    ready_list_calls: tuple
    parked: int
    restore_wait: int
    image_creators: tuple
    iip_init: int
    iip_init_stop: int
    iip_device: int
    iip_bind: int
    iip_worker: int
    copy_request: int
    submit_request: int
    card_callback_load: int
    marshal_card_job: int
    activate_task: int


SITES = {
    'C1.70': WaitSites(
        0xc18aec38, (0x10110ca0, 0x10110cec), 0xc2b2a934, 0x10104d18, 0xc2b2b648,
        0xc18aed94, 0xc2b47660, (0x10102cf8, 0x10102cf4), 0x101116a8, 0x10111760,
        ((0x10263bea, 8), (0x10263c4c, 10)), 0x1038aba0, 0x103b6f92,
        0x103bf5fa, 0x1038b162, 0x103b6ee0, 0x1038b860, 0x1038b890, 0x1026a532, 0x103b4552, 0x103b70c4),
    'C1.62': WaitSites(
        0xc18ac1b8, (0x10110c6c, 0x10110cb8), 0xc2b27c74, 0x10104ce4, 0xc2b28988,
        0xc18ac314, 0xc2b449a0, (0x10102cc4, 0x10102cc0), 0x10111674, 0x1011172c,
        ((0x10263aae, 8), (0x10263b10, 10)), 0x10389e8c, 0x103b6236,
        0x103be85e, 0x1038a44e, 0x103b6184, 0x1038ab4c, 0x1038ab7c, 0x1026a3f6, 0x103b37f6, 0x103b6368),
}
CREATE, SET, CLEAR, WAIT = (0x802c0100, 0x802e0200, 0x802f0200, 0x80300500)
TIMEOUT = 0xffce0000
INFINITE = 0xffffffff
EVENT_POOL, TASK, IRQ_STACK, LIST_HEAP = (RAM + n for n in (0x2000, 0x2800, 0xb000, 0xd000))


def word(trace, address):
    return trace.unpack(address, 'I')[0]


class WaitTrace(RegistrationTrace):
    def run(self, *args, **kwargs):
        # A previous window may have translated past a new stop address.
        self.cpu.ctl_flush_tb()
        super().run(*args, **kwargs)

    def advance(self, start, stop, *, thumb=False):
        self.cpu.ctl_flush_tb()
        self.cpu.emu_start(start | int(thumb), stop, count=50_000)
        assert self.cpu.reg_read(PC) == stop, hex(start)

    def on_irq_stack(self, start, *args, thumb=True):
        for reg, value in zip((R0, R1, R2, R3), args):
            self.cpu.reg_write(reg, value)
        self.cpu.reg_write(SP, IRQ_STACK)
        self.cpu.reg_write(LR, STOP | 1)
        self.advance(start, STOP, thumb=thumb)


class NativeFlags:
    """Use the original ARM kernel services with a single modeled CPU and task."""

    def __init__(self, trace, sites, capacity=8):
        self.trace = trace
        self.calls = []
        self.capacity = capacity
        assert 0 < capacity <= (TASK - EVENT_POOL) // 0x20
        cpu = trace.cpu
        # The SVC vector, selector jump table and the event-service table are in ROM.
        vector = word(trace, 0x10100024)
        svc6 = word(trace, vector + 0x3c)
        table = word(trace, svc6 + 0x1bc)
        self.services = {selector: word(trace, table + 4 * ((selector >> 16) - 0x10000))
                         for selector in (CREATE, SET, CLEAR, WAIT)}
        cpu.hook_add(UC_HOOK_INTR, self.dispatch)

        # Model only kernel bootstrap storage. The native free-list loop and
        # create service build and allocate all event objects and handles.
        for address, value in ((sites.pool_state, capacity), (sites.pool_state + 4, EVENT_POOL),
                               (sites.namespace + 8, RAM + 0x2a00),
                               (sites.names + 0x14, RAM + 0x2b00),
                               (sites.current, TASK), (sites.current + 0x10, TASK)):
            ensure_page(trace, address)
            trace.put(address, 'I', value)
        ensure_page(trace, sites.lock)
        trace.put(TASK + 0x2b, 'B', 1)
        cpu.reg_write(CPSR, cpu.reg_read(CPSR) & ~0xc0)
        cpu.reg_write(R0, EVENT_POOL)
        cpu.reg_write(R4, sites.pool_state)
        trace.advance(*sites.pool_init)

    def dispatch(self, cpu, interrupt, unused):
        # SVC #6 saves original R4 and LR. R4 points at argument five when
        # the selector uses it. Continue in the actual kernel service with
        # the caller's stack and return address, bypassing exception dispatch.
        sp, selector, pc = registers(cpu, SP, IP, PC)
        assert interrupt == 2 and word(self.trace, pc - 4) == 0xef000006
        assert selector in self.services, f'unmodeled SVC selector {selector:#x}'
        lr, caller_r4 = self.trace.unpack(sp, '2I')
        assert cpu.reg_read(R4) == sp + 8
        args = registers(cpu, R0, R1, R2, R3)
        self.calls.append((pc - 4, selector, args, word(self.trace, sp + 8) if selector == WAIT else None))
        cpu.reg_write(SP, sp + 8)
        cpu.reg_write(LR, lr)
        cpu.reg_write(R4, caller_r4)
        cpu.reg_write(PC, self.services[selector])

    def object(self, handle):
        index = (handle & 0xffff) - 1
        assert 0 <= index < self.capacity
        address = EVENT_POOL + index * 0x20
        assert word(self.trace, address + 8) == handle
        return address

    def bits(self, handle):
        return word(self.trace, self.object(handle) + 0x14)


@contextmanager
def watch_writes(trace, ranges):
    writes = []

    def capture(cpu, access, address, width, value, unused):
        if not any(address < start + size and start < address + width for start, size in ranges):
            return
        old = int.from_bytes(cpu.mem_read(address, width), 'little')
        new = value & ((1 << (width * 8)) - 1)
        if old != new:
            writes.append((cpu.reg_read(PC), address, width, old, new))

    hooks = [trace.cpu.hook_add(UC_HOOK_MEM_WRITE, capture, begin=address - 7, end=address + size - 1)
             for address, size in ranges]
    try:
        yield writes
    finally:
        for hook in hooks:
            trace.cpu.hook_del(hook)


def initialise_card_templates(trace):
    # The other startup copy holds the templates used by the existing builder.
    source, dest, length, routine = trace.unpack(0x10034020, '4I')
    assert routine == 0x1002006c
    low = dest & ~4095
    trace.cpu.mem_map(low, ((dest + length + 4095) & ~4095) - low)
    for reg, value in ((R0, source), (R1, dest), (R2, length), (SP, STACK), (LR, STOP | 1)):
        trace.cpu.reg_write(reg, value)
    resume(trace, routine, STOP, 200_000)
    trace.pool_table = word(trace, trace.s.pooled + 0x270)
    ensure_page(trace, trace.pool_table + 4 * 0x2c)
    ensure_page(trace, 0x20100000)


def build_card_slot(trace, version):
    initialise_card_templates(trace)
    video, avc, surface = VIDEO[version], AVC[version], SURFACES[version]
    acquire = surface.frame_source + 0x80
    trace.run(acquire, stop=acquire + 4)
    pool = trace.cpu.reg_read(R1)
    ensure_page(trace, pool)
    ensure_page(trace, pool + 0xf0)
    slot = ARG + 0x400
    heap = LIST_HEAP

    def allocate(cpu, address, size, unused):
        nonlocal heap
        size = cpu.reg_read(R0)
        assert size in (0, 12)
        cpu.reg_write(R0, heap if size else 0)
        heap += 16 if size else 0
        return_from_service(cpu, address, size, unused)

    locks = {trace.s.copy - offset: return_from_service for offset in (0x2c, 0x32)}
    with code_hooks(trace, {**locks, surface.heap_alloc: allocate, surface.heap_free: return_from_service}):
        trace.run(avc.initialise_pool, pool, 0, 0)
        trace.construct(2, False, 1)
        trace.cpu.mem_write(slot, bytes(trace.cpu.mem_read(OBJ, 0x68)))
        trace.put(slot + 4, 'I', slot + 0x70)
        trace.put(slot + 0x70, 'I', word(trace, ARG))
        trace.run(avc.seed_slot, slot, 1, pool)
        mode, kind, args, *_ = prepare_job(trace, video, 1, 0, 0)
        assert (mode, kind) == (0x10, 0x0a)
        areas = ((slot, 0x74), (pool, 0xf4), (CTX + 0xa8, 4), (LIST_HEAP, 0x80))
        before = (word(trace, CTX + 0xa8), word(trace, pool + 0x78))
        with watch_writes(trace, areas) as acquisition:
            trace.run(acquire, stop=acquire + 0xe, regs=((R4, CTX),))
        after = (word(trace, CTX + 0xa8), word(trace, pool + 0x78))
        assert after == (slot, 1) and before[1] == 0
        assert any(row[1] == CTX + 0xa8 and row[3:] == (before[0], slot) for row in acquisition)
        trace.run(video.snapshot, CTX, JOB + 4)
        assert word(trace, JOB + 0x738) == slot
        trace.run(video.job_builder, JOB, *args, stop=video.job_builder + 0xf4)
        nodes, count = trace.unpack(args[0], 'IB')
        assert count == 28 and word(trace, args[1] + 0x14) == args[0]
        assign_channels(trace, version, nodes, count)
        terminal = nodes + 21 * 16
        assert trace.unpack(terminal + 2, 'B') == (0x15,)
        planes = trace.unpack(slot + 0x2c, '2I')
        assert write_terminal(trace, terminal)[9:11] == planes
    return {'slot': slot, 'slot_index': word(trace, slot + 8), 'planes': planes,
            'hold_before_after': (before, after), 'acquire_writes': acquisition,
            'list': args[0], 'builder_output': args[1], 'terminal': terminal,
            'ranges': areas}


def bind_iip_job(trace, version, sites):
    iip = IIP[version]
    # Read the object pool and scheduler literals from this master.
    job = word(trace, iip.job_context + 0x8c)
    scheduler = word(trace, iip.get_callback + 0xc6)
    driver, callbacks = trace.unpack(trace.s.channel_writer + 0x4d6, '2I')
    for address in (job, scheduler, scheduler + 0x910, callbacks, 0x20100000,
                    0x20102000, 0x20104000, 0x24010000, 0x0428007c):
        ensure_page(trace, address)
    trace.run(sites.iip_init, stop=sites.iip_init_stop)
    assert (word(trace, scheduler), trace.cpu.reg_read(R1)) == (job, sites.iip_worker | 1)
    trace.run(sites.iip_device, stop=sites.iip_device + 0x12)
    trace.run(iip.set_callback, job)
    trace.run(sites.iip_bind, stop=sites.iip_bind + 0xc)
    return job, scheduler + 0x910, driver


def arm_iip_job(trace, version, sites, job, request_bank, driver, card):
    if card is None:
        request, listing, entry, settings = (RAM + n for n in (0x6400, 0x6450, 0x6470, 0x6500))
        trace.put(request + 0x2c, 'I', listing)
        trace.put(listing, 'IB', entry, 1)
        trace.put(entry, 'BB10xI', 0x0a, 0x33, settings)
    else:
        listing = card['list']
    nodes, count = trace.unpack(listing, 'IB')
    parser = VIDEO[version].port_parser
    parser_arg = RAM + 0xc100
    trace.put(parser_arg + 0x14, 'I', 0)
    channels = {}
    for index in range(count):
        entry = nodes + index * 16
        kind, channel = trace.unpack(entry, '2B')
        if kind > 3 and 0x31 <= channel <= 0x38:
            port = word(trace, entry + 12)
            trace.run(parser + 0x132, stop=parser + 0x13a,
                      regs=((R4, port + 0x1c), (R5, parser_arg)))
            assert word(trace, port + 0x8c) == word(trace, job + 0x44)
            channels[channel] = word(trace, driver + 0x18 + 8 * (channel - 0x31))
    if card is None:
        trace.run(sites.copy_request, 0, request)
        trace.run(sites.submit_request, 0, 0, stop=sites.activate_task)
    else:
        config = card['builder_output']
        trace.run(sites.card_callback_load, stop=sites.card_callback_load + 4)
        callback = trace.cpu.reg_read(R2)
        assert callback == MIPU[version].image_event | 1
        trace.run(trace.s.package_job, stop=trace.s.package_job + 0x14,
                  regs=((R5, config - 0x2c), (R7, JOB), (R10, callback)))
        assert trace.unpack(JOB + 0x7a0, '3I') == (0x42193009, config, JOB)
        trace.cpu.mem_write(STACK + 0x28, bytes(0x34))
        trace.run(sites.marshal_card_job, stop=sites.activate_task,
                  regs=((R4, config), (R8, JOB + 0x790)))
        assert word(trace, request_bank + 0x28) == JOB + 0x790
    assert word(trace, job + 0x3c) == listing
    assert channels
    return channels


def image_poll(trace, flags, registration, handle, expected):
    results = []
    first = len(flags.calls)

    def status(cpu, address, width, unused):
        results.append(cpu.reg_read(R0))

    with code_hooks(trace, {trace.s.clear + 0x174: status}):
        trace.run(registration.waiter - 0x2c, 3, stop=registration.waiter + 0xe)
    calls = flags.calls[first:]
    assert [(selector, args[:3], limit) for _, selector, args, limit in calls] == [
        (WAIT, (handle, 2, 0), 0), (WAIT, (handle, 8, 0), 0)]
    before_resume = trace.cpu.reg_read(R0)
    assert before_resume == expected and results == [TIMEOUT, 0 if expected else TIMEOUT]
    return {'kernel_results': results, 'wrapper_result': before_resume, 'flags': flags.bits(handle)}


def inspect(data, version, single_channel):
    sites, registration, mipu = SITES[version], REGISTRATION[version], MIPU[version]
    trace = WaitTrace(data, BUILDS[version][1])
    initialise(trace, registration)
    card = None if single_channel else build_card_slot(trace, version)
    flags = NativeFlags(trace, sites)
    bind_devices(trace, registration, mipu)
    activate_irq(trace, mipu, 0)
    task = bind_worker(trace, registration, mipu, 0)
    phase, fixtures = ['setup'], []
    install(trace, registration, mipu, 0, task, phase, fixtures)
    for call, length in sites.image_creators:
        trace.run(call, stop=call + length)
    image_group = registration.handler_context + 0x48
    companion = registration.handler_context + 0x1c
    image_handle, companion_handle = (word(trace, address) for address in (image_group, companion))
    assert image_handle != companion_handle
    assert flags.bits(image_handle) == flags.bits(companion_handle) == 0
    trace.put(registration.handler_context + 0x10, 'B', 0x10)  # Enable the image wait branch.

    def mipu_irq(label):
        phase[0] = label
        fixture_word(trace, fixtures, phase, 0x20380024, 0x1000)
        trace.on_irq_stack(mipu.irq[0])
        assert [(service, args[:2]) for _, service, args, _ in flags.calls[-2:]] == [
            (SET, (companion_handle, 0x400000)), (SET, (image_handle, 8))]

    kernel_hooks = {address: return_from_service for address in sites.ready_list_calls}
    mutexes = {trace.s.copy - offset: return_from_service for offset in (0x2c, 0x32)}
    with code_hooks(trace, {**kernel_hooks, **mutexes}), watch_writes(trace, card['ranges'] if card else ()) as writes:
        job, request_bank, driver = bind_iip_job(trace, version, sites)
        channels = arm_iip_job(trace, version, sites, job, request_bank, driver, card)
        iip_handle = word(trace, job + 0x2c)
        mask = sum(1 << (channel - 0x30) for channel in channels)
        assert mask == (8 if single_channel else 0x1e2) and iip_handle != image_handle
        group = flags.object(iip_handle)

        polls = {'no_irq': image_poll(trace, flags, registration, image_handle, 0)}
        mipu_irq('before a wait')
        mipu_irq('redelivery before poll')
        polls['pre_wait_irq'] = image_poll(trace, flags, registration, image_handle, 1)
        trace.advance(registration.waiter + 0xe, flags.services[WAIT], thumb=True)
        _, service, args, limit = flags.calls[-1]
        assert (service, args[:3], limit) == (WAIT, (image_handle, 2, 0), 1000)
        mipu_irq('redelivery after poll')
        polls['post_poll_irq'] = image_poll(trace, flags, registration, image_handle, 1)
        assert polls['pre_wait_irq']['flags'] == polls['post_poll_irq']['flags'] == 8
        trace.run(trace.s.clear + 0x9e, image_group, 8)
        assert flags.bits(image_handle) == 0
        assert flags.bits(iip_handle) == 0 and word(trace, group) == group
        trace.run(sites.iip_worker, job, 1, stop=sites.parked)
        _, service, args, limit = flags.calls[-1]
        assert (service, args[:3], limit) == (WAIT, (iip_handle, mask, 0), INFINITE)
        waiter = trace.cpu.context_save()
        result = word(trace, TASK + 0x40)
        assert word(trace, group) == TASK
        trace.on_irq_stack(sites.unlock, sites.lock, thumb=False)

        def wait_state():
            state, = trace.unpack(TASK + 0x2b, 'B')
            return (flags.bits(image_handle), flags.bits(iip_handle), state, word(trace, result))

        states = [wait_state()]
        for label in ('MIPU while IIP parked', 'MIPU redelivery while IIP parked'):
            mipu_irq(label)
            states.append(wait_state())
        assert states == [(0, 0, 2, TIMEOUT), (8, 0, 2, TIMEOUT), (8, 0, 2, TIMEOUT)]
        assert word(trace, group) == TASK and not writes

        raw = sum(channels.values())
        split = raw & -raw
        positive = []
        with watch_writes(trace, ((result, 4),)) as result_writes:
            for bits in (split, raw ^ split) if raw != split else (raw,):
                phase[0] = 'IIP IRQ positive control'
                fixture_word(trace, fixtures, phase, 0x20100018, 0)
                fixture_word(trace, fixtures, phase, 0x2010001c, bits)
                fixture_word(trace, fixtures, phase, 0x20100020, 0)
                trace.on_irq_stack(IIP[version].irq)
                positive.append(wait_state())
        if raw != split:
            assert positive[0] == (8, 2, 2, TIMEOUT)
        assert positive[-1] == (8, mask, 1, 0)
        assert len(result_writes) == 1 and result_writes[0][3:] == (TIMEOUT, 0)
        assert word(trace, group) == group

        # The native setter unlinked the task and wrote zero into its original
        # wait frame. Restore the parked registers and use the native epilogue.
        trace.cpu.context_restore(waiter)
        trace.advance(sites.restore_wait, sites.iip_worker + 0x66)
        assert trace.cpu.reg_read(R0) == 1
        dispatch = sites.iip_worker + 0x7a
        trace.advance(sites.iip_worker + 0x66, dispatch, thumb=True)
        continuation = registers(trace.cpu, R0, R1, R2)
        assert continuation[:2] == (0x421930f1, 0)
        callback = continuation[2] & ~1
        trace.advance(dispatch, callback + 0x1e, thumb=True)
        assert trace.cpu.reg_read(R8) == (0 if single_channel else JOB + 0x790)
        assert not writes

    return {'source_sha256': BUILDS[version][0], 'load_base': 0x10020000,
            'card': card, 'image_group': (image_group, image_handle, flags.object(image_handle)),
            'image_polls': polls, 'image_followup_mask_and_ticks': (2, 1000),
            'iip': {'job': job, 'group': (job + 0x2c, iip_handle, group),
                    'channels_and_raw_bits': channels, 'mask': mask, 'timeout': INFINITE,
                    'mipu_only_wait_states': states, 'iip_irq_positive_states': positive,
                    'wait_result_writes': result_writes,
                    'completion_dispatch': (dispatch, continuation),
                    'request_in_completion_callback': trace.cpu.reg_read(R8),
                    'slot_and_pool_changes': writes},
            'fixture_mmio_and_mailbox_writes': fixtures,
            'native_kernel_services': {name: flags.services[selector] for name, selector in
                                       (('create', CREATE), ('set', SET), ('clear', CLEAR), ('wait', WAIT))},
            'linked_slot_readiness': 'BLOCKED: MIPU flag 8 targets the image group, not the IIP wait group'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version', choices=SITES)
    parser.add_argument('master', type=Path)
    replay = parser.add_mutually_exclusive_group()
    replay.add_argument('--image-followup', action='store_true',
                        help='trace the image task through its wait for IIP flag 0x2')
    replay.add_argument('--iip-completion', action='store_true',
                        help='follow the original IIP worker completion and compare one missing channel')
    replay.add_argument('--card-wait-field', action='store_true',
                        help='compare the card caller input-address guard after notification and expiry')
    replay.add_argument('--card-avc-submit', action='store_true',
                        help='follow the original card graph through AVC with and without IIP completion')
    replay.add_argument('--avc-consumer', action='store_true',
                        help='trace timer-driven AVC consumption of sequential card requests')
    replay.add_argument('--controller-input', action='store_true',
                        help='compare native recording input supply and controller admission after an IIP job')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without Python optimization to keep trace assertions enabled')
    data = load_master(args.master, args.version)
    if args.controller_input:
        from analyze_frame_input import inspect_controller_input

        report = inspect_controller_input(data, args.version)
        print(json.dumps(format_hex(report), indent=2))
        print(f'PASS {args.version} matched recording input and controller boundary controls')
        return
    if args.avc_consumer:
        from analyze_frame_input import inspect_native_consumption

        report = inspect_native_consumption(data, args.version)
        print(json.dumps(format_hex(report), indent=2))
        print(f'PASS {args.version} AVC timer wake, request provenance and completion controls')
        return
    if args.image_followup:
        from trace_mipu_image_wait import inspect_followup

        report = inspect_followup(data, args.version)
        print(json.dumps(format_hex(report), indent=2))
        print(f'PASS {args.version} image event source, timeout and caller continuation')
        return
    if args.iip_completion:
        from trace_iip_completion import inspect_completion

        report = inspect_completion(data, args.version)
        print(json.dumps(format_hex(report), indent=2))
        print(f'PASS {args.version} IIP completion, scheduler release and slot-state control')
        return
    if args.card_wait_field:
        from trace_card_wait import inspect_card_wait

        report = inspect_card_wait(data, args.version)
        print(json.dumps(format_hex(report), indent=2))
        print(f'PASS {args.version} card input-address guard on notification and timeout')
        return
    if args.card_avc_submit:
        from trace_card_avc import inspect_card_avc

        report = inspect_card_avc(data, args.version)
        print(json.dumps(format_hex(report), indent=2))
        print(f'PASS {args.version} native card dispatch, AVC submission and ring admission controls')
        return
    report = {'card_job': inspect(data, args.version, False), 'same_mask_control': inspect(data, args.version, True)}
    print(json.dumps(format_hex(report), indent=2))
    print(f'PASS {args.version} distinct MIPU and IIP event objects')


if __name__ == '__main__':
    main()
