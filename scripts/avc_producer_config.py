"""Replay the Full HD card-pool constructor and its source-format selection."""

import argparse
import json
from contextlib import contextmanager
from pathlib import Path

from unicorn.arm_const import UC_ARM_REG_R6 as R6, UC_ARM_REG_R9 as SB, UC_ARM_REG_R11 as FP

from analyze_frame_producer import ARG, BASE, BUILDS, CFG, OBJ, POOL, load_master
from trace_card_avc import ENCODER, SERIES
from trace_card_format import ALLOCATOR
from trace_card_wait import CALLER
from trace_frame_identity import AVC
from trace_mipu_registration import initialise
from trace_mipu_wait import (
    CTX, LR, RAM, REGISTRATION, R0, R1, R2, R3, R4, R5, R7, R8, SP, STACK, SURFACES, VIDEO, WaitTrace,
    code_hooks, ensure_page, initialise_card_templates, registers, return_from_service, word,
)


# Mode 6 enters a separate case, then joins mode 7 at the card backing lookup.
POOL_MODE = {'C1.62': (0x102669a8, 0x102669e4), 'C1.70': (0x10266ae4, 0x10266b20)}
SNAPSHOT = {
    'C1.62': (0x10354c88, 0x10354c54, 0x10354ce8),
    'C1.70': (0x10355bc4, 0x10355b90, 0x10355c24),
}
# The normal movie property mapper and the three scalar conversions at the
# caller of the stock encoder, with the mapper's property snapshot lock.
AVC_PROPERTIES = {
    'C1.62': (0x10458f5a, 0x10458f6e, 0x1035c268, 0x1035c262,
              0x10491cbe, 0x10491704, 0x10491cb2),
    'C1.70': (0x10459e2e, 0x10459e42, 0x1035d1c0, 0x1035d1ba,
              0x10492b8e, 0x104925d4, 0x10492b82),
}
STREAM = {
    'C1.62': (0x10265bcc, 0x10265bfe, 0x10265c02, 0x102bd0d2, 0xc2375448),
    'C1.70': (0x10265d08, 0x10265d3a, 0x10265d3e, 0x102bd486, 0xc23780c8),
}
REFILL = {
    'C1.62': (0x1026a31a, 0x1026a346, 0x102bef2c, 0x102becbc),
    'C1.70': (0x1026a456, 0x1026a482, 0x102bf2e0, 0x102bf070),
}
PRESET = (1, 5, 0)
SLOT_BYTES = 0x339800
AVC_PRESET = {'C1.62': 0x105204ae, 'C1.70': 0x10523e0a}


@contextmanager
def card_allocator(trace, build, card):
    """Use the same model heap when Nikon adds more members to the card pool."""
    surface, avc = SURFACES[build], AVC[build]

    def allocate(cpu, pc, width, unused):
        size, arena = registers(cpu, R0, R1)
        assert size in (8, 0x14, 0x68, 0xf0 * 12) and arena == 0, (pc, size, arena)
        cpu.reg_write(R0, card['next_heap'])
        card['next_heap'] += (size + 7) & ~7
        assert card['next_heap'] < RAM + 0x3f000
        return_from_service(cpu, pc, width, unused)

    def observe(cpu, pc, width, unused):
        slot, index, owner = registers(cpu, R0, R1, R2)
        assert owner == card['pool'] and index == len(card['seeded'])
        base = card['backing'] + index * SLOT_BYTES
        assert trace.unpack(word(trace, slot + 4), '2I') == (base, SLOT_BYTES)
        pair = (base, base + 0x1ffe00)
        assert descriptor(trace, slot) == dict(tag=2, format=0, pitch=(1920, 1920),
            storage=(1920, 1088), active=(1920, 1080), crop=(0, 0), planes=pair)
        card['seeded'].append((slot, index, pair))

    locks = dict.fromkeys((trace.s.copy - 0x2c, trace.s.copy - 0x32), return_from_service)
    with code_hooks(trace, {**locks, surface.heap_alloc: allocate, avc.seed_slot: observe}):
        yield


def descriptor(trace, slot):
    """Read the 28-byte record later passed to AVC; do not generate or edit it."""
    tag, data_format, py, pc, width, rows, active_w, active_h, x, y, reserved, first, second = (
        trace.unpack(slot + 0x18, 'BB9H2I'))
    assert reserved == 0
    return dict(tag=tag, format=data_format, pitch=(py, pc), storage=(width, rows),
                active=(active_w, active_h), crop=(x, y), planes=(first, second))


def select_movie_mode(trace, build, *, family=1, flags=4, dimension=1, rate=5, quality=0,
                      apply_snapshot_filter=False, crop_height=1080, config=CFG):
    """Run the native movie selectors with or without the prior snapshot filter."""
    video = VIDEO[build]
    trace.put(config, 'BB', family, 0)
    trace.put(config + 0xac, 'I', flags)
    trace.put(config + 0x4d4, '3B', quality, dimension, rate)
    if apply_snapshot_filter:
        _, start, stop = SNAPSHOT[build]
        trace.put(config + 0xd8, 'h', crop_height)
        trace.run(start, stop=stop, regs=((R4, config), (R5, 0)))
    trace.run(video.mode_selector, config)
    mode = trace.cpu.reg_read(R0)
    trace.run(video.job_selector, mode)
    return mode, trace.cpu.reg_read(R0)


def read_avc_preset(trace, build, preset):
    """Use the encoder's independent ROM-row selector, not the card config."""
    trace.put(ARG + 0x100, '3B', *preset)
    trace.run(AVC_PRESET[build], ARG + 0x100, ARG + 0x120)
    width, height, numerator, denominator, _, grouping, pictures, *_ = (
        trace.unpack(ARG + 0x120, 'HHIIIHHIII'))
    return dict(preset=preset, size=(width, height), rate=(numerator, denominator),
                grouping=grouping, pictures=pictures)


def map_avc_preset(trace, build, dimension, rate):
    """Run the normal AVC property mapper and select its resulting ROM row.

    The RAM checkpoint supplies the already-available property snapshot:
    dimension (0x161e), rate (0x1620), AVC quality switch 1 and valid byte 1.
    No firmware property publication or menu event is simulated here.
    """
    mapper, lock_call, lock, unlock, dimension_map, rate_map, quality_map = AVC_PROPERTIES[build]
    source_literal = ((lock_call + 8) & ~3) + 0x3f8
    snapshot = word(trace, source_literal)
    ensure_page(trace, snapshot)
    ensure_page(trace, snapshot + 0x18c)
    trace.cpu.mem_write(snapshot, bytes(0x190))
    trace.put(snapshot, '3B', dimension, rate, rate)
    trace.put(snapshot + 7, 'B', 1)
    trace.put(snapshot + 0x18c, 'B', 1)
    packet = ARG + 0x900
    with code_hooks(trace, dict.fromkeys((lock, unlock), return_from_service)):
        trace.run(mapper, 0, packet)
    assert word(trace, packet) == 1
    mode, primary, secondary = trace.unpack(packet + 4, '3B')
    quality, = trace.unpack(packet + 0xc, 'B')
    trace.run(dimension_map, mode)
    encoded_mode = trace.cpu.reg_read(R0)
    trace.run(rate_map, primary, secondary, word(trace, packet + 8))
    encoded_rate = trace.cpu.reg_read(R0)
    trace.run(quality_map, quality)
    return read_avc_preset(trace, build, (encoded_mode, encoded_rate, trace.cpu.reg_read(R0)))


def prepare_fhd_pool(trace, build, *, backing=0xce000000, source=0x97000000, hdmi=0x99000000,
                     rate=0, from_snapshot=False, tone_control=False):
    """Populate the native card pool at the bounded startup checkpoint.

    Buffer addresses are allocation fixtures, not data or live device addresses.
    No output descriptor, source pixels or producer completion are supplied.
    """
    initialise_card_templates(trace)
    sites, surface, video = SERIES[build], SURFACES[build], VIDEO[build]
    assert rate in (0, 4)
    if from_snapshot:
        assert rate == 4 and trace.unpack(CFG + 0x4d4, '3B') == (0, 1, 4)
        trace.run(video.mode_selector, CFG)
        mode = trace.cpu.reg_read(R0)
        trace.run(video.job_selector, mode)
        kind = trace.cpu.reg_read(R0)
    else:
        mode, kind = select_movie_mode(trace, build, rate=rate, apply_snapshot_filter=True)
    depth, _, log, hlg = trace.unpack(CFG + 0x46c, '4B')
    if tone_control:
        assert from_snapshot and rate == 4 and depth == 0
        assert (log, hlg) in ((1, 0), (0, 1))
    elif rate == 4:
        assert depth in (0, 1) and not log and not hlg
    wide = rate == 4 and depth == 0
    expected = (21 if log else 25) if tone_control else (7 if wide else 6)
    assert (mode, kind, word(trace, CFG + 0xac)) == (expected, 9, 4 if rate else 0)
    trace.put(CTX + 0xd, 'B', mode)
    trace.put(CTX + 0x144, 'I', CFG)
    if source is not None:
        trace.put(OBJ + 4, 'I', POOL)
        trace.put(POOL, 'I', source)
        trace.run(video.input_surface, OBJ, CFG, 0x1a)
    hdmi_object = ARG + 0x700
    trace.put(hdmi_object + 4, 'I', POOL + 8)
    trace.put(POOL + 8, 'I', hdmi)
    # The independent display descriptor is a side input to the IIP builder.
    # Use the same movie configuration; the display crop is explicitly supplied.
    trace.put(CFG + 0xec, '4H', 0, 0, 1920, 1080)
    trace.run(video.surface, hdmi_object, CFG)
    if source is not None:
        trace.put(CTX + 0x94, 'I', OBJ)
    trace.put(CTX + 0xa0, 'I', hdmi_object)
    trace.put(trace.pool_table + 4 * 0x2c, 'I', backing)
    acquire = surface.frame_source + 0x80
    trace.run(acquire, stop=acquire + 4)
    pool = trace.cpu.reg_read(R1)
    resource = word(trace, sites.backing_table_literal) + 0x2f70 * 0x2c
    resource_table = word(trace, trace.s.slot + 0x3a)
    for address in (pool, pool + 0x1cf, word(trace, trace.s.pooled + 0x264),
                    word(trace, trace.s.pooled + 0x268), resource, resource + 0x2f6c,
                    resource_table, resource_table + 0x38 * 0x2c):
        ensure_page(trace, address)
    seeded = []
    card = dict(mode=mode, kind=kind, pool=pool, backing=backing, seeded=seeded,
                next_heap=RAM + 0x30000, source=OBJ, hdmi=hdmi_object)
    trace.cpu.mem_map(card['next_heap'], 0x10000)
    branch, backing_lookup = POOL_MODE[build]
    visited = []

    def observe_branch(cpu, pc, width, unused):
        visited.append(pc)

    with card_allocator(trace, build, card):
        trace.cpu.reg_write(SP, STACK)
        trace.advance(sites.pool_init, sites.pool_init + 10, thumb=True)
        assert word(trace, pool + 0x18) == 0
        regs = [(R4, CTX)]
        if tone_control:
            # The tone arm also stores the resource lookup result at [R7+4].
            scratch = ARG + 0x1000
            ensure_page(trace, scratch)
            trace.put(scratch + 4, 'I', 0xffffffff)
            regs.append((R7, scratch))
        with code_hooks(trace, {branch: observe_branch}):
            trace.run(sites.mode_switch, stop=backing_lookup, regs=regs)
        if tone_control:
            assert word(trace, scratch + 4) == 0
        assert visited == ([] if wide else [branch])
        trace.run(backing_lookup, stop=sites.configured, regs=((R4, CTX),))
        assert trace.cpu.reg_read(R0) == 1
        trace.cpu.reg_write(R4, CTX)
        trace.advance(sites.populate, sites.populate + 8, thumb=True)
        trace.run(trace.s.pooled + 0x192, CFG + 0x4d5, 0)
        backing_record = trace.cpu.reg_read(R0)
        record = trace.unpack(backing_record, '4I')
        assert record == (backing, SLOT_BYTES * 240, SLOT_BYTES, 240), record
    assert word(trace, pool + 0x18) == len(seeded) == 30
    assert len({pair for _, _, pair in seeded}) == len(seeded)
    # Original limit bootstrap; measuring ports below does not pre-claim them.
    allocator = ALLOCATOR[build]
    ensure_page(trace, word(trace, allocator + 0x428))
    trace.run(allocator - 0x4f8, stop=allocator - 0x474)
    card.update(capacity=record[-1], hdmi_descriptor=descriptor(trace, hdmi_object),
                card_descriptor=descriptor(trace, seeded[0][0]))
    if source is None:
        assert not word(trace, CTX + 0x94)
        card['source'] = None
        return card
    source_format = descriptor(trace, OBJ)
    aligned_source = (source + 511) & ~511
    pitch, gap = (3024, 0x342420) if wide else (2016, 0x22c2c0)
    extent = (2014 if rate else 2012, 1130)
    assert source_format == dict(tag=1 if wide else 2, format=2 if wide else 0,
                                 pitch=(pitch, pitch), storage=extent, active=extent, crop=(4, 4),
                                 planes=(aligned_source, aligned_source + gap))
    card['source_descriptor'] = source_format
    return card


def acquire_fhd_slot(trace, build, frame, card):
    """Acquire the next slot and let the inline periodic replenisher grow the pool."""
    start = SURFACES[build].frame_source + 0x80
    before = len(card['seeded'])
    with card_allocator(trace, build, card):
        trace.run(start - 0x22, stop=start + 0x1a, regs=((R4, frame),))
    slot = word(trace, frame + 0xa8)
    index = word(trace, slot + 8)
    assert card['seeded'][index][0] == slot
    expected = min(before + 10, card['capacity']) if word(trace, frame) & 7 == 0 else before
    assert len(card['seeded']) == expected
    return slot


def prepare_fhd_streaming(trace, build, frame, argument, *, mode=6):
    """Run the stock mode-dependent stream initializer until its AUX send.

    Caller supplies the acquired frame, startup argument (including tile
    metadata), selected task, and OS mailbox setup. The return stack is live;
    the caller must deliver the original packet and resume it separately.
    """
    start, call, after, initialize, stream = STREAM[build]
    reg = REGISTRATION[build]
    input_job = CALLER[build].input_job
    assert mode in (6, 7, 21, 25) and trace.unpack(frame + 0xd, 'B') == (mode,) and word(trace, argument + 0xc) == frame
    slot = word(trace, frame + 0xa8)
    for address in (input_job, input_job + 0x800, stream, reg.handler_context):
        ensure_page(trace, address)
    assert word(trace, stream + 4) == 0
    called = []

    def observe(cpu, pc, width, unused):
        called.append((pc, *registers(cpu, R0, R1, R2)))

    snapshot = 0x10264a04 if build == 'C1.70' else 0x102648c8
    cpu = trace.cpu
    with code_hooks(trace, {snapshot: observe, initialize: observe,
                            **dict.fromkeys(ENCODER[build].ring_locks, return_from_service)}):
        trace.run(start, stop=reg.os_send, regs=((R4, frame), (R5, reg.handler_context),
            (R6, 1000), (SB, argument), (FP, 0)))
    assert called[0] == (snapshot, frame, argument, 1)
    assert len(called) == 2 and called[1][:3] == (initialize, 9, input_job)
    assert word(trace, input_job + 0x738) == slot
    queue, packet, link = registers(cpu, R0, R1, LR)
    payload = trace.unpack(packet, '8I')
    assert packet == stream + 0x10 and payload[:5] == (0, 2, packet, called[1][3], 0x42193081)
    # The initializer sets the registered bit after os_send returns.
    assert word(trace, stream + 4) == 0
    return dict(start=start, init_call=call, initializer=initialize, after=after, stream=stream,
                send=reg.os_send, queue=queue, packet=packet, payload=payload, send_return=link & ~1,
                input=input_job, slot=slot)


def refill_fhd_streaming(trace, build, frame, *, mode=6):
    """Use node 62's guarded four-slot refill without supplying its gate.

    This bounded tail starts after the node's per-frame update. The caller must
    schedule synchronized uses of the recycled slots. No gate, slot release,
    pixel writes or completion are fabricated here.
    """
    start, stop, reform, publish = REFILL[build]
    context = REGISTRATION[build].handler_context
    field, bank_field = context + 0x90, context + 3
    input_job = CALLER[build].input_job
    stream = STREAM[build][-1]
    assert mode in (6, 7, 21, 25) and trace.unpack(frame + 0xd, 'B') == (mode,) and word(trace, stream + 4) == 1
    before_bank, = trace.unpack(bank_field, 'B')
    gate = word(trace, field)
    assert before_bank in (0, 1)
    visited = []

    def observe(cpu, pc, width, unused):
        visited.append((pc, *registers(cpu, R0, R1, R2, R3)))

    with code_hooks(trace, {reform: observe, publish: observe,
                            **dict.fromkeys(ENCODER[build].ring_locks, return_from_service)}):
        trace.run(start, stop=stop, regs=((R5, context + 0x80), (R6, frame),
                  (R7, 0), (R8, input_job), (SB, 9)))
    after_bank, = trace.unpack(bank_field, 'B')
    slots = trace.unpack(input_job + 0x738, '4I')
    if visited:
        assert gate and after_bank == 1 - before_bank and not word(trace, field)
        assert visited == [(pc, 9, after_bank, after_bank, input_job) for pc in (reform, publish)]
        assert word(trace, input_job + 4) == 4 and len(set(slots)) == 4 and all(slots)
    else:
        assert after_bank == before_bank and word(trace, field) == gate
    return dict(entry=start, gate_field=field, gate=gate, gate_after=word(trace, field),
                bank_field=bank_field, before_bank=before_bank, after_bank=after_bank,
                slots=slots, calls=visited)


def inspect(data, build):
    trace = WaitTrace(data, BUILDS[build][1])
    initialise(trace, REGISTRATION[build])
    result = prepare_fhd_pool(trace, build)
    movie_config = trace.unpack(CFG + 0x4d4, '3B')
    properties_literal, _, _ = SNAPSHOT[build]
    movie_properties = trace.unpack(word(trace, properties_literal), '7I')
    assert movie_properties[3:5] == (0x161e, 0x1620)
    original = map_avc_preset(trace, build, *movie_config[1:])
    alternate = map_avc_preset(trace, build, movie_config[1], 1)
    old_rate = map_avc_preset(trace, build, movie_config[1], 5)
    assert original == dict(preset=PRESET, size=result['card_descriptor']['active'],
                            rate=(120000, 1001), grouping=1, pictures=60)
    assert alternate['preset'] == (1, 6, 0) and alternate['rate'] == (100000, 1000)
    assert old_rate['preset'] == (1, 3, 0) and old_rate['rate'] == (25000, 1000)
    forced = select_movie_mode(trace, build, rate=0)
    previous = select_movie_mode(trace, build, apply_snapshot_filter=True)
    too_tall = select_movie_mode(trace, build, apply_snapshot_filter=True, crop_height=1081)
    assert forced == previous == (7, 9) and too_tall == (0x1d, 6)
    return dict(load_base=BASE, sha256=BUILDS[build][0], build=build, **result,
                config_4d4_to_4d6=movie_config, movie_properties=movie_properties,
                avc=original, alternate_avc_rate=alternate, previous_raw_rate_avc=old_rate,
                bypass_snapshot_filter=forced, previous_movie_mode=previous,
                previous_rate_over_1080=too_tall)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect(load_master(args.master, args.build), args.build), indent=2))


if __name__ == '__main__':
    main()
