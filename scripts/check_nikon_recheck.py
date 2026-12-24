"""Offline stock upper-request recheck. No media or REC injection in a boot."""
import argparse
from hashlib import sha256
from pathlib import Path

from analyze_frame_producer import BUILDS, STACK, STOP
from avc_w8_property import SITES as PROPERTY
from avc_w8_restart import SITES as START
from check_nikon_admission import SITES
from movie_mode2_upper import SITES as UPPER
from run_w8_full_movie import PC as MOVIE
from trace_avc_service import SERVICE
from trace_card_avc import prepare_mutex_pool, source_probe
from trace_mipu_registration import LR, R0, R1, R2, R3, R4, SP, initialise, resume
from trace_mipu_wait import (REGISTRATION, SITES as WAIT, NativeFlags, WaitTrace,
                             code_hooks, registers, word)
from unicorn.arm_const import UC_ARM_REG_R6 as R6

# Evaluator, cached reader, end of the movie mask OR window.
CODE = {'C1.70': (0x10459a96, 0x1045b85c, 0x1034d020),
        'C1.62': (0x10458bc2, 0x1045a988, 0x1034c0fc)}
MSG, OUT, COPY = 0x20008000, 0x20008200, 0x20009000
BASELINE = {0x1b0c: 1, 0x168c: 1, 0x3300: 1, 0x3301: 0, 0x161e: 1,
            0x1620: 4, 0x16a5: 0, 0x1688: 0, 0x16bf: 0, 0x16e2: 0, 0x1906: 0}
# Effective inputs, not saved menu settings. Expected mask without the no-slot bit.
CASES = (
    ('fhd8', {0x16a5: 1}, 0),
    ('fhd10', {}, 0),
    ('log', {0x1688: 1}, 0x200),
    ('hlg', {0x16bf: 1}, 0x400),
    ('uhd8', {0x161e: 2, 0x16a5: 1}, 0),
    ('uhd10', {0x161e: 2}, 0x800),
    ('uhd-log', {0x161e: 2, 0x1688: 1}, 0x800),
    ('uhd-hlg', {0x161e: 2, 0x16bf: 1}, 0x800),
    ('low', {0x3300: 0, 0x16a5: 1}, 0),
    ('low-log', {0x3300: 0, 0x1688: 1}, 0),
    ('low-hlg', {0x3300: 0, 0x16bf: 1}, 0),
    ('secondary', {0x3301: 1, 0x1688: 1}, 0x200),
    ('both', {0x1688: 1, 0x16bf: 1}, 0x200),
    ('eight-log', {0x16a5: 1, 0x1688: 1}, 0x200),
    ('other', {0x16e2: 1}, 0x800),
    ('inhibit', {0x1906: 1, 0x1688: 1}, 0x80000200),
    ('rate0', {0x1620: 0}, 0x800),
    ('rate1', {0x1620: 1}, 0x800),
)


def check(actual, expected, label):
    if actual != expected:
        raise ValueError(f'{label}: got {actual}, expected {expected}')


def verify(image, build):
    check(sha256(image).hexdigest(), BUILDS[build][0], 'stock EG')
    if not __debug__:
        raise RuntimeError('the trace harness requires assertions')
    i = int(build == 'C1.62')
    judge, reader, mode_end = CODE[build]
    request, admit = MOVIE['request'][i], MOVIE['admit'][i]
    start, upper, prop = START[build], UPPER[build], PROPERTY[build]
    t = WaitTrace(image, BUILDS[build][1])
    initialise(t, REGISTRATION[build])
    flags = NativeFlags(t, WAIT[build], capacity=32)
    prepare_mutex_pool(t, flags, build, 32, 0x200c0000)
    cpu = t.cpu

    def call(pc, *args, stop=STOP):
        for reg, value in zip((R0, R1, R2, R3), args):
            cpu.reg_write(reg, value)
        cpu.reg_write(SP, STACK)
        cpu.reg_write(LR, STOP | 1)
        cpu.ctl_flush_tb()
        resume(t, pc, stop, count=3_000_000)

    def send(values):
        t.put(MSG+4, '23I', len(values), *(n for pair in values.items() for n in pair))
        call(start.parameter_receiver, 0, MSG)

    def cached():
        # Optional mask output deliberately requested here, unlike the physical key caller.
        t.put(OUT+4, '2I', 0x55, 0x55)
        call(reader, 0, 0, OUT+4, OUT+8)
        return t.unpack(OUT+4, '2I')

    calls = []

    def enter(uc, pc, width, unused):
        calls.append(registers(uc, LR, R0, R1, R2, R3))

    def measure(name, fields, mask):
        send(BASELINE)
        call(request, OUT)
        check(cached(), (0, 1), name+' base')
        values = {**BASELINE, **fields}
        send(values)
        check(cached(), (0, 1), name+' no scheduled refresh')
        t.put(OUT, 'B', 0xa5)
        calls.clear()
        with code_hooks(t, {judge: enter}):
            call(request, OUT, stop=admit)
        record, pair = registers(cpu, R4, R6)
        check(calls, [(admit-15, 0, 1, record, pair)], name+' upper call')
        check(t.unpack(record+4, '2B'), (2-values[0x161e], {0: 5, 1: 6, 4: 2}[values[0x1620]]),
              name+' format')
        check(t.unpack(record+0x1c, '8I'), (1, values[0x3300], values[0x3301], 0,
                                         1-values[0x16a5], values[0x1688], values[0x16bf],
                                         values[0x16e2]), name+' flags')
        check((word(t, record+0xa8), word(t, record+0x48), word(t, record+0xd0)),
              (values[0x1906], 0, 0), name+' independent conditions')
        check(t.unpack(pair, '2I'), (0, mask | 1), name+' admission')
        body = bytes(cpu.mem_read(record, 0xf0))
        t.advance(admit, STOP, thumb=True)
        check(t.unpack(OUT, 'B'), (0,), name+' no slot')
        check(cached(), (0, mask | 1), name+' after request')

        # Standalone evaluator inputs in scratch RAM, never the active request.
        cpu.mem_write(COPY, body)
        for slot, capacity, extra in ((5, 0, 0x10), (5, 1, 0)):
            t.put(COPY+0x48, 'B', slot)
            t.put(COPY+0xd0, 'I', capacity)
            t.put(OUT+16, '2I', 0x55, 0x55)
            call(judge, 0, 1, COPY, OUT+16)
            check(t.unpack(OUT+16, '2I'), (int(not (mask | extra)), mask | extra),
                  name+' isolated slot')
        return mask

    with source_probe(t):
        call(upper.constructor, stop=SERVICE[build].task_start)
        call(upper.constructor+0x28, stop=upper.constructor+0x46)
        for pc in (prop.locks, prop.dimensions, 0x10100b44, 0x10101044):
            call(pc)
        call(0x10100350, stop=0x1010035c)
        call(prop.subscribe, stop=prop.subscribe+16)
        channel, callback, keys, count = registers(cpu, R0, R1, R2, R3)
        check((channel, callback, count), (0x04180000, start.parameter_receiver | 1, 46), 'subscriber')
        check(set(BASELINE)-set(t.unpack(keys, '46I')), set(), 'unknown input')
        call(SITES[build].mode_tail, stop=mode_end)
        return {name: measure(name, values, mask) for name, values, mask in CASES}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=CODE)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    result = verify(args.master.read_bytes(), args.build)
    print(args.build, 'PASS', len(result), {k: hex(v) for k, v in result.items()})
