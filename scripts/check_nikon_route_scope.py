"""Original FHD output snapshot to first AVC register wait, not REC or pixel DMA."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R6 as R6

from analyze_frame_input import AVC_MMIO, NATIVE_ENCODER, SOURCE as FACTORY
from analyze_frame_producer import BUILDS, CFG, OBJ, POOL, Trace
from avc_producer_config import acquire_fhd_slot, card_allocator, descriptor, prepare_fhd_pool
from avc_producer_stream import frame_addresses
from avc_w8_frame import SITES as FRAME
from check_avc_output import before_open, counts, session
from check_avc_pixels import LIMIT
from check_nikon_joint import Input, Replay
from check_nikon_output import apply_output
from check_nikon_profile import apply_saved_profile, profile_snapshot
from check_nikon_w1_route import BATCH, SITES as W1
from compare_hdmi_card import SITES as JOBS, set_depth_state
from trace_card_format import assign_channels, write_terminal
from trace_card_avc import (AVC_ACTIVE, ENCODER, GRAPH_SITES, PARAMETER, SCHEDULER,
                            SB, enqueue_slot)
from trace_mipu_image_wait import run_slice
from trace_mipu_wait import (LR, PC, R0, R1, R2, R3, R4, R5, R7, R8, REGISTRATION, code_hooks,
                             ensure_page, registers, return_from_service, word)

MODES = {'eight': 6, 'off': 7, 'log': 21, 'hlg': 25}
TABLES = {'C1.70': (0xc2baf7d4, 0xc2bb12dc), 'C1.62': (0xc2baf628, 0xc2bb1130)}


def selector_matrix(image, build):
    """Separate FHD selector controls, not changes to a live configuration."""
    sites = JOBS[build]
    for depth, log, hlg in ((1, 0, 0), (0, 0, 0), (0, 1, 0), (0, 0, 1)):
        for flags, option in ((1, 0), (1, 1), (5, 0), (5, 1)):
            t = Trace(image, BUILDS[build][1])
            t.construct(1, False, 1)
            t.cpu.mem_write(CFG, bytes(0x500))
            t.put(CFG, 'BB', 1, 0)
            t.put(CFG+0xac, 'I', flags)
            t.put(CFG+0xd8, 'h', 1080)
            t.put(CFG+0xec, '4H', 0, 0, 1920, 1080)
            set_depth_state(t, sites, depth, log, hlg)
            t.put(CFG+0x4d4, '5B', 4, 1, 4, 4, option)
            t.put(OBJ+4, 'I', POOL)
            t.put(POOL, 'I', 0x60000001)
            t.run(sites.input_surface, OBJ, CFG, 0x1a)
            assert t.unpack(OBJ+0x1a, '2H') == ((3024,)*2 if flags == 5 and not depth else (2016,)*2)

            dispatcher, other = t.unpack(sites.mode_selector-0x108, '2I')
            assert dispatcher == word(t, FRAME[build].phase+0x248)
            ensure_page(t, dispatcher)
            ensure_page(t, other-0x38)
            assert t.unpack(dispatcher+0x14, 'B') == (0,) and not word(t, other-0x38)
            for phase in (0, 1, 3):
                t.put(dispatcher+0x12, 'B', phase)
                reads = []

                def observe(cpu, access, addr, size, value, unused):
                    reads.append(addr)

                hook = t.cpu.hook_add(UC_HOOK_MEM_READ, observe)
                try:
                    t.run(sites.mode_selector, CFG)
                finally:
                    t.cpu.hook_del(hook)
                mode = t.cpu.reg_read(R0)
                t.run(sites.job_selector, mode)
                if flags == 1:
                    expected = (10 if option else 6) if phase else 29
                elif log or hlg:
                    expected = 21 if log else 25
                else:
                    expected = (10 if option else 6) + 1-depth
                assert (mode, t.cpu.reg_read(R0)) == (expected, 6 if expected == 29 else 9)
                assert (dispatcher+0x12 in reads) == (flags == 1)
                assert (CFG+0x46e in reads) == (flags == 5)
                assert (CFG+0x46f in reads) == (flags == 5 and not log)


def prepare(t, b, image, tone, *, before_pool=None):
    depth, log, hlg = (int(tone == x) for x in ('eight', 'log', 'hlg'))

    class Control(Replay):
        def prepare_output(self):
            super().prepare_output()
            apply_saved_profile(self, 'STANDARD')
            self.put(self.cell(0x12a4), hlg)

        def apply_format_request(self):
            super().apply_format_request(((0xc01, 1), (0xc02, 4)))

    g = Control(b, image, Input(depth=depth, request=log), cpu=t.cpu)
    try:
        g.replay()
        output = apply_output(g)
        pic = profile_snapshot(g, CFG)
        assert pic == output['snapshot']
        assert pic['depth_tone'] == [depth, 0, log, hlg]
        assert pic['format'] == [0, 1, 4] and pic['flags'] == 4
        assert pic['converted'] == {'log': [128]*3, 'hlg': [132, 130, 130]}.get(tone, [140, 136, 132])
        keys = (0x126d, 0x126e, 0x12a4, 0x16a5, 0x1688, 0x16bf, 0x168c, 0x161e, 0x1620)
        cells = [g.cell(k) for k in keys]
        values = [depth, log, hlg, depth, log, hlg, 1, 1, 4]
        assert [word(t, cell) for cell in cells] == values
        profile = bytes(t.cpu.mem_read(CFG + 0x4f0, 0x58))
    finally:
        g.detach()
    if before_pool is not None:
        before_pool(t, output)
    card = prepare_fhd_pool(t, b, rate=4, from_snapshot=True, tone_control=bool(log or hlg))
    assert (card['mode'], card['kind']) == (output['mode'], output['job']) == (MODES[tone], 9)
    card.update(snapshot=pic, profile=profile, cells=cells, values=values, tone=pic['depth_tone'])
    return card


def frame_window(t, build, card, n, held):
    frame, graph, arg = frame_addresses(n)
    t.cpu.mem_map(frame, 0x5000)
    sites, phase = GRAPH_SITES[build], FRAME[build].phase
    if n == 1:
        for address in (PARAMETER, SCHEDULER, word(t, phase + 0x248)):
            ensure_page(t, address)
        t.put(PARAMETER + 0x10, 'I', SCHEDULER)
        t.run(sites.list_init, SCHEDULER + 0xb0 + 5*12)
        if not held:
            t.put(frame + 0x708, 'BB', 0, 3)
            t.run(phase, frame + 0x700, stop=phase + 0x5c)
    t.put(frame, 'I', n)
    t.put(frame + 0x144, 'I', CFG)
    f = FACTORY[build].factory
    t.run(f+0x13e, stop=f+0x176, regs=((R4, frame), (R5, 0), (R6, CFG), (R8, card['mode'])))
    t.run(f+0x220, stop=f+0x226, regs=((R4, frame),))
    assert word(t, frame+0x270) == 1
    assert t.unpack(frame+0x30, '2I') == ((0, 0) if held else (1, n))
    t.put(frame+0x94, 'I', card['source'])
    t.put(frame+0xa0, 'I', card['hdmi'])
    run_slice(t, sites.select_graph, regs=((R4, frame), (R5, arg), (R7, graph),
                                          (R8, PARAMETER), (SB, 0)))
    table = word(t, graph+4)
    assert table == TABLES[build][card['mode'] in (21, 25)]
    node = word(t, table+77*4)
    ops, task = word(t, node+0x14), word(t, node+4)
    assert word(t, ops+32) == (t.s.event_a8 | 1) and word(t, arg+0xc) == frame
    slot = acquire_fhd_slot(t, build, frame, card)
    desc = descriptor(t, slot)
    y, c = desc['planes']
    assert desc == dict(tag=2, format=0, pitch=(1920, 1920), storage=(1920, 1088),
                        active=(1920, 1080), crop=(0, 0), planes=(y, y+0x1ffe00))
    # Schedule node 77 explicitly. Verify the native mailbox, not an IRQ or a W1 store.
    ensure_page(t, task)
    # A nonzero mailbox identifier is an OS fixture, never a descriptor.
    t.put(task+0x20, 'I', 0x205)
    lane = graph+8+5*12
    t.run(sites.list_init, lane)
    t.run(sites.list_init+0x18, lane, graph)
    t.run(sites.construct, graph, 5, 2, stop=REGISTRATION[build].os_send)
    queue, packet = registers(t.cpu, R0, R1)
    assert queue == word(t, task+0x20) == 0x205
    assert t.unpack(word(t, packet+0x14), '2I') == (arg, ops)
    return frame, arg, slot, (y, c)


def publish_card(t, build, card, frame, slots, busy):
    """Original four-row builder and job 9 publication; not a W8 lifetime test."""
    job = 0x31000000
    t.cpu.mem_map(job, 0x9000)
    sites = JOBS[build]
    selector = sites.job_selector
    assert t.unpack(frame+0xd, 'B') == (card['mode'],)
    t.run(selector+0x12c, stop=selector+0x234, regs=((R4, job), (R5, frame), (R6, 0)))
    wide = card['mode'] != 6
    assert t.unpack(job+0x7c4, '5I') == (int(card['mode'] < 10), 1, int(wide), 0, 0)
    batch, publish = BATCH[build]
    # Empty auxiliary and W8 lists. Provide the one fallback source, never
    # a destination. Require four native acquired slots on the ready list.
    w8, default, aux1, aux2, aux3, pool = t.unpack(batch+0x408, '6I')
    for address in (w8, default, aux1, aux2, aux3):
        ensure_page(t, address)
    assert not any(word(t, p+0x18) for p in (w8, aux1, aux2, aux3))
    assert not word(t, default)
    t.put(default, 'I', card['source'])
    assert pool == card['pool'] and word(t, pool+0x78) == 4
    with card_allocator(t, build, card):
        t.run(batch, frame, 4, job+4)
    assert t.cpu.reg_read(R0) == 1 and word(t, job+4) == 4
    assert t.unpack(job+0x738, '4I') == tuple(slots) and not word(t, pool+0x78)
    t.run(selector+0x2d8, stop=selector+0x35e, regs=(
        (R3, 1), (R4, job), (R5, frame), (R6, 0), (R7, job+0x1100)))
    assert t.unpack(job+0x7f4, '3I') == (1, 0, 1)

    # Tile geometry and workspace are fixtures, not a sensor readout.
    tile = job+0x1500
    t.put(job+0x788, 'I', tile)
    t.put(tile, 'I', tile+0x200)
    t.put(tile+0x144, 'II', 16, 9)
    t.put(tile+0x204, 'I', tile+0x280)
    t.put(tile+0x280, 'I', tile+0x300)
    t.put(tile+0x320, 'H', 0x0707)
    t.put(job+0x7e8, 'I', job+0x8000)
    base = word(t, sites.job_dispatch+0xe0)
    for i in range(3):
        ensure_page(t, base+i*4096)
    builder = sites.job_builder+0x53c
    t.run(sites.job_dispatch, 9, job, 0, stop=builder)
    args = registers(t.cpu, R0, R1, R2)
    assert args[0] == job
    t.run(builder, *args)
    nodes, count = t.unpack(args[1], 'IB')
    assert count == 20 and nodes == word(t, publish+0x1f8)
    channels = assign_channels(t, build, nodes, count, busy=(1,) if busy else ())
    assert channels[1] == 8 and channels[7] == 1+busy
    entries = {t.unpack(n+2, 'B')[0]: n for n in range(nodes, nodes+16*count, 16)}
    for parent, child in zip(range(1, 7), range(2, 8)):
        assert (child in t.unpack(entries[parent]+7, '4B') or
                parent in t.unpack(entries[child]+3, '4B'))
    for parent, child in ((4, 8), (8, 9), (9, 10), (10, 14)):
        assert (child in t.unpack(entries[parent]+7, '4B') or
                parent in t.unpack(entries[child]+3, '4B'))
    for port, terminal, reduction in ((6, 7, 4 if wide else 0), (14, 17, 0)):
        node = entries[port]
        assert t.unpack(node, 'B') == (10,) and terminal in t.unpack(node+7, '4B')
        record = word(t, node+12)
        for offset in (0x58, 0x60):
            assert word(t, record+offset) == (4095 if wide else 255)
        assert word(t, record+0x68) >> 4 & 15 == reduction
    source = write_terminal(t, entries[1])
    output = write_terminal(t, entries[7])
    assert source[0] == (0x09010001 if wide else 0x09000201)
    assert source[4:6] == card['source_descriptor']['pitch']
    assert source[9:11] == card['source_descriptor']['planes']
    assert (output[0], output[4:6], output[8]) == (0x09000201, (1920, 1920), 0x4380780)
    assert output[9:11] == descriptor(t, slots[0])['planes']

    # Stop before the hardware notify; execute the bank copy as a separate call.
    shadow = base + 9*472 + 0x94
    t.run(publish, 9, 1, 0, job, stop=publish+0x25c)
    assert t.cpu.reg_read(R5) == shadow
    assert word(t, shadow+0x100+4*channels[7]) == 1
    channel = channels[7]
    ys = [word(t, slot+0x2c) for slot in slots]
    assert [word(t, shadow+i*64+4*channel) for i in range(4)] == ys
    assert not any(word(t, 0x20102300+i*64+4*channel) for i in range(4))
    t.run(W1[build][0]-0x20, 0, 1, shadow)
    assert [word(t, 0x20102300+i*64+4*channel) for i in range(4)] == ys
    if busy:
        assert not any(word(t, 0x20102304+i*64) for i in range(4))


def probe(image, build, tone, case):
    def configure(t, b):
        return prepare(t, b, image, tone)

    stores, pairs, slots = [], [], []

    def store(cpu, access, address, width, value, unused):
        assert width == 4 and cpu.reg_read(PC) == NATIVE_ENCODER[build].register_store
        stores.append((address - AVC_MMIO, value))

    with ExitStack() as stack:
        if case == 'closed':
            s, _ = stack.enter_context(before_open(image, build, 48, None, configure))
        else:
            s, _, mux, _ = stack.enter_context(session(
                image, build, [], LIMIT, preset=(1, 2, 0), prepare_card=configure, event_capacity=48))
            assert s.trace.unpack(mux.s.queue+0x48+0x66, '2B') == (1, 2)
        t, card = s.trace, s.card
        cpu = t.cpu
        assert t.unpack(AVC_ACTIVE, 'B') == (int(case != 'closed'),)
        hook = cpu.hook_add(UC_HOOK_MEM_WRITE, store, begin=AVC_MMIO, end=AVC_MMIO+0xfff)
        stack.callback(cpu.hook_del, hook)
        locks = dict.fromkeys(ENCODER[build].ring_locks, return_from_service)
        for n in range(1, 7):
            frame, arg, slot, pair = frame_window(t, build, card, n, case == 'held')
            slots.append(slot)
            if n == 4:
                publish_card(t, build, card, frame, slots, case == 'busy')
                assert [descriptor(t, p)['planes'] for p in slots] == pairs + [pair]
            assert counts(t, s.encoder.queue) == ([0, n-1], list(range(n-1)))
            with code_hooks(t, locks):
                if case == 'held':
                    seen = []
                    with code_hooks(t, {t.s.submit: lambda *_: seen.append(True)}):
                        t.run(t.s.event_a8, arg)
                    assert not seen and not cpu.reg_read(R0) and not stores
                    assert counts(t, s.encoder.queue) == ([0, 0], [])
                    return 'no submit'
                t.run(t.s.event_a8, arg, stop=t.s.submit)
                assert word(t, frame+0x144) == CFG and word(t, frame+0xa8) == slot
                assert bytes(cpu.mem_read(CFG+0x4f0, 0x58)) == card['profile']
                assert [word(t, a) for a in card['cells']] == card['values']
                assert list(t.unpack(CFG+0x46c, '4B')) == card['tone']
                assert t.unpack(CFG+0x4d4, '3B') == (0, 1, 4) and word(t, CFG+0xac) == 4
                if case == 'closed':
                    assert (cpu.reg_read(LR) & ~1) == t.s.event_a8+0x56
                    assert t.unpack(cpu.reg_read(R0), '3I') == (slot+0x18, 1, 0)
                    t.advance(t.s.submit, t.s.event_a8+0x56, thumb=True)
                    assert not cpu.reg_read(R0) and not stores
                    assert counts(t, s.encoder.queue) == ([0, 0], [])
                    return 'submit refused'
                _, _, packet, _ = enqueue_slot(t, build, slot)
                assert counts(t, s.encoder.queue) == ([1, n-1], list(range(n)))
            pairs.append(pair)
            turn = s.turn(dict(ordinal=n, crop=0, planes=pair, packet_hex=packet.hex()))
            assert bool(turn['driver_wait']) == bool(stores) == (n == 6)
        assert len(set(pairs)) == 6
        ordered = [v for i in (3, 1, 2, 6, 4, 5) for v in pairs[i-1]]
        assert [v for k, v in stores if k == 0x43c] == ordered
        for offset, expected in ((0xe30, 100), (0xe48, 0x400), (0x480, 0x40000780)):
            assert [v for k, v in stores if k == offset] == [expected]
        assert len(stores) == 178
        return stores


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    image = args.master.read_bytes()
    if not __debug__ or sha256(image).hexdigest() != BUILDS[args.build][0]:
        raise ValueError('use the matching extracted EG master and run without -O')
    selector_matrix(image, args.build)
    print(args.build, '48 FHD selector cases')
    reference = probe(image, args.build, 'off', 'open')
    for tone in ('eight', 'log', 'hlg'):
        assert probe(image, args.build, tone, 'open') == reference
        print(args.build, tone, len(reference), 'writes identical to Off 10')
    assert probe(image, args.build, 'log', 'busy') == reference
    print(args.build, 'log: busy W1 moved to channel 2, same AVC writes')
    for case in ('held', 'closed'):
        print(args.build, 'log', case, probe(image, args.build, 'log', case))
