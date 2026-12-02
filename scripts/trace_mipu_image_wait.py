"""Replay the source of image flag 0x2 and the original caller of its wait."""

from typing import NamedTuple

from unicorn.arm_const import UC_ARM_REG_R9 as R9

from analyze_frame_producer import BASE, BUILDS
from trace_card_format import ALLOCATOR
from trace_mipu_wait import (
    CTX, IIP, IRQ_STACK, JOB, LR, MIPU, R0, R1, R2, R3, R4, R5, RAM, REGISTRATION,
    SET, SITES, SP, STACK, STOP, TASK, TIMEOUT, WAIT, NativeFlags, WaitTrace,
    activate_irq, bind_devices, bind_worker, build_card_slot, code_hooks, ensure_page,
    fixture_word, initialise, install, registers, resume, return_from_service, watch_writes, word,
)


class ImageSites(NamedTuple):
    caller: int
    wait_return: int
    poll8_return: int
    finite_wait: int
    mode_record: int
    mode_stores: tuple
    notify_group: int
    command_lists: int
    clock: int
    init_timer: tuple
    expire_timers: tuple


class AuxSites(NamedTuple):
    register_image: tuple
    register_scheduler: int
    register_aux: tuple
    init_job: tuple
    job: int
    init_device: tuple
    lookup_device: tuple
    bind_irq: int
    load_callback: tuple
    build_packet: int
    send: int
    receive: int
    activate: int
    enable_status: tuple
    irq_dispatch: int
    dispatch_request: int
    image_handler: int
    set_flag2: int


IMAGE = {
    'C1.70': ImageSites(
        0x103d2c52, 0x103d2ebc, 0x1026605e, 0x10266070, 0xc1864cd0, (0x103d2ec8, 0x103d2ed0),
        0xc237a774, 0xc237a874, 0xc18ad870, (0x10105288, 0x101052a8), (0x10105658, 0x101056dc)),
    'C1.62': ImageSites(
        0x103d1e22, 0x103d208c, 0x10265f22, 0x10265f34, 0xc1864858, (0x103d2098, 0x103d20a0),
        0xc2377af4, 0xc2377bf4, 0xc18aadf0, (0x10105254, 0x10105274), (0x10105624, 0x101056a8)),
}
AUX = {
    'C1.70': AuxSites(
        (0x1026400c, 0x10264024), 0x102e47e8, (0x1038b17a, 0x1038b180),
        (0x1038abc0, 0x103b741a), 0xc1d52600, (0x103bf5fa, 0x103bf60c), (0x1038b050, 0x1038b068),
        0x103b764e, (0x10265d36, 0x10265d3a), 0x102bd486, 0x101048dc, 0x102e4696, 0x103b769e,
        (0x102bd74e, 0x102bd7ae), 0x103bf5a6, 0x102e6a14, 0x10263d4c, 0x10263dc0),
    'C1.62': AuxSites(
        (0x10263ed0, 0x10263ee8), 0x102e44dc, (0x1038a466, 0x1038a46c),
        (0x10389eac, 0x103b66be), 0xc1d4fb80, (0x103be85e, 0x103be870), (0x1038a33c, 0x1038a354),
        0x103b68f2, (0x10265bfa, 0x10265bfe), 0x102bd0d2, 0x101048a8, 0x102e438a, 0x103b6942,
        (0x102bd39a, 0x102bd3fa), 0x103be80a, 0x102e6708, 0x10263c10, 0x10263c84),
}
MODE, AUX_MODE, AUX_INDEX, AUX_EVENT = 0x10, 0x0a, 8, 0x42193081


def run_slice(trace, bounds, *args, **kwargs):
    trace.run(bounds[0], *args, stop=bounds[1], **kwargs)


def arm_source(trace, version, wait, aux, card):
    # Execute the startup registrations, including the native device lookup
    # and creation of the auxiliary job's own event group.
    jobs = word(trace, wait.iip_init + 0x3fc)
    request_cell = jobs + 0x910 + AUX_INDEX * 0x30 + 0x28
    for address in (jobs, request_cell, aux.job, 0x20100000, 0x20102000, 0x20104000,
                    0x24010000, 0x04280000, 0x04281000):
        ensure_page(trace, address)
    run_slice(trace, aux.register_image)
    trace.run(aux.register_scheduler)
    run_slice(trace, aux.register_aux)
    run_slice(trace, aux.init_job, regs=((R4, AUX_INDEX), (R5, jobs)))
    assert word(trace, jobs + 4 * AUX_INDEX) == aux.job
    run_slice(trace, aux.init_device)
    trace.run(aux.bind_irq, aux.job)

    # A minimal tile-control fixture accompanies the native card slot. The
    # existing card builder supplied JOB+0x738 and the selected planes.
    controls = RAM + 0xc400
    trace.put(JOB + 0x788, 'I', controls)
    trace.put(JOB + 0x7e8, 'I', CTX)
    trace.put(controls, 'I', controls + 0x200)
    trace.put(controls + 0x144, '2I', 1, 1)
    trace.put(controls + 0x204, 'I', controls + 0x280)
    trace.put(controls + 0x280, 'I', controls + 0x300)
    trace.put(controls + 0x320, 'H', 0x0c0c)
    run_slice(trace, aux.load_callback)
    callback = trace.cpu.reg_read(R2)
    trace.run(aux.build_packet, AUX_MODE, JOB, callback, stop=aux.send)
    send_args = registers(trace.cpu, R0, R1, R2, R3)
    request = send_args[1]
    packet = trace.unpack(request, '9I')
    config = packet[5]
    assert packet[:8] == (0, 2, request, callback, AUX_EVENT, config, JOB, 1000)
    assert trace.unpack(config + 4, '2I') == (aux.image_handler | 1,) * 2
    assert word(trace, config + 0x3c) == card['list']
    assert word(trace, JOB + 0x738) == card['slot']

    # Release the claims from the deterministic terminal probe. The packet
    # and port data still come from the firmware. Model one mailbox delivery,
    # then execute the native allocator and binder up to task activation.
    claims = word(trace, ALLOCATOR[version] + 0x428)
    probe_claims = trace.unpack(claims, '19H')
    assert any(probe_claims)
    idle_claims = (0,) * 19
    trace.put(claims, '19H', *idle_claims)
    run_slice(trace, aux.lookup_device)
    for register, value in ((R0, request), (SP, STACK), (LR, STOP | 1)):
        trace.cpu.reg_write(register, value)
    trace.cpu.ctl_flush_tb()
    with watch_writes(trace, ((request_cell, 4), (aux.job + 0x3c, 4))) as binding:
        resume(trace, aux.receive, aux.activate, count=100_000)
    assert registers(trace.cpu, R0, R1) == (aux.job, 4)
    assert word(trace, request_cell) == request
    assert word(trace, aux.job + 0x3c) == card['list']
    run_slice(trace, aux.enable_status, AUX_MODE, callback)
    assert word(trace, 0xc1809514) == 0x4045
    return {'request': request, 'config': config, 'request_cell': request_cell,
            'packet': packet, 'send': (aux.send, send_args), 'receive': (aux.receive, request),
            'activation_boundary': (aux.activate, aux.job, 4), 'binding_writes': binding,
            'fixture_port_claim_reset': (claims, probe_claims, idle_claims),
            'receiver_port_claims': trace.unpack(claims, '19H')}


def post_iip(trace, aux, flags, handle, group_address, source, version, mmio):
    points = {}
    sites = (aux.irq_dispatch, aux.dispatch_request, aux.image_handler, aux.set_flag2)

    def capture(cpu, address, width, unused):
        points[address] = registers(cpu, R0, R1, R2)

    first = len(flags.calls)
    before = flags.bits(handle)
    handler_status = REGISTRATION[version].handler_context + 0x18
    status_before = word(trace, handler_status)
    with code_hooks(trace, dict.fromkeys(sites, capture)), \
            watch_writes(trace, ((handler_status, 4),)) as status_writes:
        for address, value in ((0x20100018, 0), (0x2010001c, 0), (0x20100020, 4)):
            fixture_word(trace, mmio, ['IIP IRQ'], address, value)
        trace.on_irq_stack(IIP[version].irq)
    assert points[aux.irq_dispatch][:2] == (0x41051003, 1)
    assert points[aux.dispatch_request] == (1, source['request'], 0)
    assert points[aux.image_handler][:2] == (AUX_EVENT, 1)
    assert points[aux.set_flag2][:2] == (group_address, 2)
    calls = [(args[0], args[1]) for _, service, args, _ in flags.calls[first:] if service == SET]
    assert [mask for target, mask in calls if target == handle] == [2, 0x20]
    assert flags.bits(handle) == before | 0x22
    assert word(trace, handler_status) == 1
    return {'path': [(pc, points[pc]) for pc in sites], 'set_calls': calls,
            'before_after': (before, flags.bits(handle)),
            'handler_status': (handler_status, status_before, word(trace, handler_status)),
            'handler_status_changes': status_writes}


def expire(trace, image, deadline):
    trace.put(image.clock + 8, '2I', deadline & 0xffffffff, deadline >> 32)
    trace.cpu.reg_write(R9, image.clock)
    trace.cpu.reg_write(SP, IRQ_STACK)
    trace.advance(*image.expire_timers)


def run_caller(trace, wait, image, flags, handle, timing, inject_iip):
    cpu = trace.cpu
    if timing == 'after_poll':
        trace.run(image.caller, 1, stop=image.poll8_return)
        assert cpu.reg_read(R0) == 1
        context = cpu.context_save()
        inject_iip()
        cpu.context_restore(context)
        trace.advance(image.poll8_return, STOP, thumb=True)
        return None
    if timing not in ('parked', 'timeout'):
        trace.run(image.caller, 1)
        return None

    trace.run(image.caller, 1, stop=image.finite_wait)
    trace.advance(image.finite_wait, wait.parked, thumb=True)
    context = cpu.context_save()
    group = flags.object(handle)
    result = word(trace, TASK + 0x40)
    timer = image.clock + 0x18
    start, = trace.unpack(image.clock + 8, 'Q')
    deadline, = trace.unpack(TASK + 0x60, 'Q')

    def wait_state():
        return (flags.bits(handle), *trace.unpack(TASK + 0x2b, 'B'),
                word(trace, result), word(trace, group), word(trace, timer))

    parked = wait_state()
    assert parked == (flags.bits(handle), 2, TIMEOUT, TASK, TASK + 0x58)
    assert deadline == start + 1000
    trace.on_irq_stack(wait.unlock, wait.lock, thumb=False)
    before_deadline = None
    with watch_writes(trace, ((result, 4),)) as result_writes:
        if timing == 'parked':
            inject_iip()
        else:
            expire(trace, image, deadline - 1)
            before_deadline = wait_state()
            assert before_deadline == parked
            expire(trace, image, deadline)
    resumed = wait_state()
    assert resumed == (flags.bits(handle), 1, 0 if timing == 'parked' else TIMEOUT, group, timer)
    assert [change[3:] for change in result_writes] == ([(TIMEOUT, 0)] if timing == 'parked' else [])
    cpu.context_restore(context)
    trace.advance(wait.restore_wait, STOP)
    return {'task': TASK, 'result_word': result, 'start_tick': start, 'deadline': deadline,
            'parked_state': parked, 'before_deadline': before_deadline, 'resumed_state': resumed,
            'result_writes': result_writes}


def exercise(trace, version, flags, card, source, request_range, timing, with_mipu, mmio):
    wait, image, aux = SITES[version], IMAGE[version], AUX[version]
    reg, mipu = REGISTRATION[version], MIPU[version]
    group_address = reg.handler_context + 0x48
    handle = word(trace, group_address)
    companion = word(trace, reg.handler_context + 0x1c)
    initial = flags.bits(handle)
    first_call = len(flags.calls)
    wait_results, helper_results, mode_values, submit_hits = [], [], [], []
    source_result = None

    def wait_result(cpu, address, width, unused):
        status = cpu.reg_read(R0)
        _, _, args, _ = next(call for call in reversed(flags.calls) if call[1] == WAIT)
        wait_results.append((status, word(trace, args[3]) if status == 0 else None))

    def mode_store(cpu, address, width, unused):
        mode_values.append((address, *registers(cpu, R4, R0)))

    def inject_iip():
        nonlocal source_result
        source_result = post_iip(trace, aux, flags, handle, group_address, source, version, mmio)

    hooks = {trace.s.clear + 0x174: wait_result,
             image.wait_return: lambda cpu, *_: helper_results.append(cpu.reg_read(R0)),
             **dict.fromkeys(image.mode_stores, mode_store)}
    submission = (aux.build_packet, aux.send, aux.receive, aux.activate, wait.copy_request, wait.submit_request)
    hooks.update(dict.fromkeys(submission, lambda cpu, address, *_: submit_hits.append(address)))
    pattern = flags.object(handle) + 0x14
    with code_hooks(trace, hooks), watch_writes(trace, request_range) as request_changes, \
            watch_writes(trace, ((pattern, 4), (image.mode_record + 4, 2))) as changes:
        if with_mipu:
            start = len(flags.calls)
            fixture_word(trace, mmio, ['MIPU IRQ'], 0x20380024, 0x1000)
            trace.on_irq_stack(mipu.irq[0])
            assert [(selector, args[:2]) for _, selector, args, _ in flags.calls[start:]] == [
                (SET, (companion, 0x400000)), (SET, (handle, 8))]
        if timing == 'before_caller':
            inject_iip()
        parked = run_caller(trace, wait, image, flags, handle, timing, inject_iip)
    if source_result:
        before, after = source_result['before_after']
        assert [(old, new) for _, address, _, old, new in changes if address == pattern and new & 2][:2] == [
            (before, before | 2), (before | 2, after)]

    calls = [(service, args, limit) for _, service, args, limit in flags.calls[first_call:]]
    wait_calls = [(args, limit) for service, args, limit in calls if service == WAIT]
    assert len(wait_calls) == len(wait_results)
    assert all(args[0] == handle and args[2] == 0 for args, _ in wait_calls)
    waits = [(args[1], limit, *result) for (args, limit), result in zip(wait_calls, wait_results)]
    assert all(status != 0 or pattern & mask == mask for mask, _, status, pattern in waits)
    assert trace.cpu.reg_read(R0) == 1
    assert mode_values == [(image.mode_stores[0], image.mode_record, 2),
                           (image.mode_stores[1], image.mode_record, MODE)]
    assert [(args[0], args[1]) for service, args, _ in calls[-2:] if service == SET] == [
        (word(trace, image.notify_group), 0x8000), (handle, 0x10)]
    assert trace.unpack(image.mode_record + 4, '2B') == (2, MODE)
    assert not submit_hits and not request_changes
    assert word(trace, source['request_cell']) == source['request']
    assert word(trace, JOB + 0x738) == word(trace, CTX + 0xa8) == card['slot']
    assert trace.unpack(card['slot'] + 0x2c, '2I') == card['planes']
    return {'bits_initial': initial, 'bits_final': flags.bits(handle), 'waits': waits,
            'helper_results': helper_results, 'function_result': trace.cpu.reg_read(R0),
            'parked': parked, 'irq_iip': source_result, 'mode_stores': mode_values,
            'flag_and_mode_changes': changes, 'submission_hits': submit_hits, 'request_slot_changes': request_changes}


def run_case(data, version, with_mipu, timing, replay_retained=False):
    wait, image, aux = SITES[version], IMAGE[version], AUX[version]
    reg, mipu = REGISTRATION[version], MIPU[version]
    trace = WaitTrace(data, BUILDS[version][1])
    initialise(trace, reg)
    card = build_card_slot(trace, version)
    flags = NativeFlags(trace, wait)
    bind_devices(trace, reg, mipu)
    activate_irq(trace, mipu, 0)
    task = bind_worker(trace, reg, mipu, 0)
    mmio = []
    install(trace, reg, mipu, 0, task, ['MIPU registration'], mmio)
    for address, length in wait.image_creators:
        trace.run(address, stop=address + length)
    group = reg.handler_context + 0x48
    handle = word(trace, group)
    assert flags.bits(handle) == 0
    mutexes = (trace.s.copy - 0x2c, trace.s.copy - 0x32)
    with code_hooks(trace, dict.fromkeys((*wait.ready_list_calls, *mutexes), return_from_service)):
        source = arm_source(trace, version, wait, aux, card)
        for address in (image.mode_record, image.command_lists, image.notify_group, image.clock):
            ensure_page(trace, address)
        trace.put(image.mode_record + 2, 'B', MODE)
        trace.put(reg.handler_context + 0x10, 'B', 0x10)
        trace.run(trace.s.clear + 0x4e, image.notify_group, 0)
        trace.cpu.reg_write(R0, image.clock)
        trace.advance(*image.init_timer)
        nodes, node_count = trace.unpack(card['list'], 'IB')
        request_range = (
            (source['request'], 0x24), (source['config'], 0x44), (source['request_cell'], 4),
            (aux.job, 0x44), (JOB, 0x7f0), (CTX, JOB - CTX), (card['list'], 8), (nodes, node_count * 16),
            *(area for area in card['ranges'] if area[0] != CTX + 0xa8),
        )
        result = exercise(trace, version, flags, card, source, request_range, timing, with_mipu, mmio)
        retained = None
        if replay_retained:
            retained = exercise(trace, version, flags, card, source, request_range, 'timeout', False, mmio)
    return {'group': (group, handle, flags.object(handle)), 'card': card, 'frame': CTX,
            'job_input': JOB, 'aux_job': aux.job, 'aux_group': word(trace, aux.job + 0x2c),
            'aux_source_request': source, 'result': result, 'retained_flags': retained, 'fixture_writes': mmio}


def inspect_followup(data, version):
    # Check observations from the original services. After setup the
    # firmware alone changes event patterns, wait results and slot fields.
    cases = (
        ('no_irqs', False, None, [(2, 0, TIMEOUT), (8, 0, TIMEOUT)], 0, 0x10),
        ('only_mipu', True, 'timeout', [(2, 0, TIMEOUT), (8, 0, 0), (2, 1000, TIMEOUT)], 0, 0x18),
        ('only_iip', False, 'before_caller', [(2, 0, 0)], 1, 0x32),
        ('both_before_caller', True, 'before_caller', [(2, 0, 0)], 1, 0x3a),
        ('iip_after_poll_before_parking', True, 'after_poll', [(2, 0, TIMEOUT), (8, 0, 0), (2, 1000, 0)], 1, 0x3a),
        ('iip_after_parking', True, 'parked', [(2, 0, TIMEOUT), (8, 0, 0), (2, 1000, 0)], 1, 0x3a),
    )
    reports = {}
    for name, with_mipu, timing, waits, helper, bits in cases:
        report = run_case(data, version, with_mipu, timing, replay_retained=name == 'only_mipu')
        result = report['result']
        assert result['bits_initial'] == 0 and result['bits_final'] == bits
        assert [row[:3] for row in result['waits']] == waits, (name, result['waits'])
        assert result['helper_results'] == [helper]
        assert bool(result['parked']) == (timing in ('parked', 'timeout'))
        assert report['group'][1] != report['aux_group']
        retained = report['retained_flags']
        if retained:
            assert retained['bits_initial'] == retained['bits_final'] == 0x18
            assert [row[:3] for row in retained['waits']] == waits
            assert retained['parked'] and retained['helper_results'] == [0] and retained['irq_iip'] is None
        reports[name] = report
    return {'source_sha256': BUILDS[version][0], 'load_base': BASE, 'cases': reports}
