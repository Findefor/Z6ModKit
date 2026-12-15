"""Compare live graph, capture owner and movie STOP without injecting a graph return."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from analyze_frame_producer import BASE, BUILDS, load_master
from avc_pixel_model import library
from avc_pixel_planes import digest
from avc_producer_stream import Stale
from avc_w8_graph import Coordinator, FirstWait, Graph, WORK_BASE
from avc_w8_lifetime import Lifetime, SUBMIT_NOTICE, diagnostic
from avc_w8_refill import WindowEnd, target
from avc_w8_restart import acquire_again, property_control, restart
from avc_w8_status import ROUTES
from check_avc_output import encode
from check_avc_pixels import execute
from check_w8_refill import Recording, Refill, negative, series
from movie_iip_model import MODEL, PIN
from trace_mipu_wait import code_hooks, word

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/avc-w8-lifetime.json'
REFILL = TRACE.with_name('avc-w8-refill.json')


class Session(Refill):
    def connect(self, service, model, build, variant):
        self.planes = Clip(service, model, build, variant, self.case)
        return self.planes


class Clip(Recording):
    producer_type = Graph

    def bind_source(self, stack):
        self.idr_y = {1: target('A'), 61: target('B')}
        self.up = self.r.upstream = Coordinator(self.r)
        self.life = stack.enter_context(Lifetime(self.up.owner).watch())
        self.retire = self.life.retirement
        self.w8_before = []
        stack.callback(self.r.dev.lib.probe_peer, None)

        def terminal(cpu, pc, width, unused):
            self.r.visits.append(pc)

        stack.enter_context(code_hooks(self.t, {self.r.sites[-1]: terminal}))

    def deliver(self, p, n):
        output = super().deliver(p, n)
        if n == 120:
            self.graph_end = self.r.balance()
        return output


def after_stop(p, model, movie, alarm, planes, flow, outcome):
    assert planes.graph_end == planes.r.balance()
    planes.attempt = restart(p, model, movie, alarm, planes, flow, outcome,
                             dispatch_first=planes.r.case != 'pending')
    assert planes.graph_end == planes.r.balance()


def verify_notices(planes):
    r, owner = planes.r, planes.up.owner
    events = planes.life.events
    assert len(events) == len(r.submits)*3 == 360
    for i, member in enumerate(owner.issued):
        frame, obj = member['frame'], member['object']
        assert r.submits[i] == (SUBMIT_NOTICE, frame, obj)
        group = events[3*i:3*i+3]
        assert [e['kind'] for e in group] == ['submit notice', 'submit gateway', 'submit receiver']
        assert all((e['event'], e['frame'], e['object'], e['flags']) ==
                   (SUBMIT_NOTICE, frame, obj, 0) for e in group)
        assert word(planes.t, frame+0x94) == obj
    return dict(first=events[:3], last=events[-3:], counts=planes.life.snapshot()['counts'])


def live(case, run, reference):
    p = case.planes
    result = series(p, run)
    # Require the old end-to-end byte and ownership results, not just STOP.
    assert result['movie']['sha256'] == p.attempt['before']['file']
    assert encode(result['movie']) == reference['movie']
    assert result['balance']['stop'] == p.attempt['before']['w8']
    assert len(p.up.samples) == 120
    assert [row[-1] for row in p.up.samples] == p.up.irqs
    objects = p.up.owner.issued
    records = {row['allocation'] for row in objects}
    assert len(records) == 120 and len({row['span'] for row in objects}) == 2
    assert not p.retire.cleared and not p.retire.freed
    assert all(row['object'] == word(p.t, row['frame']+0x94) for row in objects)
    assert all(p.up.owner.allocations[ptr] == 8 for ptr in records)
    for i, row in enumerate(objects):
        if i >= 2:
            assert objects[i-2]['replacement'] == row['object']
    assert [row['replacement'] for row in objects[-2:]] == p.up.owner.members(0x10)
    return dict(notices=verify_notices(p), graph=p.graph_end, restart=p.attempt,
                movie=result['movie'], stop=result['stop'], balance=result['balance'],
                transfer_columns=result['transfer_columns'], transfers=result['transfers'],
                refills=result['refills'], irq=p.up.samples)


def replay(data, build, directory):
    old = json.loads(REFILL.read_text())[build]
    assert old['sha256'] == BUILDS[build][0] and old['pin'] == PIN
    assert digest(Path(__file__).with_name('avc_w8_bank.c').read_bytes()) == old['bank_model_sha256']
    scenarios = {}
    with library(MODEL/'expeed6_h264.c') as lib:
        for name in ('uninitialized', 'column0', 'delay', 'redelivery', 'drain', 'early', 'pending'):
            case = Session(name)
            try:
                run = execute(data, build, lib, 'AB', directory/(name+'.MOV'),
                              producer=case, target=target, after_stop=after_stop)
            except FirstWait as reason:
                assert name in ('uninitialized', 'column0')
                scenarios[name] = reason.args[0]
            except (Stale, WindowEnd) as reason:
                assert name in ('delay', 'redelivery')
                record = negative(case, reason)
                if name == 'redelivery':
                    assert case.planes.up.samples[-1] == (1, 0, 1, 0, 0, 0x1400)
                    record.update(last_irqs=case.planes.up.samples[-2:])
                scenarios[name] = record
            else:
                assert name in ('drain', 'early', 'pending')
                scenarios[name] = live(case, run, old['scenarios']['drain'])
    base = scenarios['drain']
    for name in ('early', 'pending'):
        alt = scenarios[name]
        for field in ('notices', 'balance', 'movie', 'transfers', 'stop', 'refills', 'graph'):
            assert alt[field] == base[field], field
        for field in ('second_start', 'first_missing', 'visits', 'lower_openers'):
            assert alt['restart'][field] == base['restart'][field]
    early, pending = scenarios['early'], scenarios['pending']
    assert early['restart'] == base['restart']
    assert pending['irq'] == base['irq'] and pending['restart']['previous_dispatch'] is None
    assert base['restart']['previous_dispatch'] is not None
    assert all(a[:4] == b[:4] for a, b in zip(base['irq'], early['irq']))
    assert [i for i, (a, b) in enumerate(zip(base['irq'], early['irq']), 1) if a != b] == [
        i for i in range(1, 121) if i % 4 in (3, 0)]
    # Only after the last complete recording and restart observations.
    # This is an extra acquisition control, not a second movie or event.
    frames = [WORK_BASE+0x4000+i*0x400 for i in range(4)]
    growth = acquire_again(case.planes, frames)
    scenarios['pending'] = dict(restart=pending['restart'], additional_acquisition=growth)
    scenarios['early'] = dict(irq=early['irq'], movie=early['movie'], refills=early['refills'],
                              restart=early['restart']['second_start'])
    route = ROUTES[build]
    return encode(dict(build=build, sha256=BUILDS[build][0], load_base=BASE, pin=PIN, run='PASS',
        continuous_release='BLOCKED', second_clip='BLOCKED', bit10='OPEN',
        bindings=case.planes.r.bindings, parameter_control=property_control(data, build),
        graph_sites=dict(zip(('init', 'lane_scan_end', 'submit', 'retry', 'terminal'), case.planes.r.sites)),
        irq_read_ack=(route.read, route.acknowledge[0]),
        irq_columns=['active_bank', 'entry', 'next_bank', 'next_entry', 'device_before_ack', 'isr_read_w1c'],
        scenarios=scenarios, separate_terminal={str(m): diagnostic(data, build, mask=m) for m in (2, 3)}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    parser.add_argument('--output', type=Path, help='keep the independently decoded conditional MOV')
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--trace', action='store_true')
    options.add_argument('--check-trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    data = load_master(args.master, args.build)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output) as tmp:
        result = replay(data, args.build, Path(tmp))
        if args.check_trace and result != json.loads(TRACE.read_text())[args.build]:
            raise SystemExit(f'{args.build}: inspect --trace before changing the reference')
        if args.output:
            src, dst = Path(tmp)/'drain.MOV', args.output/(args.build+'-conditional.MOV')
            try:
                os.link(src, dst)
            except FileExistsError:
                if dst.is_symlink() or src.read_bytes() != dst.read_bytes():
                    parser.error(f'refusing to overwrite {dst}')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{args.build} PASS: 120 checked pictures, 119 waiting packets, '
              'capture release and repeat START blocked; physical bit 10 open')


if __name__ == '__main__':
    main()
