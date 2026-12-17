"""Private C1.70 depth contrast; same timed keys, no guest calls or live edits."""
import argparse
from pathlib import Path
from unittest.mock import patch

import run_w8_selector as selector
import run_w8_selector_input as previous


SITES = {
    **{k: previous.SITES[k] for k in ('choice', 'key', 'depth', 'source', 'fetch', 'table',
                                     'decision', 'stored')},
    **{k: selector.SITES[k] for k in ('rule', 'done', 'profile', 'check_gate', 'worklist',
                                     'start', 'stop')},
    'initial': 0x104db436, 'monitor': 0x10471bd6, 'edge': 0x10471c54,
    'read': 0x10471af0, 'classify': 0x10471bb2, 'publish': 0x10471c98,
    'dispatch': 0x104dac72, 'handler': 0x104dfb4a, 'store': 0x104dfb0a,
}

# Optional, separate observer arm. Never sample MMIO from the debugger.
TRANSPORT = {
    'config_return': 0x10471b38,
    'prepare_return': 0x10471aac, 'command': 0x1048188c,
    'irq_status': 0x1048189e, 'completion': 0x10471ce2,
    'wait_return': 0x10471ac8, 'base_return': 0x10471b46, 'setup_return': 0x10471cac,
}


def probes(sites, cells):
    """Injected by run_w8_full_movie into GDB Python. All probes are read-only."""
    import gdb
    import json
    log = open('events.jsonl', 'w', buffering=1)
    target = 0xc1d0d390
    seen = set()

    def mem(address, size=4):
        return int.from_bytes(gdb.selected_inferior().read_memory(address, size), 'little')

    def reg(i):
        return int(gdb.parse_and_eval('$r%d' % i)) & 0xffffffff

    def emit(tag, *values):
        print(json.dumps([tag, *values]), file=log)

    def state():
        return [mem(k) for k in (0xc25730e4, 0xc25730e8, 0xc253daa8, 0xc23c8b6c)]

    def observe(tag):
        if tag in ('initial', 'store', 'monitor', 'read'):
            emit(tag, reg(14), mem(target, 1))
        elif tag == 'edge':
            pair = (mem(0xc1808024), mem(0xc1808028))
            if pair[0] != pair[1] or not seen:
                emit(tag, *pair)
            seen.add(pair)
        elif tag == 'classify':
            emit(tag, reg(0))
        elif tag in ('config_return', 'prepare_return', 'base_return', 'setup_return'):
            emit(tag, reg(0))
        elif tag == 'command':
            emit(tag, reg(0), reg(1) & 255, mem(0xc18012a1, 1), mem(0xc1801298))
        elif tag == 'irq_status':
            emit(tag, reg(4))
        elif tag == 'completion':
            emit(tag, reg(0), reg(1))
        elif tag == 'wait_return':
            emit(tag, reg(0), mem(0xc1808034), mem(reg(13)))
        elif tag == 'publish':
            emit(tag, reg(2), reg(0), mem(reg(1)), mem(reg(1)+12))
        elif tag in ('dispatch', 'handler'):
            if reg(0):
                event = mem(reg(0)+16)
                emit(tag, event, mem(mem(reg(0)+20)) if event == 0x4206101e else None)
        elif tag == 'rule':
            emit(tag, [mem(reg(1)+4*i) for i in range(6)], state(), mem(target, 1))
        elif tag == 'done':
            q = reg(9)
            cap, n = mem(q), mem(q+4)
            last = [mem(mem(q+i)+4*(n-1)) for i in (8, 12)] if 0 < n <= cap else []
            emit(tag, reg(0), cap, n, last)
        elif tag == 'worklist':
            n = mem(reg(5)+0x38)
            hits = [i for i in range(min(n, 515)) if mem(0xc23b7e28+4*i) == 0x11906fa0]
            emit(tag, mem(reg(13)+0x1b4, 1), n, hits)
        elif tag in ('choice', 'depth', 'key'):
            cell = {'choice': 0xc256142c, 'depth': 0xc25730e4, 'key': cells[1]}[tag]
            emit(tag, reg(0), mem(cell))
        elif tag == 'source':
            emit(tag, reg(0), mem(reg(0)+0x2d4, 1), mem(0xc1d01800, 1))
        elif tag == 'fetch':
            emit(tag, reg(0))
        elif tag == 'table':
            emit(tag, reg(0), mem(reg(13)+4), reg(5))
        elif tag == 'decision':
            emit(tag, reg(0), reg(4))
        elif tag == 'stored':
            emit(tag, reg(4), mem(reg(4)+0x44, 1))
        elif tag == 'check_gate':
            emit(tag, reg(5), reg(6), reg(0), reg(1))
        elif tag in ('start', 'stop', 'profile'):
            emit(tag, reg(1) if tag == 'profile' else mem(reg(7), 1) if tag == 'start' else reg(0),
                 state(), mem(target, 1))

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


def capture(master, upstream, output, depth, transport=False):
    prepare = selector.full.prepare

    def saved(tools, index, image):
        drive, st, layout, settings, frames = prepare(tools, index, image)
        if index or st.cell(image, 0x126d) != (0xc25730e4, 4) or any(
                k in (0x126d, 0x126e) for k, _ in settings):
            raise ValueError('unexpected C1.70 depth descriptor or duplicate input')
        return drive, st, layout, settings+[(0x126d, depth)], frames

    sites = {**SITES, **TRANSPORT} if transport else SITES
    with patch.multiple(selector, SITES=sites, probes=probes), \
            patch.object(selector.full, 'prepare', saved):
        selector.capture('C1.70', master, upstream, output, 'nlog_requested')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('master', 'upstream', 'output'):
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    parser.add_argument('--depth', type=int, choices=(0, 1), required=True)
    parser.add_argument('--transport', action='store_true',
                        help='add read-only block transport probes (separate timing arm)')
    args = parser.parse_args()
    capture(args.master, args.upstream, args.output, args.depth, args.transport)
