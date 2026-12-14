"""Trace stock MIPU node 2, one pinned negative and conditional bank models."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from analyze_frame_producer import BASE, BUILDS, load_master
from avc_pixel_model import library
from avc_pixel_planes import digest
from avc_producer_stream import Stale
from avc_w8_mipu import MODEL, MODEL_HASHES, scene, target as original_target
from avc_w8_refill import Boundary, SITES, Stream, WindowEnd, target
from avc_w8_retire import Retirement, control
from avc_w8_status import inspect_status
from check_avc_output import encode
from check_avc_pixels import execute
from check_avc_producer import summarize_movie
from check_avc_w8 import Pipeline, W8
from movie_iip_model import PIN
from trace_mipu_wait import word

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/avc-w8-refill.json'


class Refill(W8):
    def connect(self, service, model, build, variant):
        self.planes = Recording(service, model, build, variant, self.case)
        return self.planes


class Recording(Pipeline):
    def bind_source(self, stack):
        get = original_target if self.r.case == 'pinned' else target
        self.idr_y = {1: get('A'), 61: get('B')}
        self.up = self.r.upstream = Stream(self.r)
        self.retire = stack.enter_context(Retirement(self.up.owner).watch())
        self.w8_before = []
        stack.callback(self.r.dev.lib.probe_peer, None)

    def deliver(self, p, n):
        u = self.up
        try:
            result = super().deliver(p, n)
        except Stale:
            if self.r.case == 'redelivery' and n == 61:
                # The guest already accepted the stale card. Observe how
                # node 2 handles the resulting latched but empty request.
                with self.locks():
                    u.dispatch(n)
            raise
        if u.banked:
            index = (n-1) % 2
            assert u.last_write[index] == n and self.inputs[-1]['fresh']
            u.read_end[index] = n
        if n == 120:
            # Back on the AVC interrupt stack after super().deliver().
            cpu = self.t.cpu
            saved = cpu.context_save()
            cpu.context_restore(self.idle)
            with self.locks():
                u.dispatch(n)
            cpu.context_restore(saved)
            self.before_stop = self.retire.snapshot()
        return result



def check_fifo(issued, observed):
    """Object identity, not just backing identity. Fail closed on duplicates."""
    if len(set(issued)) != len(issued) or list(observed) != issued:
        raise ValueError('duplicate, missing or reordered W8 object')


def ledger(p, *, pinned=False):
    u, monitor = p.up, p.retire
    members = u.owner.issued
    objects = [m['object'] for m in members]
    destinations = {}
    for lane in (0x70, 0x90):
        expected = objects[:4] if pinned and lane == 0x70 else objects
        check_fifo(expected, [obj for off, obj, _ in monitor.pops if off == lane])
        check_fifo(expected, [obj for off, obj, _, _ in monitor.copies if off == lane])
        vector = [dst for off, _, dst, _ in monitor.copies if off == lane]
        base = (u.reg.configuration + 0x1ac if lane == 0x70 else p.r.request['input'] + 0x18)
        assert vector == [base + 0x68*(i%4) for i in range(len(expected))]
        destinations[hex(lane)] = vector[:4]
    assert not monitor.cleared
    assert not any(size != 12 for _, size, _ in monitor.freed)
    snapshot = monitor.snapshot()
    assert all(row['frame_ref'] and row['object_live'] and row['record_live']
               and row['backing_pointer'] and row['record_span'] for row in snapshot['ranges'])
    peak = [max(len(m[k]) for m in members) for k in ('request_after', 'iip_after')]
    return dict(stop=snapshot, high_water_70_90=peak, request_rows=destinations,
                publication_columns=['frame', 'object', 'record', 'span_index'],
                publications=[[m['frame'], m['object'], m['allocation'], m['index']] for m in members])


def series(p, run):
    u = p.up
    pinned = not u.banked
    assert len(u.irqs) == len(u.calls) == len(p.inputs) == 120
    assert u.lib.w8_hits() == 1080 and not p.r.dev.denied
    assert p.w8_before == [1]*60 + [2]*60
    assert [i['y_sha256'] for i in p.inputs] == [digest(p.idr_y[1])]*60 + [digest(p.idr_y[61])]*60
    owner = ledger(p, pinned=pinned)
    assert owner['stop'] == p.before_stop
    assert not p.retire.freed and not p.retire.cleared
    assert owner['high_water_70_90'] == ([116, 4] if pinned else [4, 4])
    assert owner['stop']['queue_depths']['0x70'] == (116 if pinned else 0)
    assert not owner['stop']['queue_depths']['0x90']
    assert len(owner['stop']['ready_10']) == 2
    gate = word(u.t, u.ctx + 0x8c)
    assert gate == int(not pinned)
    movie = summarize_movie(run, p, [m['planes'][0] for m in u.owner.issued])
    assert movie['file']['sync'] == [1, 61] and not movie['stop']['writer_error']
    if pinned:
        assert not u.updates and not u.banks and not u.ordinals
        assert u.irqs == [0x1000]*120
        assert all(not gate and not pending and before == after
                   for _, gate, _, before, after, pending in u.calls)
    else:
        assert u.updates == [(4*k, 4*k+1, k%2) for k in range(1, 30)]
        assert u.banks == [0, 1]*15 and u.last_write == u.read_end == [119, 120]
        assert [x[3] for x in u.ordinals] == [0, 1]*60
        assert [x[4] for x in u.ordinals] == p.w8_before
    result = dict(mask=u.raw_mask, start_store=u.enabled, config=u.config,
                  callbacks=len(u.irqs), bit10_at=[n for n, s in enumerate(u.irqs, 1) if s & 0x400],
                  refills=len(u.updates), first_two=u.timeline, final_gate=gate,
                  service_columns=['after', 'gate', 'raw_count', 'before70', 'after70', 'gate_out'],
                  first_services=u.calls[:8], last_service=u.calls[-1],
                  balance=owner, movie=movie['file'], stop=movie['stop'])
    if not pinned:
        result.update(
            # Row n joins publication n, guest MIPU/IIP copy row (n-1)%4,
            # the selected RAW/W8 pair, actual IIP transaction and AVC slot.
            transfer_columns=['n', 'bank', 'raw', 'pair', 'scene_epoch', 'card_slot'],
            transfers=[[*row, slot] for row, slot in zip(u.ordinals, movie['slot_indices'])],
            commits=u.updates, last_read=u.read_end, idrs=movie['idrs'],
            gain=[1, 1], scenes=[digest(scene(k).tobytes()) for k in 'AB'])
    return result


def negative(case, error):
    p, name = case.planes, case.case
    u = p.up
    n = error.args[0]
    assert n == {'redelivery': 61, 'delay': 9}.get(name, 5)
    row = dict(at=n, last_service=u.calls[-1], irqs=u.irqs[-4:], banks=u.banks,
               gate=word(u.t, u.ctx+0x8c), owner=p.retire.snapshot())
    if name == 'redelivery':
        assert isinstance(error, Stale)
        _, card, size, _ = error.args
        assert size == 3240 and card['writes'] == 1620 and card['submit']['result'] == 1
        assert card['y_sha256'] == digest(target('A')) != card['expected_y'] == digest(target('B'))
        assert not u.io and not card['fresh'] and u.lib.w8_generation() == 1
        assert u.calls[-1] == (61, 1, 0, 0, 0, 1) and len(u.updates) == 15
        assert len(u.ordinals) == 60 and u.irqs[-2:] == [0x1400]*2
        ledger(p)
        row.update(accepted=card['submit']['result'], actual_y=card['y_sha256'],
                   expected_y=card['expected_y'], upstream_io=len(u.io), last_write=u.last_write,
                   iip_writes=card['writes'], copied_once_per_lane=len(u.owner.issued))
    elif isinstance(error, WindowEnd):
        del row['at']
        row.update(window_ticks=len(u.irqs))
        if name == 'delay':
            assert u.calls[3] == (4, 1, 4, 4, 0, 0)
            assert u.updates == [(4, 5, 1), (8, 9, 0)]
            assert u.delay == [(0x1400, 0, 0, 0), (0x1400, 0, 0, 4), (0, 0x400000, 1, 4)]
            ledger(p)
            row.update(status_wake_gate_depth=u.delay, commits=u.updates)
        else:
            assert name == 'zero98' and u.irqs == [0x1000]*4
            assert u.calls[-1] == (4, 0, 4, 4, 4, 0) and u.lib.w8_read(0x98) == 0
            row.update(guest_98=word(u.t, 0x20380098), model_98=u.lib.w8_read(0x98))
    else:
        assert isinstance(error, Boundary)
        if name == 'short':
            assert not u.io and u.calls[-1] == (4, 1, 3, 4, 4, 1)
        else:
            assert name == 'inactive'
            assert not u.io and u.calls[-1] == (4, 1, 4, 4, 0, 0)
            assert not word(u.t, u.reg.request_base+4) and u.banks == [0]
            ledger(p)
            row.update(active=0)
    return row


def replay(data, build, directory):
    runs = {}
    with library(MODEL / 'expeed6_h264.c') as lib:
        for name in ('delay', 'short', 'inactive', 'zero98', 'redelivery', 'pinned', 'drain', 'early'):
            case = Refill(name)
            try:
                run = execute(data, build, lib, 'AB', directory/(name+'.MOV'), producer=case,
                              target=original_target if name == 'pinned' else target)
            except (Stale, Boundary, WindowEnd) as error:
                if name in ('drain', 'early', 'pinned'):
                    raise
                runs[name] = negative(case, error)
            else:
                assert name in ('drain', 'early', 'pinned')
                runs[name] = series(case.planes, run)
    drain, early = runs['drain'], runs.pop('early')
    assert early['movie'] == drain['movie'] and early['commits'] == drain['commits']
    assert early['balance'] == drain['balance'] and early['transfers'] == drain['transfers']
    assert early['first_services'][2] == (3, 1, 0, 0, 0, 1)
    assert drain['first_services'][2] == (3, 0, 0, 0, 0, 0)
    runs['early'] = {k: early[k] for k in ('first_services', 'bit10_at', 'refills', 'final_gate', 'movie')}
    original = json.loads(TRACE.with_name('avc-w8-source.json').read_text())[build]['continuous']
    assert encode(runs['pinned']['movie']) == original['movie']['file']
    return encode(dict(build=build, load_base=BASE, sha256=BUILDS[build][0], pin=PIN,
        mipu=MODEL_HASHES['expeed6_mipu.c'], run='PASS', source='OPEN',
        guest_sites=dict(zip(('node2', 'predicate', 'builder_return', 'enable', 'publisher'), SITES[build])),
        bank_model_sha256=digest(Path(__file__).with_name('avc_w8_bank.c').read_bytes()),
        scenarios=runs, supplied_status=inspect_status(data, build),
        separate_disposal={k:control(data, build, consume_all=all_rows)
                           for k, all_rows in [('pending', False), ('copied', True)]}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    parser.add_argument('--output', type=Path, help='keep verified conditional-model MOV')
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
            src = Path(tmp)/'drain.MOV'
            dst = args.output/(args.build+'-conditional.MOV')
            try:
                os.link(src, dst)
            except FileExistsError:
                if dst.is_symlink() or src.read_bytes() != dst.read_bytes():
                    parser.error(f'refusing to overwrite {dst}')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{args.build} PASS: pinned 116 pending; two hypotheses, each 29 refills, '
              '120 decoded frames; physical bit-10 condition OPEN')


if __name__ == '__main__':
    main()
