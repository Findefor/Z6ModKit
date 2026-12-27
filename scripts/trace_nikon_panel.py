"""Stock DisSvC and display decision slices. Synthetic inputs, never a guest edit."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import NamedTuple

from analyze_frame_producer import BASE, BUILDS, ARG
from check_nikon_producer import require
from check_nikon_panel import verify_mask
from trace_card_format import ensure_page
from trace_mipu_wait import WaitTrace, R0, R1, R2, R4, R5, R7, SP
from unicorn.arm_const import (UC_ARM_REG_R6 as R6, UC_ARM_REG_R8 as R8,
                               UC_ARM_REG_R9 as R9, UC_ARM_REG_R10 as R10)


class Sites(NamedTuple):
    bind: int
    register: int
    init: int
    listener: int
    queue: int
    packet: int
    decoder: int
    matrix: int
    consumer: int
    getter: int
    guard: int
    output: int
    set_candidate: int
    status: int
    status_test: int
    sender: int
    consume: int
    template: int
    change: int
    live: int
    old: int
    flag: int


SITES = {
    'C1.70': Sites(0x1036ac14, 0x103a286e, 0x1047372a, 0x1044cabe, 0x10448fc0,
                   0xc1d0e1d0, 0x10447aee, 0x107a6c5c, 0x1044cdd8, 0x1057e690,
                   0x1063477c, 0xc181b47c, 0x10634fa0, 0xc181c9c4, 0x10635176,
                   0x1063630e, 0x10356350, 0xc23b8e94, 0x10542a50, 0xc256142c,
                   0x10634b9a, 0x10634e98),
    'C1.62': Sites(0x1036a418, 0x103a1b42, 0x10472856, 0x1044bbfe, 0x10448100,
                   0xc1d0b750, 0x10446c2e, 0x107a40dc, 0x1044bf18, 0x10578eb0,
                   0x10638d0c, 0xc181b21c, 0x10639526, 0xc181c764, 0x106396fa,
                   0x1063a836, 0x10355414, 0xc23b6214, 0x1053eed8, 0xc255e780,
                   0x1063912a, 0x10639418),
}
SERVICE, DESCRIPTOR, INPUT = 0xc1808910, 0xc1803964, 0x04282018


def initialize(t, s):
    src, dst, size, copier = t.unpack(0x10034000, '4I')
    require(dst == 0xc1800000 and copier == 0x1002006c and size > 0x891c, 'CRT')
    t.cpu.mem_map(dst, 0x100000)
    t.cpu.mem_write(dst, bytes(t.cpu.mem_read(src, size)))
    for addr in (INPUT, s.packet, s.template):
        ensure_page(t, addr)
    t.run(0x10200eac)
    mapping = t.cpu.reg_read(R0)
    t.run(s.bind, mapping)
    index, = t.unpack(mapping + 2 * 0x5f, 'H')
    matches = [p for p in range(dst+0x249c, dst+0x249c+232*56, 56)
               if t.unpack(p, 'H') == (index,)]
    require(index == 0x5f and matches == [DESCRIPTOR]
            and t.unpack(DESCRIPTOR, '4I') == (index, 2, INPUT, INPUT+256)
            and t.unpack(DESCRIPTOR+3*56, '3I') == (0x62, 5, INPUT), 'wrong input')
    t.run(s.register, index, matches[0])
    t.run(s.init)
    t.run(s.init+0x34, s.listener | 1)
    require(t.unpack(SERVICE+1, 'BHII') == (0, index, s.listener | 1, DESCRIPTOR), 'binding')
    return hex(src + DESCRIPTOR - dst)


def event(t, s, value):
    """Check queue arguments and, separately, decode the same packet. No scheduler."""
    require(t.cpu.reg_read(R0) == s.packet
            and t.unpack(s.packet+0x10, 'II') == (0x42060016, value), 'event payload')
    t.run(s.decoder, s.packet, ARG, ARG+4, ARG+8)
    family, column = (t.unpack(ARG+k, 'B')[0] for k in (0, 4))
    require(t.cpu.reg_read(R0) == 1 and (family, column) == (1, 15), 'event decode')
    for state in range(5):
        cell = s.matrix + ((5*family + state)*18 + column)*4
        require(t.unpack(cell, 'I') == (s.consumer | 1,), 'different consumer')
    # A non-null downstream registration is an input to this separate window.
    t.put(0xc1808554+0x34, 'I', ARG)
    t.put(ARG+0x1ccc, 'I', 1)
    t.run(s.consumer, s.packet, stop=s.consumer+0x16)
    require((t.cpu.reg_read(R0), t.cpu.reg_read(R1)) == (0x42060200, value), 'forward')


def guard(t, s, getter):
    results = []
    for candidate in range(5):
        t.run(s.set_candidate, candidate)
        t.run(s.guard, stop=s.guard+(0x10 if getter == 3 else 0x2e))
        require(t.cpu.reg_read(R4) == candidate, 'wrong candidate')
        if getter == 3:
            # Analyze membership only. Omit the side-effect call; its result
            # is not an operand of the test. Do not model its effects.
            t.run(s.guard+0x14, stop=s.guard+0x20)
        results.append(t.cpu.reg_read(R5))
    require(results == ([1, 0, 0, 1, 1] if getter == 3 else [0]*5), 'guard')
    return results


def resolve(t, s, second):
    """Conditional comparison only: old logical 2, candidate 0, measured first predicates."""
    pairs = []
    for request, first in ((3, 1), (4, 0)):
        t.run(s.set_candidate, 0)
        t.put(s.output+0x20, 'I', first)
        t.run(s.guard+0x17a, second, stop=s.guard+0x198,
              regs=((R4, s.output), (R5, 0), (R6, request), (R7, first),
                    (R8, 2), (R9, 0), (R10, 0)))
        pairs.append([t.cpu.reg_read(R5), t.cpu.reg_read(R9)])
    require(pairs == [[2, 0], [2, 0] if second else [0, 1]], 'selection or change flag')
    return pairs


def service(t, s):
    rows = []
    start = s.init-0x6e
    # Eye-only change, isolated mismatch cancelled by agreement, then two
    # consecutive lows and two highs. The first call seeds without posting.
    sequence = [(36, 2, 0), (4, 2, 0), (0, 2, 1), (4, 2, 0),
                (0, 2, 1), (0, 1, 0), (4, 1, 1), (4, 2, 0)]
    for i, (word, saved, count) in enumerate(sequence):
        t.put(INPUT, 'I', word)
        post = i > 0 and saved != sequence[i-1][1]
        if i == 0:
            t.run(start, stop=start+0x14)
        else:
            t.run(start+0x1e, stop=s.queue if post else start+0x14, regs=((R4, SERVICE), (R6, 0)))
        require(t.unpack(SERVICE, 'BB') == (saved, count), 'debounce')
        if post:
            event(t, s, saved)
        t.run(s.getter, 1)
        mapped = t.cpu.reg_read(R0)
        require(mapped == (0, 1, 3)[saved], 'getter')
        membership = guard(t, s, mapped)
        rows.append([word, saved, count, post, mapped, membership, resolve(t, s, membership[0])])
    return rows


def low_seed(image, build, s):
    """A separate initial low level, without a prior transition or queue delivery."""
    t = WaitTrace(image, BUILDS[build][1])
    initialize(t, s)
    t.put(INPUT, 'I', 0x20)
    t.run(s.init-0x6e, stop=s.init-0x5a)
    t.run(s.getter, 1)
    value = t.cpu.reg_read(R0)
    require(t.unpack(SERVICE, 'BB') == (1, 0) and value == 1, 'low seed')
    return resolve(t, s, guard(t, s, value)[0])


def synchronous(t, s):
    """Conditional on a real switch. No simulated return from a property getter."""
    ensure_page(t, s.live)
    rows = []
    for flag, status in ((0, 2), (1, 2), (2, 2), (0, 0), (0, 3), (0, 4)):
        for old in (1, 4):
            for live in (1, 0):
                t.put(s.output+1, 'B', flag)
                t.put(s.output+0x1c, 'I', old)
                t.put(s.status, 'B', status)
                t.put(s.live, 'I', live)
                t.run(s.old)
                word = t.cpu.reg_read(R0)
                t.run(s.flag)
                captured = t.cpu.reg_read(R0)
                require(word == old and captured == int(flag == 1), 'source word or saved flag')
                send = not captured and status not in (0, 3, 4)
                t.run(s.change, stop=s.sender if send else s.change+0x1c,
                      regs=((R5, 1), (R6, captured), (R7, word)))
                args = [t.cpu.reg_read(r) for r in (R0, R1, R2)] if send else None
                if send:
                    require(args == [int(old == 1), 1-live, int(old != 1)], 'wrong caller')
                rows.append([flag, status, old, live, args])
    return rows


def early(t, s):
    status = []
    for value in range(5):
        t.put(s.status, 'B', value)
        t.run(s.status_test)
        status.append(t.cpu.reg_read(R0))
    require(status == [0, 1, 1, 0, 0], 'status test')
    cases = []
    for args, mask, result in (((1, 0, 0), 1, 4), ((0, 1, 0), 2, 1),
                               ((1, 1, 0), 3, 0), ((0, 0, 1), 4, 5), ((0, 1, 1), 6, 1)):
        t.run(s.sender, *args, stop=s.sender+0x2c)
        actual, = t.unpack(t.cpu.reg_read(SP)+8, 'I')
        require(actual == mask, 'packet mask')
        # Separate CPU0 windows. Direction 0, initial template 5. Stop before
        # the 40000114 helper; the third bit test is independent of its return.
        t.put(s.template, 'I', 5)
        t.run(s.consume+0x12, stop=s.consume+0x30, regs=((R6, 0), (R7, actual)))
        first, = t.unpack(s.template, 'I')
        t.run(s.consume+0x30, stop=s.consume+(0x4c if mask & 2 else 0x56))
        t.run(s.consume+0x56, stop=s.consume+0x6c)
        last, = t.unpack(s.template, 'I')
        require(first == (4 if mask & 1 else 5) and last == result, 'wrong lane')
        require(verify_mask(actual, 5, last) == (mask in (2, 3, 6)), 'mask classification')
        cases.append([args, actual, first, last])
    return dict(status=status, masks=cases, switches=synchronous(t, s))


def trace(image, build):
    require(sha256(image).hexdigest() == BUILDS[build][0], 'wrong master')
    t = WaitTrace(image, BUILDS[build][1])
    s = SITES[build]
    return dict(build=build, base=hex(BASE), descriptor_rom=initialize(t, s),
                samples=service(t, s), low_seed=low_seed(image, build, s), early=early(t, s))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    print(json.dumps(trace(args.master.read_bytes(), args.build)))
