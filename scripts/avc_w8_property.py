"""One original property publisher and subscriber, independent of capture admission."""

from typing import NamedTuple

from analyze_frame_producer import BUILDS, STACK, STOP
from avc_w8_restart import SITES as START
from movie_mode2_upper import SITES as UPPER
from trace_avc_service import SERVICE
from trace_card_avc import prepare_mutex_pool, source_probe
from trace_mipu_registration import LR, R0, R1, R2, R3, SP, initialise, resume
from trace_mipu_wait import (REGISTRATION, SITES as WAIT, WAIT as WAIT_EVENT, NativeFlags, WaitTrace,
                             code_hooks, ensure_page, registers, watch_writes, word)


class Sites(NamedTuple):
    locks: int
    dimensions: int
    bitmaps: int
    publish_ops: int
    bind_ops: int
    reset: int
    selectors: tuple
    accumulate: int
    caller: int
    publish: int
    subscribe: int
    current: int


SITES = {
    'C1.62': Sites(0x1035950c, 0x103a6c2e, 0x102298e0, 0x1022992e, 0x103595ae, 0x1026cf0e,
                  (0x103f14f0, 0x1034c25a, 0x102f0baa, 0x10279528), 0x1034bf3a,
                  0x103ea640, 0x1026cf92, 0x1045a574, 0xc253b594),
    'C1.70': Sites(0x1035a460, 0x103a795a, 0x10229988, 0x102299d6, 0x1035a502, 0x1026d04a,
                  (0x103efdcc, 0x1034d17e, 0x102f0eb6, 0x10279678), 0x1034ce5e,
                  0x103e8ef4, 0x1026d0ce, 0x1045b448, 0xc253e23c),
}
KEY = 0x1b0c
PROPERTY_TASK = 0x1010028c
PROPERTY_EVENT_LITERAL = 0x10100468
QUEUE_APPEND, QUEUE_UNPACK = 0x10101158, 0x1010102c


def publication(data, build, *, fourth):
    """Run selected report, poll and property-task windows, not a boot or START.

    The harness supplies task/stack storage and selects the four report
    windows and the poll window. It supplies neither the mask nor 1B0C.
    """
    t = WaitTrace(data, BUILDS[build][1])
    initialise(t, REGISTRATION[build])
    flags = NativeFlags(t, WAIT[build], capacity=16)
    s, upper, start = SITES[build], UPPER[build], START[build]
    cpu = t.cpu
    prepare_mutex_pool(t, flags, build, 16, 0x200c0000)

    def call(pc, *args, stop=STOP):
        for reg, value in zip((R0, R1), args):
            cpu.reg_write(reg, value)
        cpu.reg_write(SP, STACK)
        cpu.reg_write(LR, STOP | 1)
        cpu.ctl_flush_tb()
        resume(t, pc, stop, count=3_000_000)
        return cpu.reg_read(R0)

    with source_probe(t):
        # Register handlers and actual mutex/event objects. No thread creation.
        call(upper.constructor, stop=SERVICE[build].task_start)
        call(upper.constructor+0x28, stop=upper.constructor+0x46)
        for pc in (s.locks, s.dimensions, 0x10100b44, 0x10101044):
            call(pc)
        call(0x10100350, stop=0x1010035c)  # command event and free-list
        property_handle = word(t, word(t, PROPERTY_EVENT_LITERAL))
        t.put(STACK, '4I', 0, 0, 0, STOP | 1)  # epilogue of the registering caller
        call(s.subscribe, stop=s.subscribe+0x10)
        channel, callback, keys, count = registers(cpu, R0, R1, R2, R3)
        assert (channel, callback, count) == (0x04180000, start.parameter_receiver | 1, 46)
        assert word(t, keys+4*(count-1)) == KEY
        t.advance(s.subscribe+0x10, STOP, thumb=True)
        assert cpu.reg_read(R0) == 0x100
        for pc in (s.bitmaps, s.publish_ops, s.bind_ops):
            call(pc)

        mask = word(t, s.reset+0x31a) + 0x14
        field = word(t, start.snapshot_literal) + 0x18c
        group = word(t, 0x10101f94) + 28*(KEY >> 8)
        row = word(t, 0x10101be0) + 16*(t.unpack(group+12, 'H')[0] + (KEY & 255))
        assert word(t, row+8) == s.current
        for addr in (field, s.current):
            ensure_page(t, addr)

        def snapshot():
            return t.unpack(field, 'B')[0]

        guards = (s.caller-0x2a, s.caller-0x1c)
        selectors, checks, samples, sends, queue, drained, notices, reads = [], [], [], [], [], [], [], []

        def observe(cpu, pc, width, unused):
            a, b, c, lr = registers(cpu, R0, R1, R2, LR)
            if pc == s.accumulate:
                selectors.append(a)
            elif pc in guards:
                checks.append((pc, a, b))
            elif pc == s.publish:
                samples.append((a, word(t, a), word(t, mask)))
            elif pc == 0x10100640 and a in (KEY, 0x1b28):
                sends.append(((lr & ~1)-4, a, b, c))
            elif pc in (QUEUE_APPEND, QUEUE_UNPACK) and word(t, a) == KEY:
                packet = (a, word(t, a+0x1000), word(t, a+0x800))
                (queue if pc == QUEUE_APPEND else drained).append(packet)
            elif pc == start.parameter_receiver:
                n = word(t, b+4)
                assert a == 0x043f0000 and 0 < n <= count
                notices.append(dict(event=a, address=b,
                                    pairs=[t.unpack(b+8+8*i, '2I') for i in range(n)]))
            elif pc == start.compare:
                reads.append((b, t.unpack(cpu.reg_read(SP)+0x18c, 'B')[0]))

        hooks = (s.accumulate, *guards, s.publish, 0x10100640, QUEUE_APPEND, QUEUE_UNPACK,
                 start.parameter_receiver, start.compare)
        with code_hooks(t, dict.fromkeys(hooks, observe)), watch_writes(t, [(mask, 4)]) as masks, \
                watch_writes(t, [(s.current, 4)]) as changes, watch_writes(t, [(field, 1)]) as stores:
            call(s.reset, 0)
            assert not word(t, mask) and not call(0x10100490, KEY) and not snapshot()
            # Enter before each MOVS and its BL. The bench chooses ordering,
            # not the 1/8/2/4 literals, mapped bits or the setting itself.
            for i, pc in enumerate(s.selectors[:4 if fourth else 3]):
                call(pc, stop=pc+(10 if i == 0 else 6))
            want = 15 if fourth else 7
            assert selectors == ([1, 8, 2, 4] if fourth else [1, 8, 2])
            assert [x[-1] for x in masks] == ([1, 3, 7, 15] if fourth else [1, 3, 7])
            # The poll uses its actual property 0 and 4 comparisons.
            assert call(s.caller-0x40, stop=s.caller+8) == want
            assert checks == [(pc, 0, 0) for pc in guards]
            assert len(samples) == 1 and samples[0][1:] == (want, want)
            assert [v[1:] for v in sends] == ([(KEY, 0, 1), (0x1b28, 0, 1), (0x1b28, want, 1)]
                + ([(KEY, 1, 1)] if fourth else []))
            assert [v[1:] for v in queue] == ([(1, 1)] if fourth else [])
            assert call(0x10100490, KEY) == int(fourth)
            before = snapshot()
            assert not before and not notices and not drained
            # One task, two actual waits. Bit 2 dispatches the property
            # queue and bit 1 dispatches the subscriber on its next turn.
            calls_before = len(flags.calls)
            bits_before = flags.bits(property_handle)
            call(PROPERTY_TASK, stop=0x101002d4)
            after_first = snapshot()
            bits_after_first = flags.bits(property_handle)
            assert not after_first and not notices and queue == drained
            t.advance(0x101002d4, 0x101002ca, thumb=True)
            waits = [args[:3] for _, kind, args, _ in flags.calls[calls_before:]
                     if kind == WAIT_EVENT]
            assert waits == [(property_handle, 0x1733, 1)]*2
            assert (bits_before, bits_after_first, flags.bits(property_handle)) == (2, 1, 0)
            assert len(notices) == 1
            assert notices[0]['pairs'] == [(0x1906, 1), (0x16a5, 1)] + ([(KEY, 1)] if fourth else [])
            assert changes == ([(0x10101a8e, s.current, 4, 0, 1)] if fourth else [])
            assert stores == ([(start.valid_store, field, 1, 0, 1)] if fourth else [])
            pending = flags.bits(word(t, upper.task+0x20))
            assert pending == 0x20000 and snapshot() == int(fourth)
            # Isolated readiness query, not another movie session or an OPEN.
            out = 0x20008100
            call(start.compare-0x30, 2, out)
            assert reads == [(int(fourth), int(fourth))] and word(t, out) == int(fourth)

    return dict(callers=s.selectors[:len(selectors)], selectors=selectors, mask_writes=masks,
                subscription=dict(channel=channel, keys=keys, count=count, receiver=callback),
                poll=s.caller-0x40, poll_checks=checks, publisher=s.publish, sampled_pointer_and_masks=samples,
                sender_calls=sends, property_row=row, current=s.current, changes=changes,
                queued_key=queue, drained_key=drained, waits=waits, command_bits=[2, 1, 0],
                before_dispatch=before, after_first_wait=after_first, notices=notices,
                snapshot=field, snapshot_writes=stores, higher_pending=pending,
                compare=start.compare, readiness=reads[0][0])
