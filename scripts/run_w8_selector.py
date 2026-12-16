"""Private, networkless trace of original rule arguments and collector output."""
import argparse
from pathlib import Path
from unittest.mock import patch

import run_w8_full_movie as full

SITES = dict(startup=0x10353c3c, mode=0x10353c66, init=0x1035c128, set_gate=0x1035c130,
             worklist=0x10353b7c, incoming=0x106bf1d8, update=0x103563fe,
             check_override=0x103564ca, check_force=0x103564ee, check_gate=0x10356512,
             before=0x1033a91c, rule=0x1033a8b6, raw=0x1033a8da, result=0x1033a8f2,
             submit=0x1033a906, done=0x1033a90a, leave=0x1033a910,
             hlg=0x1033a98c, profile=0x1035bebe, admit=0x1045a69e, start=0x1045a89a,
             stop=0x1045b990, close=0x104738ec)
CONFIRM = dict(startup=0x10352d04, mode=0x10352d2e, init=0x1035b1d4, set_gate=0x1035b1dc,
               worklist=0x10352c44, incoming=0x106c1ef4, update=0x103554c2,
               check_override=0x1035558e, check_force=0x103555b2, check_gate=0x103555d6,
               before=0x10339fa8, rule=0x10339f42, raw=0x10339f66, result=0x10339f7e,
               submit=0x10339f92, done=0x10339f96, leave=0x10339f9c,
               hlg=0x1033a018, profile=0x1035af6a, admit=0x104597ca, start=0x104599c6,
               stop=0x1045aabc, close=0x10472a18)


def probes(sites, cells):
    """Injected by the existing launcher into GDB Python. All probes read only."""
    import gdb
    import json
    log = open('events.jsonl', 'w', buffering=1)
    if sites['rule'] == 0x1033a8b6:
        live = (0xc253e23c, 0xc25730e8, 0xc253daa8, 0xc23c8b6c, 0xc23c8bf0, 0xc23c8bfc)
        mode_cell, latch = 0xc253e360, 0xc1866d50
        work, desc, gate_read = 0xc23b7e28, 0x11906fa0, 0x102cad72
    else:
        live = (0xc253b594, 0xc257043c, 0xc253ae00, 0xc23c5ecc, 0xc23c5f50, 0xc23c5f5c)
        mode_cell, latch = 0xc253b6b8, 0xc18668d8
        work, desc, gate_read = 0xc23b51a8, 0x118ee6e8, 0x102ca9be

    def mem(address, size=4):
        return int.from_bytes(gdb.selected_inferior().read_memory(address, size), 'little')

    def vec(address, count):
        return [mem(address+4*i) for i in range(count)]

    def reg(i):
        return int(gdb.parse_and_eval('$r%d' % i)) & 0xffffffff

    def emit(tag, *values):
        print(json.dumps([tag, *values]), file=log)

    def state():
        return [mem(x) for x in live]

    def observe(tag):
        if tag == 'startup':
            emit(tag, reg(0), mem(mode_cell), mem(latch), mem(reg(13)+16))
        elif tag == 'mode':
            emit(tag, reg(5), mem(reg(13)+16))
        elif tag == 'init':
            emit(tag, reg(0), mem(reg(7)+4, 1), state())
        elif tag == 'set_gate':
            emit(tag, reg(0), reg(1))
        elif tag == 'worklist':
            n = mem(reg(5)+0x38)
            indexes = [i for i in range(min(n, 515)) if mem(work+4*i) == desc]
            emit(tag, mem(reg(13)+0x1b4, 1), n, indexes)
        elif tag in ('incoming', 'update'):
            emit(tag, reg(14), reg(0), [mem(reg(0)+i, 1) for i in (0x44, 0x45, 0x50)])
        elif tag.startswith('check_'):
            emit(tag, reg(5), reg(6), reg(0), reg(1))
        elif tag in ('before', 'rule', 'hlg'):
            emit(tag, reg(0), reg(1), reg(14), mem(reg(5)+12, 1), vec(reg(1), 5 if tag == 'hlg' else 6),
                 state(), vec(reg(3), 2))
        elif tag == 'raw':
            emit(tag, reg(0))
        elif tag == 'result':
            emit(tag, mem(reg(13)))
        elif tag == 'submit':
            emit(tag, reg(0), mem(reg(1)), mem(reg(2)), vec(reg(3), 2))
        elif tag == 'done':
            q = reg(9)
            cap, n, keys, values = vec(q, 4)
            last = [mem(ptr+4*(n-1)) for ptr in (keys, values)] if 0 < n <= cap else []
            emit(tag, reg(0), cap, n, last)
        elif tag == 'leave':
            emit(tag, reg(8), mem(reg(9)+0x110))
        elif tag in ('gate', 'request', 'effective', 'override', 'force'):
            pc, sp = reg(15), reg(13)
            if tag == 'gate' and pc == gate_read:
                emit(tag, pc, reg(0), reg(1), reg(7)+4*reg(4), reg(8)+4*reg(4), mem(sp+20))
            else:
                emit(tag, pc, state())
        elif tag == 'admit':
            emit(tag, vec(reg(6), 2), state())
        elif tag == 'start':
            emit(tag, mem(reg(7), 1), state())
        elif tag == 'profile':
            emit(tag, reg(1), state())
        else:
            emit(tag, reg(0), state())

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
    for tag, cell in zip(('request', 'effective', 'gate', 'override', 'force'), live[1:]):
        kind = gdb.WP_ACCESS if tag == 'gate' else gdb.WP_WRITE
        hook = Probe('*(unsigned int*)%#x' % cell, gdb.BP_WATCHPOINT, wp_class=kind, internal=True)
        hook.tag = tag


def capture(build, master, upstream, output, case):
    if build == 'C1.70':
        with patch.multiple(full, PC={}, PROFILE_SITES=SITES, probes=probes):
            full.run(build, master, upstream, output, [case])
        return
    # The earlier paired-profile fixture is C1.70-only. Use the original
    # C1.62 recording case with a verified saved-setting tuple, no live edit.
    prepare = full.prepare

    def saved(tools, index, image):
        drive, st, layout, settings, frames = prepare(tools, index, image)
        if index != 1 or [st.cell(image, key) for key in (0x126e, 0x1688, 0x1b28)] != [
                (0xc257043c, 4), (0xc253ae00, 4), (0xc253b6b8, 4)]:
            raise ValueError('unexpected C1.62 descriptors')
        return drive, st, layout, settings+[(0x126e, full.PROFILE_CASES[case])], frames

    pc = {k: (SITES[k], v) for k, v in CONFIRM.items()}
    with patch.multiple(full, PC=pc, prepare=saved, probes=probes):
        full.run(build, master, upstream, output, ['record'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('master', 'upstream', 'output'):
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    parser.add_argument('case', choices=full.PROFILE_CASES)
    parser.add_argument('--build', choices=full.MASTERS, default='C1.70')
    args = parser.parse_args()
    capture(args.build, args.master, args.upstream, args.output, args.case)
