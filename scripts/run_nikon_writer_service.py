"""Read-only dispatcher and ordinary writer readiness, alongside the #101 queue."""
import inspect
import sys

import run_nikon_writer_closure as closure

SITES = dict(dispatch=0x104A8024, mode=0x104A8042, counts=0x104A7FA4,
             result=0x104A8020, wait=0x104A7FFE, signal=0x104A8010,
             flush=0x104A8032, select=0x104A8056, audio=0x104A797E,
             submit=0x104A7A3C, returned=0x104A7A40, closing=0x104A779E,
             latch=0x104A77B4, release=0x104A77C6, fs=0x104A77D6)


def sites(build):
    return {k: v-(0xED0 if build == 'C1.62' else 0) for k, v in SITES.items()}


def observe_service(points):
    import gdb
    import json
    import struct

    out = open('service.jsonl', 'x', buffering=1)

    def reg(n):
        return int(gdb.parse_and_eval('$r%d' % n)) & 0xFFFFFFFF

    def word(address):
        return struct.unpack('<I', bytes(gdb.selected_inferior().read_memory(address, 4)))[0]

    def read(tag):
        if tag == 'dispatch':
            return [reg(0), reg(1), reg(14)]
        if tag == 'audio':
            return [reg(0), reg(5), word(reg(13)+0x84) if reg(0) else None]
        if tag == 'submit':
            return [word(reg(1)+i*4) for i in range(4)]
        if tag in ('closing', 'latch'):
            return [reg(1), reg(8), reg(7), reg(6), reg(0), reg(4), word(reg(5)+0x24)]
        if tag in ('mode', 'returned'):
            return [reg(0)]
        if tag == 'counts':
            return [reg(7), reg(2), reg(14), reg(0), word(reg(0)+0xb0),
                    word(reg(0)+0xb8), word(reg(0)+0xbc)]
        if tag in ('result', 'wait', 'signal'):
            return [reg(5), reg(4), word(reg(4)), word(reg(4)+0x24), word(reg(4)+0x28)]
        return []

    class Gate(gdb.Breakpoint):
        def stop(self):
            try:
                print(json.dumps([self.tag, read(self.tag)]), file=out)
            except Exception as exc:
                print(json.dumps(['probe_error', self.tag, str(exc)]), file=out)
            return False

    for tag, pc in points.items():
        hook = Gate('*%#x' % pc, gdb.BP_HARDWARE_BREAKPOINT, internal=True)
        hook.tag = tag


if __name__ == '__main__':
    build = sys.argv[2]
    ring, points = closure.LAYOUT[build]
    closure.drain_stage.main(
        '\n'+inspect.getsource(closure.observe_writer)+f'\nobserve_writer({ring!r}, {points!r})\n'
        +inspect.getsource(observe_service)+f'\nobserve_service({sites(build)!r})\n')
