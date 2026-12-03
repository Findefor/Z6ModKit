"""Follow the native per-job IIP completion and distinguish scheduler release from slot ownership."""

from contextlib import contextmanager
from typing import NamedTuple

from analyze_frame_producer import BASE, BUILDS
from trace_card_format import ALLOCATOR
from trace_mipu_image_wait import IMAGE, expire, run_slice
from trace_mipu_wait import (
    CTX, IIP, INFINITE, IP, JOB, LR, MIPU, R0, R1, R2, R4, R5, R7, R8, R10, REGISTRATION,
    SET, SITES, STOP, TASK, TIMEOUT, WAIT, NativeFlags, WaitTrace, bind_devices, bind_iip_job,
    build_card_slot, code_hooks, ensure_page, fixture_word, initialise, registers,
    resume, return_from_service, watch_writes, word,
)


class CompletionSites(NamedTuple):
    lookup_driver: tuple
    register_idle_irq: tuple
    load_idle_group: tuple
    create_idle_group: int
    register_completion: int
    queue_startup: tuple
    shutdown_memory: int
    scheduler_entry: int
    request_load: int
    idle_status_branch: int
    idle_irq_set: int
    completion_call: int
    translate_event: int
    image_dispatch: int
    release_ports: int
    release_index: int


F1 = {
    'C1.70': CompletionSites(
        (0x1038b050, 0x1038b068), (0x1038b15c, 0x1038b162), (0x1038abf8, 0x1038abfc),
        0x1038ac00, 0x103b4720, (0x103b466c, 0x103b467a), 0xc1cf0f40,
        0x1038af44, 0x1038af5e, 0x1038ad36, 0x1038b02c, 0x1038afb6, 0x103b4698, 0x103b4708,
        0x1038adce, 0x1038aed8),
    'C1.62': CompletionSites(
        (0x1038a33c, 0x1038a354), (0x1038a448, 0x1038a44e), (0x10389ee4, 0x10389ee8),
        0x10389eec, 0x103b39c4, (0x103b3910, 0x103b391e), 0xc1cee4c0,
        0x1038a230, 0x1038a24a, 0x1038a022, 0x1038a318, 0x1038a2a2, 0x103b393c, 0x103b39ac,
        0x1038a0ba, 0x1038a1c4),
}
SCHEDULER = 0xc18094e4
IDLE_GROUP = SCHEDULER + 0x14
IIP_F1, CARD_REQUEST = 0x421930f1, 0x42193009
TICK, OMITTED_CHANNEL = 1000, 0x38


def register_card_receiver(trace, version):
    # Keep the actual queue object, wrapper and handler selection. Queue
    # creation and the OS transfer are the mailbox model boundary.
    sites, reg = F1[version], REGISTRATION[version]
    run_slice(trace, sites.queue_startup)
    task, handler, record = registers(trace.cpu, R0, R1, R2)
    ensure_page(trace, task)
    ctor = reg.task_constructor
    trace.run(ctor, task, handler, record, stop=ctor + 0xe)
    resume(trace, ctor + 0x12, ctor + 0x18)
    assert word(trace, task + 0x24) == handler
    return task, handler


def receive_card_packet(trace, version, receiver, send_args, bank, *, reset_probe_claims=True):
    task, handler = receiver
    queue, packet = send_args
    reg, wait = REGISTRATION[version], SITES[version]
    words = trace.unpack(packet, '8I')
    assert words[:5] == (0, 2, packet, MIPU[version].image_event | 1, CARD_REQUEST)
    assert packet == words[6] + 0x790

    # The card terminal probe had reserved ports. Return its claims to the
    # fixture's idle state so this receiver allocates them through stock code.
    port_claims = word(trace, ALLOCATOR[version] + 0x428)
    probe_claims = trace.unpack(port_claims, '19H')
    idle_claims = (0,) * 19
    if reset_probe_claims:
        assert any(probe_claims)
        trace.put(port_claims, '19H', *idle_claims)
    else:
        assert probe_claims == idle_claims
    trace.run(reg.task_receive, task, stop=reg.os_receive)
    receive_queue, output, after_receive = registers(trace.cpu, R0, R1, LR)
    assert receive_queue == queue and after_receive & 1
    assert trace.unpack(packet, '8I') == words
    mmio_and_mail = []
    fixture_word(trace, mmio_and_mail, ['original packet at OS receive output'], output, packet)
    resume(trace, after_receive & ~1, wait.activate_task, count=180_000)
    assert word(trace, bank + 0x28) == packet
    assert trace.unpack(bank + 0x1e0, 'H') == (1,)
    return {'packet': packet, 'words': words, 'builder': trace.s.package_job,
            'send': (reg.os_send, queue, packet), 'receive': (reg.os_receive, task, output, handler),
            'activation_boundary': (wait.activate_task, *registers(trace.cpu, R0, R1)),
            'fixture_port_claim_reset': (port_claims, probe_claims, idle_claims) if reset_probe_claims else None}, mmio_and_mail


def deliver_card_request(trace, version, wait, card, bank):
    receiver = register_card_receiver(trace, version)
    trace.run(wait.card_callback_load, stop=wait.card_callback_load + 4)
    notify = trace.cpu.reg_read(R2)
    cfg = card['builder_output']
    trace.run(trace.s.package_job, stop=REGISTRATION[version].os_send,
              regs=((R5, cfg - 0x2c), (R7, JOB), (R10, notify)))
    message, stimuli = receive_card_packet(trace, version, receiver, registers(trace.cpu, R0, R1), bank)
    assert message['words'][5:7] == (cfg, JOB)
    assert word(trace, JOB + 0x738) == card['slot']
    return message, stimuli


def parked_wait(trace, flags, handle, mask, mode, *, task=TASK, timeout=INFINITE):
    _, selector, args, limit = flags.calls[-1]
    assert (selector, args[:3], limit) == (WAIT, (handle, mask, mode), timeout)
    group = flags.object(handle)
    result = word(trace, task + 0x40)
    assert trace.unpack(task + 0x2b, 'B') == (2,)
    assert word(trace, group) == task and word(trace, result) == TIMEOUT
    return {'task': task, 'handle': handle, 'group': group, 'mask': mask, 'mode': mode,
            'timeout': limit, 'result_word': result, 'pattern_output': args[3]}


def wait_state(trace, flags, wait):
    return {'bits': flags.bits(wait['handle']), 'state': trace.unpack(wait['task'] + 0x2b, 'B')[0],
            'result': word(trace, wait['result_word']), 'head': word(trace, wait['group'])}


def post_irq(trace, version, observations, label, status):
    for offset, value in zip((0x18, 0x1c, 0x20), status):
        fixture_word(trace, observations, [label], 0x20100000 + offset, value)
    trace.on_irq_stack(IIP[version].irq)


def scheduler_state(trace, bank, claims):
    return {'record': trace.unpack(bank, '12I'), 'active_jobs': trace.unpack(bank + 0x1e0, 'H')[0],
            'port_claims': trace.unpack(claims, '19H')}


def parsed_channels(trace, job, driver, listing):
    nodes, count = trace.unpack(listing, 'IB')
    channels = {}
    for index in range(count):
        entry = nodes + 0x10 * index
        kind, channel = trace.unpack(entry, '2B')
        if kind > 3 and 0x31 <= channel <= 0x38:
            assert word(trace, word(trace, entry + 12) + 0x8c) == word(trace, job + 0x44)
            channels[channel] = word(trace, driver + 0x18 + 8 * (channel - 0x31))
    return channels


def exercise(trace, version, flags, card, job, bank, driver, message, stimuli, missing):
    sites, wait, reg, clock = F1[version], SITES[version], REGISTRATION[version], IMAGE[version]
    mipu = MIPU[version]
    packet = message['packet']
    port_claims = message['fixture_port_claim_reset'][0]
    job_handle = word(trace, job + 0x2c)
    idle_handle = word(trace, IDLE_GROUP)
    companion = word(trace, reg.handler_context + 0x1c)
    assert len({job_handle, idle_handle, companion}) == 3
    assert flags.bits(job_handle) == flags.bits(idle_handle) == flags.bits(companion) == 0
    assert message['activation_boundary'][1:] == (job, 1)
    assert word(trace, job + 0x3c) == card['list']
    nodes, count = trace.unpack(card['list'], 'IB')
    channels = parsed_channels(trace, job, driver, card['list'])
    mask = sum(1 << (channel - 0x30) for channel in channels)
    raw = sum(channels.values())
    assert mask == 0x1e2 and raw == 0xf1 and channels[OMITTED_CHANNEL] == 0x80
    if missing:
        raw &= ~channels[OMITTED_CHANNEL]

    # Include the frame, request, descriptor list, pool and its selected slot.
    # The scheduler's port claims and active-job mask sit in a separate bank.
    protected = ((CTX, JOB + 0x7f0 - CTX), (card['builder_output'], 0x64), (nodes, count * 16),
                 (job, 0x48), *(area for area in card['ranges'] if area[0] != CTX + 0xa8))
    active_jobs = bank + 0x1e0
    scheduler = ((active_jobs, port_claims - active_jobs + 0x26),)
    start = scheduler_state(trace, bank, port_claims)
    pool = card['ranges'][1][0]
    held_before = (word(trace, CTX + 0xa8), word(trace, pool + 0x78))
    assert held_before == (card['slot'], 1) and start['record'][-2] == packet

    checkpoints = {}
    dispatch = wait.iip_worker + 0x7a
    job_state_branch = wait.iip_worker + 0x6a

    def observe(cpu, address, width, unused):
        assert address not in checkpoints
        checkpoints[address] = registers(cpu, R0, R1, R2, R4, R8, LR)

    request_clears = []

    def observe_clear(cpu, pc, width, unused):
        # The third word written by the original STM comes from IP.
        start, value = registers(cpu, R0, IP)
        destination = start + 8
        if destination == bank + 0x28:
            request_clears.append((pc, destination, 4, word(trace, destination), value))

    markers = (job_state_branch, dispatch, sites.scheduler_entry, sites.request_load, sites.request_load + 4,
               sites.idle_status_branch, sites.idle_irq_set, sites.completion_call,
               sites.translate_event, sites.image_dispatch, mipu.image_event)
    extra_sends = []
    hooks = dict.fromkeys(markers, observe)
    hooks[reg.os_send] = lambda cpu, pc, *_: extra_sends.append((pc, *registers(cpu, R0, R1)))
    # A write hook over this bulk clear changes its last byte in Unicorn.
    # Capture the scalar store from its PC and check the whole record at return.
    clear_request_pc = trace.s.clear + 0x24
    hooks[clear_request_pc] = observe_clear

    cpu = trace.cpu
    idle_wait = None
    idle_ack = None
    first = len(flags.calls)
    companion_pattern = flags.object(companion) + 0x14
    with code_hooks(trace, hooks), watch_writes(trace, protected) as slot_writes, \
            watch_writes(trace, scheduler) as scheduler_writes, \
            watch_writes(trace, ((companion_pattern, 4),)) as image_flags:
        trace.run(wait.iip_worker, job, 1, stop=wait.parked)
        job_wait = parked_wait(trace, flags, job_handle, mask, 0)
        job_context = cpu.context_save()
        trace.on_irq_stack(wait.unlock, wait.lock, thumb=False)
        post_irq(trace, version, stimuli, 'IIP channel IRQ', (0, raw, 0))
        job_ack = wait_state(trace, flags, job_wait)
        if job_ack['state'] == 1:
            assert job_ack == {'bits': mask, 'state': 1, 'result': 0, 'head': job_wait['group']}
            cpu.context_restore(job_context)
            trace.advance(wait.restore_wait, wait.parked)
            idle_wait = parked_wait(trace, flags, idle_handle, 2, 1)
            idle_context = cpu.context_save()
            trace.on_irq_stack(wait.unlock, wait.lock, thumb=False)

        # Both runs execute the same timer checkpoint and receive the same
        # idle IRQ. Only runnable tasks get their native wait epilogue back.
        timer = clock.clock + 0x18
        pending = idle_wait or job_wait
        before_tick = wait_state(trace, flags, pending)
        assert word(trace, timer) == timer
        expire(trace, clock, TICK)
        assert wait_state(trace, flags, pending) == before_tick
        assert word(trace, timer) == timer
        post_irq(trace, version, stimuli, 'IIP idle IRQ', (1, 0, 0))
        if idle_wait:
            idle_ack = wait_state(trace, flags, idle_wait)
            assert idle_ack == {'bits': 2, 'state': 1, 'result': 0, 'head': idle_wait['group']}
            cpu.context_restore(idle_context)
            trace.advance(wait.restore_wait, STOP)

    end = scheduler_state(trace, bank, port_claims)
    held_after = (word(trace, CTX + 0xa8), word(trace, pool + 0x78))
    assert held_after == held_before and not slot_writes and not extra_sends
    assert trace.unpack(card['slot'] + 0x2c, '2I') == card['planes']
    assert trace.unpack(packet, '8I') == message['words']
    assert checkpoints[sites.idle_irq_set][:2] == (IDLE_GROUP, 2)
    if missing:
        assert idle_wait is None
        assert job_ack == wait_state(trace, flags, job_wait) == {
            'bits': 0xe2, 'state': 2, 'result': TIMEOUT, 'head': TASK}
        assert set(checkpoints) == {sites.idle_irq_set}
        assert end == start and not scheduler_writes and not request_clears
        assert not image_flags and flags.bits(companion) == 0 and flags.bits(idle_handle) == 2
    else:
        assert idle_ack and checkpoints[job_state_branch][0] == 0
        assert checkpoints[dispatch][:4] == (IIP_F1, 0, sites.scheduler_entry | 1, job)
        assert checkpoints[sites.scheduler_entry][:2] == (IIP_F1, 0)
        assert checkpoints[sites.request_load][2] == bank and checkpoints[sites.request_load + 4][4] == packet
        assert checkpoints[sites.idle_status_branch][0] == 0
        assert checkpoints[sites.completion_call][:3] == (IIP_F1, packet, sites.translate_event | 1)
        assert checkpoints[sites.translate_event][:2] == (IIP_F1, packet)
        assert checkpoints[sites.image_dispatch][:3] == (CARD_REQUEST, JOB, mipu.image_event | 1)
        assert checkpoints[mipu.image_event][:2] == (CARD_REQUEST, JOB)
        assert scheduler_writes[0] == (sites.release_ports, port_claims, 2, start['port_claims'][0], 0)
        assert (sites.release_index, active_jobs, 2, 1, 0) in scheduler_writes
        assert request_clears == [(clear_request_pc, bank + 0x28, 4, packet, 0)]
        assert not any(end['record']) and not any(end['port_claims']) and end['active_jobs'] == 0
        set_calls = [(args[0], args[1]) for _, service, args, _ in flags.calls[first:] if service == SET]
        assert set_calls[-3:] == [(idle_handle, 2), (companion, 0x200), (idle_handle, 1)]
        assert flags.bits(companion) == 0x200
        assert [change[1:] for change in image_flags] == [(companion_pattern, 4, 0, 0x200)]

    return {'card': card, 'frame': CTX, 'input_job': JOB, 'iip_job': job, 'request_bank': bank,
            'ownership_before_after': (held_before, held_after), 'scheduler_before_after': (start, end),
            'mailbox': message, 'fixture_writes': stimuli, 'channels_raw': channels,
            'job_wait': job_wait, 'job_after_channel_irq': job_ack,
            'idle_wait': idle_wait, 'idle_after_irq': idle_ack, 'clock_checkpoint': TICK,
            'companion_group': (reg.handler_context + 0x1c, companion, flags.object(companion)),
            'companion_bits': flags.bits(companion), 'companion_writes': image_flags,
            'pc_registers_r0_r1_r2_r4_r8_lr': list(checkpoints.items()),
            'wait_and_flag_calls': flags.calls[first:], 'scheduler_writes': scheduler_writes,
            'request_pointer_clear': request_clears, 'watched_slot_request_and_pool_changes': slot_writes,
            'completion_mailbox_sends': extra_sends}


@contextmanager
def completion_fixture(data, version, *, prepare_card=build_card_slot, event_capacity=8):
    wait, reg, sites = SITES[version], REGISTRATION[version], F1[version]
    trace = WaitTrace(data, BUILDS[version][1])
    initialise(trace, reg)
    card = prepare_card(trace, version)
    flags = NativeFlags(trace, wait, event_capacity)
    bind_devices(trace, reg, MIPU[version])
    for address, length in wait.image_creators:
        trace.run(address, stop=address + length)
    clock = IMAGE[version]
    for address in (sites.shutdown_memory, clock.clock, 0x04281000, 0x24010000):
        ensure_page(trace, address)
    trace.cpu.reg_write(R0, clock.clock)
    trace.advance(*clock.init_timer)

    trace.native_mutex_fields = set()

    def legacy_mutex(cpu, pc, width, unused):
        if cpu.reg_read(R0) not in trace.native_mutex_fields:
            return_from_service(cpu, pc, width, unused)

    mutexes = dict.fromkeys((trace.s.copy - 0x2c, trace.s.copy - 0x32), legacy_mutex)
    with code_hooks(trace, {**dict.fromkeys(wait.ready_list_calls, return_from_service), **mutexes}):
        job, bank, driver = bind_iip_job(trace, version, wait)
        run_slice(trace, sites.lookup_driver)
        run_slice(trace, sites.register_idle_irq, regs=((R4, SCHEDULER),))
        trace.run(sites.register_completion)
        assert word(trace, SCHEDULER + 0x18) == sites.translate_event | 1
        run_slice(trace, sites.load_idle_group)
        trace.run(sites.create_idle_group, *registers(trace.cpu, R0, R1))
        yield trace, flags, card, job, bank, driver


def run_case(data, version, missing):
    with completion_fixture(data, version) as (trace, flags, card, job, bank, driver):
        message, stimuli = deliver_card_request(trace, version, SITES[version], card, bank)
        return exercise(trace, version, flags, card, job, bank, driver, message, stimuli, missing)


def inspect_completion(data, version):
    complete = run_case(data, version, False)
    incomplete = run_case(data, version, True)
    for field in ('card', 'frame', 'input_job', 'iip_job', 'request_bank', 'mailbox', 'job_wait'):
        assert complete[field] == incomplete[field], field
    assert complete['scheduler_before_after'][0] == incomplete['scheduler_before_after'][0]
    return {'source_sha256': BUILDS[version][0], 'load_base': BASE, 'all_channels': complete,
            'missing_channel_0x38': incomplete}
