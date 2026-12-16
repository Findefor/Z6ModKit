"""Private, networkless tracing of the stock EXPEED +44 producer. No live edits."""
import argparse
from pathlib import Path
from unittest.mock import patch

import run_w8_selector as selector

SITES = dict(dispatch=0x106bf4e8, build=0x106bf32a, choice=0x106bf396, second=0x106bf39c,
             direct=0x106bf39e, lookup=0x106bf3a6, status=0x1063517e, eligible=0x106351ca,
             key=0x106351d4, allow=0x106327d8, depth=0x106327e2, table=0x106327f0,
             source=0x104dfa96, ready=0x104dfa9a, fetch=0x1057f7ba,
             decision=0x106bf3aa, one=0x106bf3b8, zero=0x106bf3be, stored=0x106bf3c2)


CONFIRM = dict(dispatch=0x106c2204, build=0x106c2046, choice=0x106c20b2, second=0x106c20b8,
               direct=0x106c20ba, lookup=0x106c20c2, status=0x10639702, eligible=0x1063974e,
               key=0x10639758, allow=0x1063443c, depth=0x10634446, table=0x10634454,
               source=0x104dc1a6, ready=0x104dc1aa, fetch=0x10579fda,
               decision=0x106c20c6, one=0x106c20d4, zero=0x106c20da, stored=0x106c20de)


def probes(sites, cells):
    import gdb
    import json
    log = open('events.jsonl', 'w', buffering=1)
    if sites['rule'] == 0x1033a8b6:
        choice, status = 0xc256142c, 0xc181c9c4
    else:
        choice, status = 0xc255e780, 0xc181c764
    current = set()

    def mem(address, size=4):
        return int.from_bytes(gdb.selected_inferior().read_memory(address, size), 'little')

    def reg(i):
        return int(gdb.parse_and_eval('$r%d' % i)) & 0xffffffff

    def emit(tag, *values):
        print(json.dumps([tag, *values]), file=log)

    def observe(tag):
        if tag == 'dispatch':
            emit(tag, reg(14))
        elif tag == 'build':
            current.add(reg(0))
            emit(tag, reg(14), reg(0), mem(cells[1]))
        elif tag == 'choice':
            emit(tag, reg(0), mem(choice))
        elif tag in ('second', 'direct', 'lookup', 'decision', 'one', 'zero'):
            emit(tag, reg(0), reg(4))
        elif tag in ('status', 'eligible', 'key', 'allow', 'depth', 'source',
                     'ready', 'fetch', 'table') and current:
            if tag == 'status':
                emit(tag, reg(0), mem(status, 1), mem(reg(13)+4))
            elif tag in ('eligible', 'allow'):
                emit(tag, reg(0), mem(reg(13)+(4 if tag == 'eligible' else 28)))
            elif tag == 'source':
                emit(tag, reg(0), mem(0xc1808084), mem(reg(0)+0x2d4, 1), reg(14))
            elif tag == 'depth':
                emit(tag, reg(0), mem(0xc25730e4 if sites['rule'] == 0x1033a8b6 else 0xc2570438))
            elif tag == 'key':
                emit(tag, reg(0), mem(cells[1]))
            elif tag == 'table':
                emit(tag, reg(0), mem(reg(13)+4))
            else:
                emit(tag, reg(0))
        elif tag == 'stored':
            emit(tag, reg(4), mem(reg(4)+0x44, 1))
            current.discard(reg(4))
        elif tag in ('incoming', 'update'):
            emit(tag, reg(14), reg(0), [mem(reg(0)+i, 1) for i in (0x44, 0x45, 0x50)])
        elif tag == 'check_gate':
            emit(tag, reg(5), reg(6), reg(0), reg(1))
        elif tag == 'rule':
            emit(tag, [mem(reg(1)+4*i) for i in range(6)])
        elif tag in ('start', 'stop', 'profile'):
            emit(tag, reg(1) if tag == 'profile' else mem(reg(7), 1) if tag == 'start' else reg(0))
        elif tag == 'status_write':
            emit(tag, reg(15), reg(9), reg(7), reg(0), mem(status, 1))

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
    hook = Probe('*(unsigned char*)%#x' % status, gdb.BP_WATCHPOINT,
                 wp_class=gdb.WP_WRITE, internal=True)
    hook.tag = 'status_write'


def combined(original, extra):
    return {**{k: original[k] for k in ('rule', 'profile', 'incoming', 'update',
                                         'check_gate', 'start', 'stop')}, **extra}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('master', 'upstream', 'output'):
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    parser.add_argument('--build', choices=selector.full.MASTERS, default='C1.70')
    parser.add_argument('--still', action='store_true')
    args = parser.parse_args()
    if args.still and args.build != 'C1.70':
        parser.error('the input contrast is C1.70 only')
    keys = '' if args.still else selector.full.RECORD
    with patch.multiple(selector, SITES=combined(selector.SITES, SITES),
                        CONFIRM=combined(selector.CONFIRM, CONFIRM), probes=probes), \
            patch.object(selector.full, 'RECORD', keys):
        selector.capture(args.build, args.master, args.upstream, args.output, 'nlog_requested')
