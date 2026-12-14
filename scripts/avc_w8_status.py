"""Trace the stock MIPU IRQ status-to-refill-gate path with supplied MMIO words."""

import argparse
import hashlib
import json
from pathlib import Path
from typing import NamedTuple

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

from analyze_frame_producer import BASE, BUILDS, load_master
from trace_frame_identity import code_hooks, return_from_service
from trace_mipu_registration import (
    MIPU, PC, R0, R1, R2, RAW_MESSAGE, RAW_SLOTS, STATE, SITES,
    activate_irq, bind_devices, bind_worker, format_hex, initialise, install, registers,
)
from trace_mipu_wait import R5, WaitTrace, word


STATUS = (0x20380024, 0x203c0024)
IRQ_CONTROL = 0xc1801ecc
RAW_MASK = 0x1402
FLAGS = (0x400000, 8)


class Route(NamedTuple):
    read: int
    acknowledge: tuple
    bit_test: int
    latch: int
    predicate: int
    irq_bind: int


ROUTES = {
    'C1.62': Route(0x1036e3bc, (0x1036b300, 0x1036b2c8),
                   0x102647ee, 0x102647f4, 0x10269e98, 0x1036b34c),
    'C1.70': Route(0x1036ebb8, (0x1036bafc, 0x1036bac4),
                   0x1026492a, 0x10264930, 0x10269fd4, 0x1036bb48),
}


class Case(NamedTuple):
    name: str
    status: int
    gate: int
    flags: tuple = ()
    countdown: int = 0
    counter: int = 0
    raw_mask: int = RAW_MASK
    channel: int = 0
    peer_status: int = 0
    dispatched: bool = True
    irq_control: int = 0
    irq_class: int = 0


CASES = (
    Case('no_status', 0, 0, dispatched=False),
    Case('frame_done', 0x1000, 0, FLAGS),
    Case('frame_done_counter_wrap', 0x1000, 0, FLAGS, counter=0xffffffff),
    Case('frame_done_countdown', 0x1000, 0, (8,), countdown=2),
    Case('bit10_alone', 0x400, 1, countdown=2),
    Case('both_bits', 0x1400, 1, FLAGS),
    Case('both_bits_countdown', 0x1400, 1, (8,), countdown=2),
    Case('companion_flag_is_not_raw_bit10', 0x400000, 0, dispatched=False, irq_class=1),
    Case('bit10_masked_out_alone', 0x400, 0, raw_mask=0x1000, dispatched=False),
    Case('intersection_passes_whole_status', 0x1400, 1, FLAGS, raw_mask=0x1000),
    Case('bit10_on_other_register', 0x1000, 0, FLAGS, peer_status=0x400),
    Case('peer_channel_bit10', 0x400, 1, channel=1, peer_status=0x1000),
    Case('class2_filters_bit10_without_bit1', 0x400, 0, dispatched=False,
         irq_control=1, irq_class=2),
    Case('class2_bit1_preserves_bit10', 0x402, 1, irq_control=1, irq_class=2),
)


def inspect_status(data, build):
    """Return isolated diagnostic observations, not live model or silicon status."""
    sha, master_sites = BUILDS[build]
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError(f'{build}: unsupported master image')
    reg, mipu, route = SITES[build], MIPU[build], ROUTES[build]
    trace = WaitTrace(data, master_sites)
    initialise(trace, reg)
    bind_devices(trace, reg, mipu)
    phase, setup_fixtures = ['setup'], []
    requests = []
    for channel in range(2):
        activate_irq(trace, mipu, channel)
        task = bind_worker(trace, reg, mipu, channel)
        requests.append(install(trace, reg, mipu, channel, task, phase, setup_fixtures))
        assert word(trace, RAW_SLOTS[channel]) == mipu.image_event | 1
    assert trace.unpack(IRQ_CONTROL, '2B') == (0, 0)

    ctx = reg.handler_context
    gate, countdown = ctx + 0x8c, ctx + 0xc0
    assert mipu.counter == ctx + 0xa4
    cpu = trace.cpu
    rows = []
    mmio, dispatch, handler, writes, flags, tested = [], [], [], [], [], []

    def mmio_read(uc, access, address, width, value, unused):
        assert width == 4
        mmio.append(('read', uc.reg_read(PC), address, word(trace, address)))

    def mmio_write(uc, access, address, width, value, unused):
        assert width == 4
        mmio.append(('writeback', uc.reg_read(PC), address, value))

    def gate_write(uc, access, address, width, value, unused):
        assert width == 4 and address == gate
        writes.append((uc.reg_read(PC), address, value))

    def on_handler(uc, address, width, unused):
        handler.append(registers(uc, R0, R1, R2))

    def on_dispatch(uc, address, width, unused):
        dispatch.append((address, *registers(uc, R0, R1)))

    def on_flags(uc, address, width, unused):
        flags.append(registers(uc, R0, R1))

    def on_bit_test(uc, address, width, unused):
        tested.append(address)

    for address in STATUS:
        cpu.hook_add(UC_HOOK_MEM_READ, mmio_read, begin=address, end=address + 3)
        cpu.hook_add(UC_HOOK_MEM_WRITE, mmio_write, begin=address, end=address + 3)
    cpu.hook_add(UC_HOOK_MEM_WRITE, gate_write, begin=gate, end=gate + 3)
    callbacks = {mipu.image_event: on_handler, trace.s.clear + 0x98: on_flags,
                 route.bit_test: on_bit_test, mipu.event_service: return_from_service}
    lower_callbacks = tuple(word(trace, IRQ_CONTROL + 8 + 4 * ch) & ~1 for ch in range(2))
    callbacks.update(dict.fromkeys(lower_callbacks, on_dispatch))
    flag_objects = {0x400000: ctx + 0x1c, 8: ctx + 0x48}
    with code_hooks(trace, callbacks):
        for case in CASES:
            for observations in (mmio, dispatch, handler, writes, flags, tested):
                observations.clear()
            address, peer = STATUS[case.channel], STATUS[1 - case.channel]
            mask = STATE + 0x18 + case.channel * 4
            trace.put(address, 'I', case.status)
            trace.put(peer, 'I', case.peer_status)
            trace.put(mask, 'I', case.raw_mask)
            trace.put(IRQ_CONTROL + case.channel, 'B', case.irq_control)
            trace.put(mipu.counter, 'I', case.counter)
            trace.put(countdown, 'I', case.countdown)
            trace.put(gate, 'I', 0)
            trace.on_irq_stack(mipu.irq[case.channel])

            assert mmio == [('read', route.read, address, case.status),
                            ('writeback', route.acknowledge[case.channel], address, case.status)], case
            assert dispatch == [(lower_callbacks[case.channel], case.irq_class, case.status)], case
            expected_handler = [(RAW_MESSAGE, case.status, mipu.image_event | 1)] if case.dispatched else []
            assert handler == expected_handler and tested == [route.bit_test] * case.dispatched, case
            assert writes == [(route.latch, gate, 1)] * case.gate and word(trace, gate) == case.gate, case
            image_flags = tuple((obj, bits) for obj, bits in flags if obj in flag_objects.values())
            assert image_flags == tuple((flag_objects[bits], bits) for bits in case.flags), case
            counter_after = word(trace, mipu.counter)
            countdown_after = word(trace, countdown)
            assert counter_after == (case.counter + (0x400000 in case.flags)) & 0xffffffff, case
            assert countdown_after == case.countdown - (case.countdown > 0 and 8 in case.flags), case

            # Run the two native predicate instructions only. Do not execute
            # its queue, bank update or descriptor release paths in this probe.
            successor = route.predicate + (4 if case.gate else 0x32)
            trace.run(route.predicate, stop=successor, regs=((R5, ctx + 0x80),))
            assert cpu.reg_read(R0) == case.gate, case
            rows.append(dict(name=case.name, channel=case.channel, peer_status=case.peer_status,
                             raw_mask=case.raw_mask, mmio=list(mmio), irq_control=case.irq_control,
                             irq_dispatch=list(dispatch), raw_callback=list(handler),
                             event_wrapper_arguments=list(flags), gate_writes=list(writes),
                             counter=(case.counter, counter_after), countdown=(case.countdown, countdown_after),
                             predicate=(route.predicate, successor, case.gate)))
            trace.put(mask, 'I', RAW_MASK)
            trace.put(IRQ_CONTROL + case.channel, 'B', 0)

    return dict(result='PASS', build=build, source_sha256=sha, load_base=BASE,
                irq_ids=(0x63, 0x64), irq_entries=mipu.irq, route=route._asdict(),
                raw_callback_setup=requests, raw_callback_setup_fixtures=setup_fixtures, gate=gate,
                controls=rows, limits='Both MMIO status words and selected RAM state are supplied. '
                'RTOS flag-setting service returns without scheduling. This checks the stock ISR, '
                'image handler and guard, not a device event, active movie, bank refill or release.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    print(json.dumps(format_hex(inspect_status(load_master(args.master, args.build), args.build)), indent=2))
