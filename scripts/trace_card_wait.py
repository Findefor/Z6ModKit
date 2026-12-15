"""Trace the card caller's input-address guard through notification and timeout."""

from typing import NamedTuple

from unicorn.arm_const import UC_ARM_REG_R6 as R6

from analyze_frame_producer import BASE, BUILDS
from trace_iip_completion import (
    CARD_REQUEST, F1, IDLE_GROUP, IIP_F1, OMITTED_CHANNEL, completion_fixture, parked_wait, parsed_channels,
    post_irq, receive_card_packet, register_card_receiver, wait_state,
)
from trace_mipu_image_wait import IMAGE, expire
from trace_mipu_wait import (
    AVC, CLEAR, CPSR, CTX, LR, MIPU, R0, R1, R4, R5, R7, R8, RAM, REGISTRATION,
    SET, SITES, SP, STACK, STOP, TASK, TIMEOUT, code_hooks, ensure_page,
    registers, watch_writes, word,
)


class CallerSites(NamedTuple):
    entry: int
    input_job: int
    heap_registry: int
    slot_into_job: int
    load_record: int
    remember_input: int
    sender_call: int
    image_notify: int
    wait_call: int
    wait_return: int
    clear_event: int
    clear_input: int
    end_guard: int
    reader_base: int
    reader_compare: int
    reader_branch: int


CALLER = {
    'C1.70': CallerSites(
        0x1026a490, 0xc235f334, 0xc1f7cbac, 0x10264e98, 0x1026a4dc, 0x1026a52a, 0x1026a536,
        0x1026495e, 0x1026a548, 0x1026a54c, 0x1026a550, 0x1026a554, 0x1026a558,
        0x1026a048, 0x1026a072, 0x1026a07c),
    'C1.62': CallerSites(
        0x1026a354, 0xc235c6f4, 0xc1f7a12c, 0x10264d5c, 0x1026a3a0, 0x1026a3ee, 0x1026a3fa,
        0x10264822, 0x1026a40c, 0x1026a410, 0x1026a414, 0x1026a418, 0x1026a41c,
        0x10269f0c, 0x10269f36, 0x10269f40),
}
CARD_TASK, CARD_STACK, CALL_ARGUMENT = (RAM + n for n in (0x2900, 0xc000, 0xe800))
ACK, WAIT_TICKS, IDLE_TICK = 0x200, 1000, 500


def prepare_caller(trace, caller, state, frame=CTX, argument=CALL_ARGUMENT):
    for address in (caller.input_job, caller.input_job + 0x800, caller.heap_registry):
        ensure_page(trace, address)
    trace.put(argument + 0xc, 'I', frame)
    trace.put(CARD_TASK + 0x2b, 'B', 1)
    # Earlier static-input cases read state[0]. A live source pool has its
    # own subscriber, and must leave the static fallback untouched.
    if state is not None:
        trace.put(state, 'I', word(trace, frame + 0x94))
    # The caller derives this tile-control pointer from its task argument.
    tile = argument + 0x3ce0
    ensure_page(trace, tile)
    ensure_page(trace, tile + 0x321)
    trace.put(tile, 'I', tile + 0x200)
    trace.put(tile + 0x144, '2I', 1, 1)
    trace.put(tile + 0x204, 'I', tile + 0x280)
    trace.put(tile + 0x280, 'I', tile + 0x300)
    trace.put(tile + 0x320, 'H', 0x0c0c)


def select_task(trace, wait, task):
    trace.put(wait.current, 'I', task)
    trace.put(wait.current + 0x10, 'I', task)


def enter(trace, start, stop, stack, args):
    for register, value in zip((R0, R1), args):
        trace.cpu.reg_write(register, value)
    trace.cpu.reg_write(SP, stack)
    trace.cpu.reg_write(LR, STOP | 1)
    trace.advance(start, stop, thumb=True)


def reader_check(trace, caller, frame=CTX):
    # Execute just the reader's original base selection and comparison.
    # Preserve the live task context and leave its later submission out of this probe.
    cpu = trace.cpu
    context = cpu.context_save()
    try:
        cpu.reg_write(R4, frame)
        trace.advance(caller.reader_base, caller.reader_base + 6, thumb=True)
        trace.advance(caller.reader_compare, caller.reader_branch, thumb=True)
        source_y, remembered_y, base = registers(cpu, R0, R1, R6)
        equal = bool(cpu.reg_read(CPSR) & (1 << 30))
        return (caller.reader_branch, base + 0x68, source_y, remembered_y, equal)
    finally:
        cpu.context_restore(context)


def run_case(data, version, with_idle_irq):
    with completion_fixture(data, version) as fixture:
        return replay(fixture, version, with_idle_irq)


def replay(fixture, version, with_idle_irq, *, missing_channel=False, card_dispatch=None,
           receiver=None, reset_probe_claims=True):
    trace, flags, card, job, bank, driver = fixture
    caller, wait, reg = CALLER[version], SITES[version], REGISTRATION[version]
    f1, clock = F1[version], IMAGE[version]
    group_field = reg.handler_context + 0x1c
    handle = word(trace, group_field)
    object_base = group_field + 0x64
    field = object_base + 0x68
    frame = card_dispatch.frame if card_dispatch else CTX
    argument = card_dispatch.argument if card_dispatch else CALL_ARGUMENT
    prepare_caller(trace, caller, object_base, frame, argument)
    receiver = receiver or register_card_receiver(trace, version)
    cpu = trace.cpu
    job_bank = caller.input_job
    slot, planes = card['slot'], card['planes']
    source = word(trace, frame + 0x94)
    source_y = word(trace, source + 0x2c)
    pool = card['ranges'][1][0]
    assert source_y not in planes and source_y != 0
    assert (word(trace, field), flags.bits(handle), word(trace, pool + 0x78)) == (0, 0, 1)

    seen, extra_submissions = {}, []

    def observe(cpu, pc, width, unused):
        assert pc not in seen, hex(pc)
        seen[pc] = registers(cpu, R0, R1, R4, R5, R7, R8)

    def unexpected_send(cpu, pc, width, unused):
        extra_submissions.append(pc)

    dispatch_f1 = wait.iip_worker + 0x7a
    loaded_request = f1.request_load + 4
    image_callback = MIPU[version].image_event
    markers = (caller.slot_into_job, caller.load_record, caller.remember_input, caller.sender_call, caller.wait_call,
               caller.wait_return, caller.clear_event, caller.clear_input, caller.end_guard, dispatch_f1,
               loaded_request, f1.completion_call, image_callback, caller.image_notify)
    pattern = flags.object(handle) + 0x14
    shared_writes = ((field, 4), (pattern, 4))
    notified = with_idle_irq and not missing_channel
    card_return = card_dispatch.return_pc if card_dispatch else STOP
    idle_wait = None
    first_flag_call = len(flags.calls)
    with code_hooks(trace, dict.fromkeys(markers, observe)), watch_writes(trace, shared_writes) as writes, \
            watch_writes(trace, card['ranges']) as slot_writes:
        idle_cpu = cpu.context_save()
        select_task(trace, wait, CARD_TASK)
        if card_dispatch:
            card_dispatch.begin(caller.entry)
            trace.advance(caller.entry, reg.os_send, thumb=True)
        else:
            enter(trace, caller.entry, reg.os_send, CARD_STACK, (argument,))
        queue, packet, sender_return = registers(cpu, R0, R1, LR)
        assert sender_return & 1 and packet == job_bank + 0x790
        assert seen[caller.slot_into_job][:2] == (slot, job_bank + 4)
        assert seen[caller.remember_input][0] == source_y
        assert seen[caller.remember_input][2:4] == (frame, object_base)
        assert seen[caller.sender_call][1] == job_bank
        assert word(trace, job_bank + 0x738) == slot and word(trace, job_bank + 0x7e8) == frame
        assert word(trace, pool + 0x78) == 0
        assert any(row[1:] == (pool + 0x78, 4, 1, 0) for row in slot_writes)
        before_wait_changes = tuple(slot_writes)
        # Retiring the pool's only queued slot clears its head, tail and
        # count. With a populated pool the original list also updates +0x84.
        expected_offsets = card.get('release_offsets', (0x70, 0x74, 0x78))
        assert [(addr - pool, size) for _, addr, size, _, _ in before_wait_changes] == [
            (offset, 4) for offset in expected_offsets]
        reader_before = reader_check(trace, caller, frame)

        # The OS transport accepts the captured packet. Firmware returns from
        # send and reaches the finite flag wait with its original saved stack.
        cpu.reg_write(R0, 0)
        trace.advance(sender_return & ~1, wait.parked, thumb=True)
        card_wait = parked_wait(trace, flags, handle, ACK, 0, task=CARD_TASK, timeout=WAIT_TICKS)
        card_pending = wait_state(trace, flags, card_wait)
        deadline = trace.unpack(CARD_TASK + 0x60, 'Q')[0]
        tick = trace.unpack(clock.clock + 8, 'Q')[0]
        assert deadline == tick + WAIT_TICKS and card_pending['bits'] == 0
        card_context = cpu.context_save()
        trace.on_irq_stack(wait.unlock, wait.lock, thumb=False)

        # Switch to the other task with its pre-wait CPU state. Its stack,
        # event queue links and wait results stay independent of the card task.
        select_task(trace, wait, TASK)
        cpu.context_restore(idle_cpu)
        tracked_sends = (reg.os_send, trace.s.submit, AVC[version].ring_put)
        with code_hooks(trace, dict.fromkeys(tracked_sends, unexpected_send)):
            mail, stimuli = receive_card_packet(trace, version, receiver, (queue, packet), bank,
                                               reset_probe_claims=reset_probe_claims)
            assert mail['words'][6] == job_bank and mail['activation_boundary'][1:] == (job, 1)
            listing = word(trace, mail['words'][5] + 0x14)
            assert listing == word(trace, job + 0x3c) == card['list']
            nodes, count = trace.unpack(listing, 'IB')
            terminal = next(nodes + 16 * index for index in range(count)
                            if trace.unpack(nodes + 16 * index + 2, 'B') == (0x15,))
            assert terminal == card.get('terminal', terminal)
            assert trace.unpack(terminal + 2, 'B') == (0x15,)
            assert trace.unpack(word(trace, terminal + 12) + 0x10, '2I') == planes
            channels = parsed_channels(trace, job, driver, listing)
            mask = sum(1 << (channel - 0x30) for channel in channels)
            raw = sum(channels.values())
            assert (mask, raw, channels[OMITTED_CHANNEL]) == (0x1e2, 0xf1, 0x80)
            if missing_channel:
                raw &= ~channels[OMITTED_CHANNEL]
            enter(trace, wait.iip_worker, wait.parked, STACK, (job, 1))
            channel_wait = parked_wait(trace, flags, word(trace, job + 0x2c), mask, 0)
            job_context = cpu.context_save()
            trace.on_irq_stack(wait.unlock, wait.lock, thumb=False)
            post_irq(trace, version, stimuli, 'IIP channel IRQ', (0, raw, 0))
            channel_wake = wait_state(trace, flags, channel_wait)
            if missing_channel:
                assert channel_wake == {'state': 2, 'bits': 0xe2, 'result': TIMEOUT, 'head': TASK}
            else:
                assert channel_wake == {'state': 1, 'bits': mask, 'result': 0, 'head': channel_wait['group']}
                cpu.context_restore(job_context)
                trace.advance(wait.restore_wait, wait.parked)
                idle_wait = parked_wait(trace, flags, word(trace, IDLE_GROUP), 2, 1)
                idle_pending = wait_state(trace, flags, idle_wait)
                idle_context = cpu.context_save()
                assert seen[dispatch_f1][:2] == (IIP_F1, 0)
                assert seen[loaded_request][-1] == packet
                trace.on_irq_stack(wait.unlock, wait.lock, thumb=False)
            assert wait_state(trace, flags, card_wait) == card_pending

            expire(trace, clock, tick + IDLE_TICK)
            if with_idle_irq:
                post_irq(trace, version, stimuli, 'IIP idle IRQ', (1, 0, 0))
            if notified:
                assert wait_state(trace, flags, idle_wait) == {
                    'state': 1, 'bits': idle_pending['bits'] | 2, 'result': 0, 'head': idle_wait['group']}
                cpu.context_restore(idle_context)
                trace.advance(wait.restore_wait, STOP)
                assert seen[f1.completion_call][:2] == (IIP_F1, packet)
                assert seen[image_callback][:2] == (CARD_REQUEST, job_bank)
                assert seen[caller.image_notify][:2] == (group_field, ACK)
            else:
                assert all(pc not in seen for pc in (f1.completion_call, image_callback, caller.image_notify))

            card_at_idle_tick = wait_state(trace, flags, card_wait)
            expire(trace, clock, deadline - 1)
            assert wait_state(trace, flags, card_wait) == card_at_idle_tick
            expire(trace, clock, deadline)
            card_before_resume = wait_state(trace, flags, card_wait)
            result = 0 if notified else TIMEOUT
            bits = ACK if notified else 0
            assert card_before_resume == {'state': 1, 'bits': bits, 'result': result, 'head': card_wait['group']}
            if notified:
                assert card_at_idle_tick == card_before_resume
                assert word(trace, card_wait['pattern_output']) == ACK
            else:
                assert card_at_idle_tick == card_pending
                if missing_channel:
                    assert wait_state(trace, flags, channel_wait) == channel_wake
                    assert all(pc not in seen for pc in (dispatch_f1, loaded_request))
                else:
                    assert wait_state(trace, flags, idle_wait) == idle_pending

            select_task(trace, wait, CARD_TASK)
            cpu.context_restore(card_context)
            trace.advance(wait.restore_wait, card_return)
            reader_after = reader_check(trace, caller, frame)

    assert seen[caller.wait_call][:2] == (group_field, ACK)
    assert seen[caller.wait_return][0] == int(notified)
    assert seen[caller.clear_event][:2] == (group_field, ACK)
    assert seen[caller.clear_input][3:5] == (field - 0x68, 0)
    assert seen[caller.end_guard][4] == 0 and cpu.reg_read(R0) == 0
    assert flags.bits(handle) == 0 and word(trace, field) == 0
    assert reader_before[1:] == (field, source_y, source_y, True)
    assert reader_after[1:] == (field, source_y, 0, False)
    assert [row for row in writes if row[1] == field] == [
        (caller.remember_input, field, 4, 0, source_y), (caller.clear_input, field, 4, source_y, 0)]
    assert [row[3:] for row in writes if row[1] == pattern] == ([(0, ACK), (ACK, 0)] if notified else [])
    companion_calls = [(selector, args[1]) for _, selector, args, _ in flags.calls[first_flag_call:]
                       if args[0] == handle and selector in (SET, CLEAR)]
    assert companion_calls == ([(SET, ACK)] if notified else []) + [(CLEAR, 0xfffffdff)]
    assert tuple(slot_writes) == before_wait_changes and not extra_submissions
    assert word(trace, frame + 0xa8) == word(trace, job_bank + 0x738) == slot
    assert trace.unpack(slot + 0x2c, '2I') == planes and trace.unpack(packet, '8I') == mail['words']

    return {'card': card, 'frame': frame, 'source_surface': source, 'input_y': source_y,
            'image_state_base': field - 0x68, 'field': field, 'iip_job': job, 'request_bank': bank,
            'initial_group': (group_field, handle, flags.object(handle), 0), 'mailbox': mail,
            'job_wait': channel_wait, 'job_after_channels': channel_wake, 'idle_wait': idle_wait,
            'idle_at_card_return': wait_state(trace, flags, idle_wait) if idle_wait else None,
            'card_wait': card_wait, 'card_deadline': deadline, 'card_at_idle_tick': card_at_idle_tick,
            'card_before_resume': card_before_resume, 'card_wrapper_result': seen[caller.wait_return][0],
            'card_function_result': cpu.reg_read(R0), 'field_and_event_writes': writes,
            'slot_pool_writes_before_wait': before_wait_changes, 'reader_compare': (reader_before, reader_after),
            'firmware_registers_r0_r1_r4_r5_r7_r8': list(seen.items()),
            'fixture_mailbox_and_mmio': stimuli, 'extra_submissions': extra_submissions}


def inspect_card_wait(data, version):
    notified = run_case(data, version, True)
    timeout = run_case(data, version, False)
    for field in ('card', 'frame', 'source_surface', 'input_y', 'image_state_base', 'field', 'iip_job', 'request_bank',
                  'initial_group', 'mailbox', 'job_wait', 'job_after_channels', 'idle_wait', 'card_wait',
                  'reader_compare', 'slot_pool_writes_before_wait'):
        assert notified[field] == timeout[field], field
    return {'source_sha256': BUILDS[version][0], 'load_base': BASE, 'idle_irq': notified, 'no_idle_irq': timeout}
