"""Trace native MIPU raw-event registration and delivery on verified local masters."""

import argparse
import json
from pathlib import Path
from typing import NamedTuple

from unicorn import (UC_ARCH_ARM, UC_ERR_FETCH_UNMAPPED, UC_HOOK_MEM_READ,
                     UC_HOOK_MEM_WRITE, UC_MODE_THUMB, UC_PROT_EXEC, UC_PROT_READ,
                     Uc, UcError)
from unicorn.arm_const import (UC_ARM_REG_LR as LR, UC_ARM_REG_PC as PC,
                               UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1,
                               UC_ARM_REG_R2 as R2, UC_ARM_REG_R3 as R3,
                               UC_ARM_REG_R4 as R4, UC_ARM_REG_SP as SP)

from analyze_frame_producer import BASE, BUILDS, RAM, STACK, STOP, Trace, load_master
from trace_card_format import ensure_page
from trace_frame_identity import MIPU, code_hooks, return_from_service


class RegistrationSites(NamedTuple):
    startup_source: int
    startup_length: int
    device_binding: int
    device_lookup: int
    default_setup: int
    task_setup: int
    task_constructor: int
    task_receive: int
    caller: int
    producer: int
    request_base: int
    configuration: int
    os_send: int
    os_receive: int
    workers: tuple
    stores: tuple
    handler_context: int
    waiter: int


SITES = {
    'C1.70': RegistrationSites(
        0x123a1c14, 0xaedb8, 0x1036bb30, 0x103a2884, 0x102e7dc8,
        0x102e7d74, 0x103d64f4, 0x103d64d4,
        0x10265cfc, 0x102c176c, 0xc2379558, 0xc235ef94, 0x101048dc, 0x1010471c,
        (0x102e7c78, 0x102e7b6c), (0x102e7d22, 0x102e7bfa), 0xc18647bc, 0x10266050),
    'C1.62': RegistrationSites(
        0x123891d4, 0xac338, 0x1036b334, 0x103a1b58, 0x102e7abc,
        0x102e7a68, 0x103d56c4, 0x103d56a4,
        0x10265bc0, 0x102c13b8, 0xc23768d8, 0xc235c354, 0x101048a8, 0x101046e8,
        (0x102e796c, 0x102e7860), (0x102e7a16, 0x102e78ee), 0xc1864344, 0x10265f14),
}
STATE = 0xc18095cc
RAW_SLOTS = (STATE + 0x50, STATE + 0x54)
REQUEST_STRIDE = 0x8e8
COMMAND = 0x42190802
RAW_MESSAGE = 0x42190805


class RegistrationTrace(Trace):
    def __init__(self, data, sites):
        # Map only the master and stack initially. Run startup copies and
        # later clears with firmware instructions under the installed watch.
        self.s = sites
        self.cpu = cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        size = (len(data) + 4095) & ~4095
        cpu.mem_map(BASE, size)
        cpu.mem_write(BASE, data)
        cpu.mem_protect(BASE, size, UC_PROT_READ | UC_PROT_EXEC)
        cpu.mem_map(RAM, 0x10000)


def resume(trace, start, stop, count=5000):
    trace.cpu.emu_start(start | 1, stop, count=count)
    assert trace.cpu.reg_read(PC) == stop, hex(start)


def registers(cpu, *names):
    return tuple(cpu.reg_read(name) for name in names)


def watch_slots(trace, phase, writes, reads):
    def log_write(cpu, access, address, width, value, unused):
        if not any(address < slot + 4 and slot < address + width for slot in RAW_SLOTS):
            return
        old = int.from_bytes(cpu.mem_read(address, width), 'little')
        regs = registers(cpu, R0, R1, R2, R3, R4, SP, LR)
        writes.append({'phase': phase[0], 'origin': 'firmware', 'pc': cpu.reg_read(PC),
                       'address': address, 'width': width, 'old': old,
                       'new': value & ((1 << (width * 8)) - 1),
                       'registers': dict(zip(('r0', 'r1', 'r2', 'r3', 'r4', 'sp', 'lr'), regs))})

    def log_read(cpu, access, address, width, value, unused):
        if address in RAW_SLOTS:
            reads.append((phase[0], cpu.reg_read(PC), address, trace.unpack(address, 'I')[0]))

    # Include any wider store whose first byte precedes either pointer word.
    start, end = RAW_SLOTS[0] - 16, RAW_SLOTS[-1] + 3
    trace.cpu.hook_add(UC_HOOK_MEM_WRITE, log_write, begin=start, end=end)
    trace.cpu.hook_add(UC_HOOK_MEM_READ, log_read, begin=start, end=end)


def initialise(trace, sites):
    source, destination, length, routine = trace.unpack(0x10034000, '4I')
    assert (source, destination, length, routine) == (sites.startup_source, 0xc1800000,
                                                     sites.startup_length, 0x1002006c)
    trace.cpu.mem_map(destination, (length + 4095) & ~4095)
    for reg, value in ((R0, source), (R1, destination), (R2, length), (SP, STACK), (LR, STOP | 1)):
        trace.cpu.reg_write(reg, value)
    resume(trace, routine, STOP, count=1_000_000)
    assert trace.unpack(RAW_SLOTS[0], '2I') == (0, 0)
    return source, destination, length, routine


def fixture_word(trace, fixtures, phase, address, value):
    old, = trace.unpack(address, 'I')
    fixtures.append({'phase': phase[0], 'origin': 'fixture', 'address': address,
                     'old': old, 'new': value})
    trace.put(address, 'I', value)


def bind_worker(trace, sites, mipu, instance):
    # Keep the original task selection and worker-pointer store. The slices
    # omit task start, OS event, mutex and queue-object creation.
    start = sites.task_setup + 0x12 * instance
    trace.run(start, stop=sites.task_setup + 0xe + 0x10 * instance)
    task, worker, record = registers(trace.cpu, R0, R1, R2)
    assert (task, worker) == (mipu.event_object[instance], sites.workers[instance] | 1)
    ctor = sites.task_constructor
    trace.run(ctor, task, worker, record, stop=ctor + 0xe)
    resume(trace, ctor + 0x12, ctor + 0x18)
    assert trace.unpack(task + 0x24, 'I') == (worker,)
    return task


def install(trace, sites, mipu, instance, task, phase, fixtures):
    phase[0] = f'mipu{instance}: request producer'
    # The stock image caller loads the callback literal and selects instance 0.
    # Change only the selector in the independent instance-1 diagnostic.
    trace.run(sites.caller, stop=sites.caller + 4)
    assert trace.cpu.reg_read(R0) == 0
    if instance == 1:
        trace.cpu.reg_write(R0, instance)
    serializer = sites.producer + 0x28
    resume(trace, sites.caller + 4, serializer)

    # Omit the live image-configuration serializer. Preserve its caller's
    # registers and stack, and stop before the RTOS send executes.
    locks = {trace.s.copy - offset: return_from_service for offset in (0x2c, 0x32)}
    with code_hooks(trace, locks):
        resume(trace, serializer + 4, sites.os_send)
    queue, request = registers(trace.cpu, R0, R1)
    block = sites.request_base + REQUEST_STRIDE * instance
    assert request == block + 0x10
    assert trace.unpack(request, '7I') == (0, 2, request, mipu.image_event | 1, COMMAND,
                                           block + 0x2c, sites.configuration)

    # Deliver the actual packet as the OS receive output. Native code unwraps
    # its self pointer, loads the worker from the task object and calls it.
    phase[0] = f'mipu{instance}: OS receive output'
    trace.run(sites.task_receive, task, stop=sites.os_receive)
    receive_queue, output, return_address = registers(trace.cpu, R0, R1, LR)
    assert receive_queue == queue and STACK - 0x40 < output < STACK and return_address & 1
    fixture_word(trace, fixtures, phase, output, request)
    phase[0] = f'mipu{instance}: native worker registration'
    resume(trace, return_address & ~1, sites.stores[instance] + 2)
    assert trace.cpu.reg_read(R4) == request
    return {'instance': instance, 'selector': 'stock' if instance == 0 else 'fixture R0=1',
            'request': request, 'os_queue_handle_in_model': queue, 'worker_task': task,
            'worker_dispatch': sites.task_receive + 0x1c,
            'request_words': trace.unpack(request, '7I'), 'worker': sites.workers[instance]}


def run_irq(trace, mipu, instance, fixtures, raw_status, phase):
    status_register = 0x20380024 + (instance << 18)
    fixture_word(trace, fixtures, phase, status_register, raw_status)
    trace.run(mipu.irq[instance])


def activate_irq(trace, mipu, instance):
    device, = trace.unpack(STATE + 4 + 4 * instance, 'I')
    assert trace.unpack(device + 4, 'B') == (instance,)
    trace.run(mipu.setup, device, 0, 0, stop=mipu.setup + 0x48)
    ensure_page(trace, 0x20380024 + (instance << 18))


def exercise(trace, sites, mipu, instance, phase, fixtures):
    phase[0] = f'mipu{instance}: active IRQ setup'
    activate_irq(trace, mipu, instance)
    task = bind_worker(trace, sites, mipu, instance)

    phase[0] = f'mipu{instance}: absent registration'
    try:
        run_irq(trace, mipu, instance, fixtures, 0x1000, phase)
    except UcError as error:
        assert error.errno == UC_ERR_FETCH_UNMAPPED
        assert registers(trace.cpu, PC, R0, R1, R2) == (0, RAW_MESSAGE, 0x1000, 0)
    else:
        raise AssertionError('The unregistered active branch did not fault at address zero')

    request = install(trace, sites, mipu, instance, task, phase, fixtures)
    assert trace.unpack(RAW_SLOTS[instance], 'I') == (mipu.image_event | 1,)
    flags, kernel_calls, calls, contexts = [], [], [], []

    def handler(cpu, address, width, unused):
        calls.append(registers(cpu, R0, R1, R2))

    def context(cpu, address, width, unused):
        # PC immediately after the original image decoder loads its own R4.
        contexts.append(cpu.reg_read(R4))

    def event_wrapper(cpu, address, width, unused):
        flags.append(registers(cpu, R0, R1))

    def event_service(cpu, address, width, unused):
        # Record the handle loaded by the firmware and stop at the RTOS API.
        kernel_calls.append(registers(cpu, R0, R1))
        return_from_service(cpu, address, width, unused)

    counter, = trace.unpack(mipu.counter, 'I')
    counters = [counter]
    observations = ('masked status', 'before IIP completion', 'redelivery')
    hooks = {mipu.image_event: handler, mipu.image_event + 0xa: context,
             trace.s.clear + 0x98: event_wrapper, mipu.event_service: event_service}
    with code_hooks(trace, hooks):
        for label, status in zip(observations, (4, 0x1000, 0x1000)):
            phase[0] = f'mipu{instance}: {label}'
            run_irq(trace, mipu, instance, fixtures, status, phase)
            counters.append(trace.unpack(mipu.counter, 'I')[0])

    assert calls == [(RAW_MESSAGE, 0x1000, mipu.image_event | 1)] * 2
    assert contexts == [sites.handler_context] * 2
    assert counters == [counter, counter, counter + 1, counter + 2]
    assert flags == [(sites.handler_context + 0x1c, 0x400000),
                     (sites.handler_context + 0x48, 8)] * 2
    assert kernel_calls == [(0, 0x400000), (0, 8)] * 2
    return {'request': request, 'absent_target': 0, 'irq_handler_registers': calls,
            'own_image_context': contexts, 'notification_counter': counters,
            'event_wrapper_arguments': flags, 'event_os_arguments': kernel_calls}


def bind_devices(trace, sites, mipu):
    registry, = trace.unpack(sites.device_lookup + 8, 'I')
    ensure_page(trace, registry + 0x147 * 4)
    ensure_page(trace, registry + 0x148 * 4)
    ensure_page(trace, trace.s.alias_table + 0xc)  # No cache-address translation in the model.
    for task in mipu.event_object:
        for address in (task, task + 0x153):
            ensure_page(trace, address)
    for address in range(sites.request_base & ~4095,
                         sites.request_base + 2 * REQUEST_STRIDE, 4096):
        ensure_page(trace, address)
    trace.run(sites.device_binding, stop=sites.device_binding + 0x18)
    trace.run(sites.default_setup)
    trace.run(mipu.mask_setup)
    assert trace.unpack(STATE + 0x18, '2I') == (0x1402, 0x1402)
    assert trace.unpack(RAW_SLOTS[0], '2I') == (0, 0)
    return registry


def inspect(data, version):
    sites, mipu = SITES[version], MIPU[version]
    trace = RegistrationTrace(data, BUILDS[version][1])
    phase, writes, reads, fixtures = ['startup copy'], [], [], []
    watch_slots(trace, phase, writes, reads)
    scatter = initialise(trace, sites)
    phase[0] = 'native device binding and defaults'
    bind_devices(trace, sites, mipu)

    controls = [exercise(trace, sites, mipu, index, phase, fixtures) for index in range(2)]
    callback = mipu.image_event | 1
    assert [(row['pc'], row['address'], row['width'], row['old'], row['new']) for row in writes] == [
        (0x10020072, RAW_SLOTS[0], 4, 0, 0), (0x10020072, RAW_SLOTS[1], 4, 0, 0),
        (sites.stores[0], RAW_SLOTS[0], 4, 0, callback), (sites.stores[1], RAW_SLOTS[1], 4, 0, callback),
    ]
    assert [(pc, address, value) for _, pc, address, value in reads] == [
        (branch - 0xa, address, value)
        for branch, address in zip(mipu.raw_branch, RAW_SLOTS) for value in (0, callback, callback)
    ]

    phase[0] = 'image task wait arguments'
    trace.run(sites.waiter, stop=sites.waiter + 0xa)
    waiter_args = registers(trace.cpu, R0, R1, R2, R3)
    assert waiter_args == (sites.handler_context + 0x48, 8, 0, 0)
    return {'source_sha256': BUILDS[version][0], 'load_base': BASE, 'startup_copy': scatter,
            'raw_pointer_writes': writes, 'raw_pointer_reads': reads, 'fixture_writes': fixtures,
            'controls': controls, 'wait_call': (sites.waiter + 0xa, waiter_args),
            'ready_slot': 'BLOCKED at OS event delivery to a specific IIP job'}


def format_hex(value):
    if isinstance(value, dict):
        return {key: format_hex(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [format_hex(item) for item in value]
    return hex(value) if isinstance(value, int) else value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version', choices=SITES)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without Python optimization to keep trace assertions enabled')
    report = inspect(load_master(args.master, args.version), args.version)
    print(json.dumps(format_hex(report), indent=2))
    print(f'PASS {args.version} native MIPU registration and IRQ controls')


if __name__ == '__main__':
    main()
