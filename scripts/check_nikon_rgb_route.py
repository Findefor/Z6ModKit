"""Trace an explicit snapshot bridge to stock RGB windows; no live capture claim."""
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1, UC_ARM_REG_R2 as R2,
                               UC_ARM_REG_R4 as R4, UC_ARM_REG_R5 as R5, UC_ARM_REG_R8 as R8,
                               UC_ARM_REG_R9 as R9, UC_ARM_REG_R11 as R11, UC_ARM_REG_SP as SP,
                               UC_ARM_REG_LR as LR, UC_ARM_REG_PC as PC)

from analyze_frame_producer import ARG, BASE, BUILDS, CFG, CTX, JOB, OBJ, STACK, STOP
from check_nikon_bank_index import (MIPU, OUTPUT, OUTPUT_OFFSETS, PAYLOAD, PRODUCER, RGB, WINDOW,
                                    SITES as UPLOAD, digest)
from check_nikon_ddc import Input, RegisterReplay, responder
from check_nikon_output import apply_output, SNAPSHOT
from check_nikon_profile import apply_saved_profile, validate_profile
from trace_profile_readers import DRIVER, SITES, SITES_READERS, ReaderTrace, reader_inputs

# Runtime Thumb entry points for curve, serializer, profile ID, refresh.
SITES_RGB = {
    'C1.70': (0x1038243e, 0x102d4930, 0x103668ea, 0x10362802),
    'C1.62': (0x10381a96, 0x102d457c, 0x10365e12, 0x10361d2a),
}
HLG = {'C1.70': 0x11c19094, 'C1.62': 0x11c00704}
CONTEXT = 0x31000000


class RouteTrace(ReaderTrace):
    def memory_helper(self, cpu, address, size, unused):
        count = cpu.reg_read(R2)
        if address == self.s.copy and count in (24, 32, 52, 64, 84, 128, 176, 204, 336):
            cpu.mem_write(cpu.reg_read(R0), bytes(cpu.mem_read(cpu.reg_read(R1), count)))
            cpu.reg_write(PC, cpu.reg_read(LR))
        elif address == self.s.clear and cpu.reg_read(R1) in (40, 64, 84):
            cpu.mem_write(cpu.reg_read(R0), bytes(cpu.reg_read(R1)))
            cpu.reg_write(PC, cpu.reg_read(LR))
        else:
            super().memory_helper(cpu, address, size, unused)

    def call(self, pc, arg, stop=STOP):
        for register, value in [(R0, arg), (SP, STACK), (LR, STOP | 1)]:
            self.cpu.reg_write(register, value)
        self.cpu.emu_start(pc | 1, stop, count=2_500_000)
        assert self.cpu.reg_read(PC) == stop


def selected(image, build, name, lib):
    override = name in ('nlog', 'hlg')
    g = RegisterReplay(build, image, Input(request=int(name == 'nlog')), lib,
                       profile=name if override else None)
    try:
        display = g.replay()
        assert g.device.counts() == [32, 32, 32, 256] and display['sink'] == 1
        if not override:
            apply_saved_profile(g, name)
        row = apply_output(g)
        pic = row['snapshot']
        if not override:
            validate_profile(build, name, True, pic)
        assert pic['format'] == [0, 1, 4] and pic['flags'] == 4 and row['job'] == 9
        assert row['mode'] == {'nlog': 21, 'hlg': 25}.get(name, 7)
        assert pic['depth_tone'] == [0, 0, int(name == 'nlog'), int(name == 'hlg')]
        return row, bytes(g.cpu.mem_read(SNAPSHOT, 0x2ce6))
    finally:
        g.detach()


def route(image, build, row, snapshot, base, *, refresh=True, vary_index=False, vary_cache=False):
    # Copy the snapshot only. Never transfer absolute guest stack/worker
    # state between these fragments. ROM pointers are on the same master.
    t = RouteTrace(image, BUILDS[build][1])
    cpu = t.cpu
    helper = t.s.copy + 0x68
    cpu.hook_add(UC_HOOK_CODE, t.memory_helper, begin=helper, end=helper)
    cpu.mem_write(CFG, snapshot)
    result = serialize(t, build, row, snapshot, vary_index=vary_index, vary_cache=vary_cache)
    enum = result['serialized'][0]
    settings, init = CFG+0x1500, SITES_RGB[build][-1]
    result['refresh'] = refresh
    cpu.mem_map(CONTEXT, 0x5000)
    t.put(CONTEXT+0x18, 'I', OUTPUT)
    t.put(CONTEXT+0x24, 'I', CONTEXT+0x4000)
    t.put(CONTEXT+0x28, 'I', settings)
    t.put(CONTEXT+0x14, 'B', int(refresh))
    # No supplied RGB pointers or data. Check for an untouched negative.
    for offset in OUTPUT_OFFSETS:
        cpu.mem_write(OUTPUT+offset, b'\xa5' * WINDOW)
    stop = PRODUCER[build] + (0x18 if enum else 0x254)
    t.call(init, CONTEXT, stop if refresh else init+0x126)
    if not refresh:
        assert all(cpu.mem_read(OUTPUT+k, WINDOW) == b'\xa5' * WINDOW for k in OUTPUT_OFFSETS)
        return None, result
    chooser, store, _, log_source, _ = UPLOAD[build]
    if enum:
        source, = t.unpack(CONTEXT+0x3dc4, 'I')
        assert source == (log_source if enum == 1 else HLG[build])
        result['override_rom'] = hex(source)
        for i, offset in enumerate(OUTPUT_OFFSETS):
            start = source - BASE + PAYLOAD*i
            assert cpu.mem_read(OUTPUT+offset, WINDOW) == image[start:start+PAYLOAD] + bytes(2)
    cpu.mem_map(MIPU, 0x6000)
    writes = []
    def observe(cpu, access, addr, size, value, unused):
        writes.append((cpu.reg_read(PC), addr, size))
    cpu.hook_add(UC_HOOK_MEM_WRITE, observe, begin=MIPU, end=MIPU+0x5fff)
    tables = bytearray(base)
    for i, (src, dst) in enumerate(zip(OUTPUT_OFFSETS, RGB)):
        t.run(chooser, CTX, i % 2, i // 2, OUTPUT+src)
        payload = cpu.mem_read(MIPU+dst, WINDOW)
        assert payload == cpu.mem_read(OUTPUT+src, WINDOW)
        tables[dst:dst+WINDOW] = payload
    assert writes == [(store, MIPU+off+k, 4) for off in RGB for k in range(0, WINDOW, 4)]
    result['rgb_sha256'] = [digest(tables[off:off+WINDOW]) for off in RGB]
    return bytes(tables), result


def serialize(t, build, row, snapshot, *, vary_index=False, vary_cache=False):
    """Run the original reader and serializer before any refresh request."""
    cpu = t.cpu
    assert t.unpack(CFG+0x2ce5, 'B') == (1,)
    reuse, _, narrow, _, cache, _, wide, args = reader_inputs(t, build, row['mode'], None)
    s, p = SITES_READERS[build], SITES[build]
    curve, serializer, profile_id, _ = SITES_RGB[build]
    t.run(p.profile_convert, CFG+0x4f0, wide+0x18, wide+0x26)
    assert list(t.unpack(wide+0x1c, '3B')) == row['snapshot']['converted']
    t.run(p.second_record, stop=p.second_record+0x2e,
          regs=((R4, wide+0x76), (R5, CTX), (R8, 0), (R9, 1), (R11, 1)))
    enum, = t.unpack(wide+0x7a, 'B')
    assert enum == t.unpack(ARG+0xa00+0x57, 'B')[0]
    assert enum == {7: 0, 21: 1, 25: 2}[row['mode']]
    assert reuse == t.unpack(wide+0x7e, 'B')[0] == int(enum != 0)
    t.run(s.mode_switch+0xde, stop=s.mode_switch+0x10c, regs=((R4, CTX), (R5, OBJ), (R8, 0)))
    start = DRIVER[build].output_args
    t.run(start, stop=start+0x12, regs=((R2, STACK+0x38), (R4, JOB)))
    settings, = t.unpack(JOB+0xd4, 'I')
    assert settings == CFG+0x1500
    # Non-profile auxiliaries are synthetic zero records. The last is writable.
    for i, off in enumerate((0x1c, 0x20, 0xc4, 0xc8, 0xec)):
        t.put(JOB+off, 'I', ARG+0x2000+0x200*i)
    if vary_cache:
        t.put(cache+0xe, '3B', 19, 21, 23)
    t.run(s.reuse, stop=s.reuse+0x38, regs=((R4, JOB), (R5, args)))
    normalized, = t.unpack(JOB+0x148, 'I')
    assert normalized == (cache if reuse else JOB+0x24)
    t.run(profile_id, t.unpack(wide+0x18, 'H')[0])
    t.put(JOB+0xf0, 'B', cpu.reg_read(R0))
    if vary_index:
        assert not enum and t.unpack(normalized+6, '2B') == (0, 0)
        t.put(normalized+6, 'B', 1)
    RouteTrace.call(t, curve, JOB)
    # Poison the serialized destinations; neither can pass as a stale zero.
    for offset in (8, 0x52):
        t.put(settings+offset, 'B', 0xa5)
    t.run(serializer, JOB, stop=serializer+0x1f0)
    index, = t.unpack(settings+0x52, 'B')
    assert index == t.unpack(JOB+0x604, 'B')[0] == int(enum == 0 and not vary_index)
    assert t.unpack(settings+8, 'B') == (enum,)
    result = dict(mode=row['mode'], converted=row['snapshot']['converted'], narrow=narrow,
                  reuse=reuse, triplet=t.unpack(normalized+0xe, '3B'), serialized=[enum, index],
                  selector_input=t.unpack(normalized+6, '2B'), profile_sha256=digest(snapshot[0x4f0:0x548]))
    return result


def profiles(image, build, base):
    tables, observations = {}, {}
    with responder() as lib:
        for name in ('STANDARD', 'NEUTRAL', 'nlog', 'hlg'):
            row, snapshot = selected(image, build, name, lib)
            tables[name], observations[name] = route(image, build, row, snapshot, base)
            _, cache = route(image, build, row, snapshot, base, vary_cache=True)
            observed = observations[name]
            assert cache['triplet'] == ((19, 21, 23) if observed['reuse'] else observed['triplet'])
            observed['cache_control'] = cache['triplet']
            if not observed['reuse']:
                _, control = route(image, build, row, snapshot, base, vary_index=True)
                assert control['triplet'] == observed['triplet'] and control['serialized'] == [0, 0]
                assert control['rgb_sha256'][::2] == observed['rgb_sha256'][::2]
                assert all(a != b for a, b in zip(control['rgb_sha256'][1::2], observed['rgb_sha256'][1::2]))
                observed['index_control'] = control
            _, observations[name+'_held'] = route(image, build, row, snapshot, base, refresh=False)
    assert observations['STANDARD']['triplet'] != observations['NEUTRAL']['triplet']
    assert tables['STANDARD'] == tables['NEUTRAL'] and len(set(tables.values())) == 3
    return tables, observations
