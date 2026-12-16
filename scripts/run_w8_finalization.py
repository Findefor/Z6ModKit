"""Private, read-only GDB observations in the pinned full-machine runner."""
import argparse
from pathlib import Path

import run_w8_full_movie as guest

# ARM Thumb virtual PCs: C1.70, C1.62.
SITES = {
    'result': (0x104a4c44, 0x104a3d74),
    'stage': (0x104a493e, 0x104a3a6e),
    'threshold': (0x104a4954, 0x104a3a84),
    'tail': (0x104a513c, 0x104a426c),
    'rounded': (0x104a5158, 0x104a4288),
    'return': (0x104a518a, 0x104a42ba),
    'notice': (0x10488ada, 0x10487c0a),
    'accepted': (0x10488b4c, 0x10487c7c),
    'writer': (0x104a88a8, 0x104a79d8),
    'queued': (0x104a88ac, 0x104a79dc),
    'request': (0x104a7f30, 0x104a7060),
    'file': (0x104a7f34, 0x104a7064),
    'container': (0x104e1e18, 0x104de528),
    'stored': (0x104e1e1c, 0x104de52c),
    **{k: guest.PC[k] for k in ('admit', 'start', 'stop', 'fs_close', 'switch', 'moov', 'join', 'joined', 'close')},
}


def probes(sites, cells):
    import gdb
    import json
    import struct

    log = open('events.jsonl', 'x', buffering=1)
    stream = open('codec.264', 'xb', buffering=0)
    count_cell = 0xc1d4d718 if sites['result'] == 0x104a4c44 else 0xc1d4ac98

    def read(address, size):
        return bytes(gdb.selected_inferior().read_memory(address, size))

    def words(address, count):
        return struct.unpack('<%dI' % count, read(address, count*4))

    def reg(index):
        return int(gdb.parse_and_eval('$r%d' % index)) & 0xffffffff

    def emit(tag, *values):
        print(json.dumps([tag, *values]), file=log)

    def descriptor(ptr):
        n = words(ptr, 1)[0]
        if n not in (2, 4):
            raise ValueError('unexpected NAL count: %d' % n)
        return list(struct.iter_unpack('<3I', read(ptr+4, 12*n)))

    def observe(tag):
        if tag == 'result':
            kind, ptr = words(reg(1), 2)
            if kind & 255 == 4:
                rows = descriptor(ptr)
                for _, size, addr in rows:
                    if size > 6000000 or not 0xf0000000 <= addr < addr+size <= 0x100000000:
                        raise ValueError('unexpected payload')
                    stream.write(read(addr, size))
                emit(tag, rows)
            else:
                emit('signal', kind & 255, words(count_cell, 1)[0])
        elif tag == 'stage':
            emit(tag, reg(0), reg(2), descriptor(reg(1)))
        elif tag == 'threshold':
            emit(tag, reg(1), reg(2), words(count_cell, 1)[0])
        elif tag == 'tail':
            emit(tag, reg(0), words(count_cell, 1)[0], reg(14))
        elif tag in ('rounded', 'return'):
            emit(tag, words(count_cell, 1)[0])
        elif tag in ('notice', 'writer'):
            if tag == 'notice' and reg(0) != 0x420c0003:
                emit('other', reg(0), words(count_cell, 1)[0])
                return
            ptr = reg(1) if tag == 'notice' else reg(2)+4
            n = words(ptr+0x3c8, 1)[0]
            if not 0 < n <= 60:
                raise ValueError('unexpected group count %d' % n)
            emit(tag, words(ptr, 2), list(struct.iter_unpack('<4I', read(ptr+8, n*16))))
        elif tag == 'request':
            n = reg(2)
            if not 0 < n <= 60:
                raise ValueError('unexpected request size')
            emit(tag, list(struct.iter_unpack('<3IB3x2I', read(reg(3), n*24))))
        elif tag == 'container':
            emit(tag, struct.unpack('<3IB3x2I', read(reg(1), 24)))
        elif tag == 'admit':
            emit(tag, *words(reg(6), 2))
        elif tag == 'start':
            emit(tag, read(reg(7), 1)[0])
        elif tag in ('accepted', 'queued', 'file', 'stored'):
            emit(tag, reg(0))
        else:
            emit(tag, reg(0), words(count_cell, 1)[0])

    class Probe(gdb.Breakpoint):
        def stop(self):
            try:
                observe(self.tag)
            except Exception as exc:
                emit('probe_error', self.tag, str(exc))
            return False

    for tag, site in sites.items():
        hook = Probe('*%#x' % site, gdb.BP_HARDWARE_BREAKPOINT, internal=True)
        hook.tag = tag


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=guest.MASTERS)
    for name in ('master', 'upstream', 'output'):
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    parser.add_argument('--stop-ms', type=int, default=0, choices=(0, 40, 120),
                        help='shift the STOP key only, by virtual milliseconds')
    opts = parser.parse_args()
    if opts.stop_ms:
        guest.KEYS['record'] = 'v@20,r@25,r@28.%02d' % (opts.stop_ms//10)
    guest.probes = probes
    guest.PC = SITES
    guest.run(opts.build, opts.master, opts.upstream, opts.output, ['record'])
