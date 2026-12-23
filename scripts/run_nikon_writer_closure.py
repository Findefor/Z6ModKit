"""Observe the unmodified native writer queue between enqueue and FS request."""
import inspect
import os
import sys
from unittest.mock import patch

import run_nikon_drain_stage as drain_stage


# Thumb virtual PCs. The writer paths are relocated as a group, but the
# filesystem close site and RAM queue are checked independently per build.
WRITER_170 = {
    'offer': 0x104A889E,
    'queued': 0x104A88B0,
    'peek1': 0x104A7D50,
    'peek0A': 0x104A7D7A,
    'peek0B': 0x104A7DA6,
    'cutoff1': 0x104A7D64,
    'cutoff0': 0x104A7DBA,
    'route1': 0x104A7D68,
    'route0': 0x104A7DBE,
    'type': 0x104A7E04,
    'close_route': 0x104A7E38,
    'video': 0x104A7EB2,
    'pop': 0x104A7638,
}
LAYOUT = {
    'C1.70': (0xC1F59880, dict(WRITER_170, fs_close=0x104E1694)),
    'C1.62': (0xC1F56E00, dict({tag: pc-0xED0 for tag, pc in WRITER_170.items()}, fs_close=0x104DDDA4)),
}


def observe_writer(queue, sites):
    import gdb
    import json
    import struct

    log = open('writer.jsonl', 'x', buffering=1)

    def words(address, count):
        data = bytes(gdb.selected_inferior().read_memory(address, count*4))
        return struct.unpack('<%dI' % count, data)

    def reg(index):
        return int(gdb.parse_and_eval('$r%d' % index)) & 0xFFFFFFFF

    def item(ptr):
        count, = words(ptr+0x3CC, 1)
        if not 0 <= count <= 60:
            raise ValueError('writer sample count')
        seq, = words(ptr+0x3F4, 1)
        slot = words(ptr, 3+count*4)
        return [seq, list(slot[:3]), [list(slot[i:i+4]) for i in range(3, len(slot), 4)]]

    def occupied():
        count, = words(queue+4, 1)
        if not 0 < count <= 64:
            raise ValueError('uninitialized writer ring')
        array, = words(queue+0x10, 1)
        slots = words(array, 2*count)
        return [[i, item(ptr)] for i, (live, ptr) in enumerate(zip(slots[::2], slots[1::2])) if live]

    def observe(tag):
        if tag == 'offer':
            return [reg(1), item(reg(2))[1:]]
        if tag in ('queued', 'fs_close'):
            return occupied()
        if tag.startswith('peek'):
            result = reg(0)
            ptr, = words(reg(13)+0x408, 1)
            return [result, item(ptr) if result else None]
        if tag.startswith('cutoff'):
            return [reg(0), reg(1), *words(reg(6)+0x40, 2)]
        if tag.startswith('route'):
            return [reg(0), reg(1)]
        if tag in ('type', 'close_route', 'video'):
            return item(reg(13))
        if tag == 'pop':
            sp = reg(13)
            result = reg(0)
            caller, = words(sp+0x3FC, 1)
            return [result, caller, item(sp) if result else None, occupied()]

    class Probe(gdb.Breakpoint):
        def stop(self):
            try:
                payload = observe(self.tag)
                print(json.dumps([self.tag, payload]), file=log)
            except Exception as exc:
                print(json.dumps(['probe_error', self.tag, str(exc)]), file=log)
            return False

    for tag, pc in sites.items():
        hook = Probe('*%#x' % pc, gdb.BP_HARDWARE_BREAKPOINT, internal=True)
        hook.tag = tag


def main():
    if len(sys.argv) < 3 or sys.argv[1] != 'capture' or sys.argv[2] not in LAYOUT:
        raise SystemExit('expected capture with a registered writer observer build')
    queue, sites = LAYOUT[sys.argv[2]]
    observer = inspect.getsource(observe_writer)
    with patch.dict(os.environ, LAB_QMP_BARRIER='1'):
        drain_stage.main(f'\n{observer}\nobserve_writer({queue!r}, {sites!r})\n')


if __name__ == '__main__':
    main()
