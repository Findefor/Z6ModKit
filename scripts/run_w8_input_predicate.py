"""Private, read-only observation of the original +2D4 producer and consumers."""
import argparse
from pathlib import Path
from unittest.mock import patch

import run_w8_selector as selector
import run_w8_selector_input as previous


def sites(build):
    if build == 'C1.70':
        src = previous.combined(selector.SITES, previous.SITES)
        phase, init, setter = 0x10760166, 0x104db3b4, 0x104dfb06
    else:
        src = previous.combined(selector.CONFIRM, previous.CONFIRM)
        phase, init, setter = 0x1075d5fe, 0x104d7ac4, 0x104dc216
    return dict(route2=0x1020041c, route3=0x1020058c, loop=0x10201a12, earlier=phase-0x5e,
                phase=phase, leave=phase+0x28, init=init, constant=init+0x4a,
                store=init+0x7e, setter=setter,
                **{k: src[k] for k in ('rule', 'build', 'lookup', 'key', 'source', 'ready',
                                       'fetch', 'table', 'decision', 'stored', 'check_gate',
                                       'start', 'stop')})


def probes(sites, cells):
    """Injected into the existing GDB observer. No guest calls or replacements."""
    import gdb
    import json
    log = open('events.jsonl', 'w', buffering=1)
    target = 0xc1d0d390 if sites['phase'] == 0x10760166 else 0xc1d0a910
    current = set()

    def mem(address, size=4):
        return int.from_bytes(gdb.selected_inferior().read_memory(address, size), 'little')

    def reg(i):
        return int(gdb.parse_and_eval('$r%d' % i)) & 0xffffffff

    def emit(tag, *values):
        print(json.dumps([tag, *values]), file=log)

    def observe(tag):
        if tag in ('route2', 'route3', 'loop'):
            emit(tag, reg(0), reg(1), reg(14))
        elif tag == 'slot':
            emit(tag, reg(15), mem(0xc1807f9c))
        elif tag == 'earlier':
            emit(tag, reg(0), reg(14), mem(0xc1807f98), mem(target, 1))
        elif tag == 'phase':
            emit(tag, reg(0), reg(14), mem(0xc1807f9c), mem(target, 1),
                 reg(4), reg(5), reg(6), mem(reg(6)+4*reg(4)))
        elif tag == 'leave':
            emit(tag, mem(reg(13)+4), mem(target, 1))
        elif tag == 'init':
            emit(tag, reg(14), mem(0xc1808084), mem(target, 1))
        elif tag == 'constant':
            emit(tag, reg(7), reg(5), mem(reg(13)+20))
        elif tag == 'store':
            emit(tag, reg(7), reg(0), mem(reg(5)+0x1c), mem(target, 1), mem(reg(13)+20))
        elif tag == 'changed':
            emit(tag, reg(15), reg(0), reg(7), mem(target, 1))
        elif tag == 'setter':
            emit(tag, reg(14), reg(5), reg(0), mem(target, 1))
        elif tag == 'rule':
            emit(tag, [mem(reg(1)+4*i) for i in range(6)], mem(target, 1))
        elif tag == 'build':
            current.add(reg(0))
            emit(tag, reg(14), reg(0), mem(target, 1))
        elif tag in ('lookup', 'decision'):
            emit(tag, reg(0), reg(4))
        elif tag in ('key', 'source', 'ready', 'fetch', 'table') and current:
            if tag == 'source':
                emit(tag, reg(0), mem(0xc1808084), mem(reg(0)+0x2d4, 1), reg(14))
            elif tag == 'key':
                emit(tag, reg(0), mem(cells[1]))
            else:
                emit(tag, reg(0))
        elif tag == 'stored':
            emit(tag, reg(4), mem(reg(4)+0x44, 1))
            current.discard(reg(4))
        elif tag == 'check_gate':
            emit(tag, reg(5), reg(6), reg(0), reg(1))
        elif tag in ('start', 'stop'):
            emit(tag, mem(reg(7), 1) if tag == 'start' else reg(0))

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
    for tag, expr, kind in (('changed', '*(unsigned char*)%#x' % target, gdb.WP_WRITE),
                            ('slot', '*(unsigned int*)0xc1807f9c', gdb.WP_ACCESS)):
        hook = Probe(expr, gdb.BP_WATCHPOINT, wp_class=kind, internal=True)
        hook.tag = tag


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('master', 'upstream', 'output'):
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    parser.add_argument('--build', choices=selector.full.MASTERS, default='C1.70')
    args = parser.parse_args()
    with patch.multiple(selector, SITES=sites('C1.70'), CONFIRM=sites('C1.62'), probes=probes):
        selector.capture(args.build, args.master, args.upstream, args.output, 'nlog_requested')
