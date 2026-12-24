"""Original FHD output snapshot to first AVC register wait, not REC or pixel DMA."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R6 as R6

from analyze_frame_input import AVC_MMIO, NATIVE_ENCODER, SOURCE as FACTORY
from analyze_frame_producer import BUILDS, CFG
from avc_producer_config import acquire_fhd_slot, descriptor, prepare_fhd_pool
from avc_producer_stream import frame_addresses
from avc_w8_frame import SITES as FRAME
from check_avc_output import before_open, counts, session
from check_avc_pixels import LIMIT
from check_nikon_joint import Input, Replay
from check_nikon_output import apply_output
from check_nikon_profile import apply_saved_profile, profile_snapshot
from trace_card_avc import (AVC_ACTIVE, ENCODER, GRAPH_SITES, PARAMETER, SCHEDULER,
                            SB, enqueue_slot)
from trace_mipu_image_wait import run_slice
from trace_mipu_wait import (LR, PC, R0, R1, R4, R5, R7, R8, REGISTRATION, code_hooks,
                             ensure_page, registers, return_from_service, word)

MODES = {'eight': 6, 'off': 7, 'log': 21, 'hlg': 25}
TABLES = {'C1.70': (0xc2baf7d4, 0xc2bb12dc), 'C1.62': (0xc2baf628, 0xc2bb1130)}


def prepare(t, b, image, tone):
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
    card = prepare_fhd_pool(t, b, rate=4, from_snapshot=True, tone_control=bool(log or hlg))
    assert (card['mode'], card['kind']) == (output['mode'], output['job']) == (MODES[tone], 9)
    card.update(profile=profile, cells=cells, values=values, tone=pic['depth_tone'])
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


def probe(image, build, tone, case):
    def configure(t, b):
        return prepare(t, b, image, tone)

    stores, pairs = [], []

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
    reference = probe(image, args.build, 'off', 'open')
    for tone in ('eight', 'log', 'hlg'):
        assert probe(image, args.build, tone, 'open') == reference
        print(args.build, tone, len(reference), 'writes identical to Off 10')
    for case in ('held', 'closed'):
        print(args.build, 'log', case, probe(image, args.build, 'log', case))
