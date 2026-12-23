"""Simultaneous read-only PCM producer, copy, pad, queue and writer observations."""
import inspect
import os
import sys

import run_nikon_writer_service as service

SITES = dict(head=0x10390046, tail=0x10390152, branch=0x1039012E,
             source=0x10487A5C, accepted=0x10487A84,
             copy=0x104877BC, copied=0x104877C0, pad=0x10487B30, padded=0x10487B34,
             drain=0x10487B6C, offer=0x104A88CC, pushed=0x104A88D0,
             sent=0x104A7A3C)


def sites(build):
    if build == 'C1.70':
        return SITES
    if build == 'C1.62':
        return {k: v-(0xD14 if v < 0x10400000 else 0xED0) for k, v in SITES.items()}
    raise ValueError(build)


def observe_pcm(points):
    import gdb
    import hashlib
    import json
    import struct

    out = open('lifetime.jsonl', 'x', buffering=1)
    pending = {}

    def reg(n):
        return int(gdb.parse_and_eval('$r%d' % n)) & 0xFFFFFFFF

    def read(address, n):
        if not 0 < n <= 0x18000:
            raise ValueError('invalid PCM size')
        return bytes(gdb.selected_inferior().read_memory(address, n))

    def pair(ptr):
        return struct.unpack('<II', read(ptr, 8))

    def digest(ptr, size):
        return hashlib.sha256(read(ptr, size)).hexdigest()

    def observe(tag):
        a, b, c = reg(0), reg(1), reg(2)
        if tag in ('head', 'tail'):
            return [*pair(a), *pair(b)]
        if tag == 'branch':
            return [c, *pair(reg(4))]
        if tag == 'source':
            return [a, b, c, reg(14), digest(a, b)]
        if tag in ('accepted', 'pushed', 'drain'):
            return [a]
        if tag in ('copy', 'pad'):
            pending['copied' if tag == 'copy' else 'padded'] = (a, c)
            return [a, b, c, digest(b, c) if tag == 'copy' else None]
        if tag in ('copied', 'padded'):
            return [digest(*pending.pop(tag))]
        if tag == 'offer':
            ptr, size = pair(c)
            return [a, b, ptr, size, digest(ptr, size)]
        if tag == 'sent':
            ptr, unit, flag, count = struct.unpack('<IIII', read(b, 16))
            return [ptr, unit, flag, count, digest(ptr, unit*count)]
        raise ValueError(tag)

    class Probe(gdb.Breakpoint):
        def stop(self):
            try:
                print(json.dumps([self.tag, observe(self.tag)]), file=out)
            except Exception as exc:
                print(json.dumps(['probe_error', self.tag, str(exc)]), file=out)
            return False

    for tag, pc in points.items():
        hook = Probe('*%#x' % pc, gdb.BP_HARDWARE_BREAKPOINT, internal=True)
        hook.tag = tag


if __name__ == '__main__':
    if os.getenv("LAB_PCM") != "1" or "LAB_RX_PARTIAL" in os.environ:
        raise SystemExit("use marked completion-only RX")
    build = sys.argv[2]
    closure = service.closure
    ring, points = closure.LAYOUT[build]
    closure.drain_stage.main(
        '\n'+inspect.getsource(closure.observe_writer)+f'\nobserve_writer({ring!r}, {points!r})\n'
        +inspect.getsource(service.observe_service)+f'\nobserve_service({service.sites(build)!r})\n'
        +inspect.getsource(observe_pcm)+f'\nobserve_pcm({sites(build)!r})\n')
