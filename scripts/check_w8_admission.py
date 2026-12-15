"""One mode-6 factory, both real column-0 waits, graph return and setting 1B0C."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from analyze_frame_producer import BASE, BUILDS, load_master
from avc_pixel_model import library
from avc_producer_config import initialise_card_templates, select_movie_mode
from avc_producer_stream import CARD, Produced
from avc_w8_admit import CFG, acquire_first, dispatch_first
from avc_w8_graph import Graph, MAIL, SCHED_STACK, WORK_BASE, check_chain, states
from avc_w8_lifetime import BINDINGS, GRAPH_QUEUE, GRAPH_RETURN, SITES
from avc_w8_metadata import metadata_input, next_wait, prepare_metadata
from avc_w8_owner import W8Owner
from avc_w8_property import publication
from avc_w8_wake import prepare_supplier_fixture, source_gate, wake
from check_avc_output import encode
from check_avc_pixels import execute
from check_pool_origin import contents
from movie_iip_model import MODEL, PIN
from trace_card_avc import GRAPH_COMMAND, INPUT_SUPPLIER, PARAMETER, SCHEDULER, SCHEDULER_TCB, source_probe
from trace_card_wait import enter, select_task
from trace_mipu_wait import (R0, R1, R2, R4, SURFACES, code_hooks, ensure_page,
                             registers, watch_writes, word)

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/avc-w8-admission.json'
# Index test, pool predicate, branch on zero, write to argument+4.
GATE = {'C1.62': (0x10273dea, 0x102e0f70, 0x10267a44, 0x10267a74),
        'C1.70': (0x10273f26, 0x102e127c, 0x10267b80, 0x10267bb0)}
NODES = ((0, 0), (1, 0), (2, 0), (3, 0), (0, 1),
         (0, 2), (0, 3), (4, 2), (5, 2), (5, 3))


class Boundary(Exception):
    """Stop the surrounding movie bench without submitting a fabricated slot."""


def compare_barrier(admission, held, resumed):
    """Same supplier selection and parked stacks; only resume can send."""
    frame, graph, arg = admission['identity']
    left, right = held['wake'], resumed['wake']
    for key in ('before', 'waits', 'participant', 'paused'):
        assert left[key] == right[key]
    assert left['sender'] == right['sender'][:-4]
    for side in (left, right):
        assert [side[key] for key in ('frame', 'graph', 'argument')] == [frame, graph, arg]
        assert side['paused']['frame'] == frame and side['paused']['selected'] == [frame]
        assert side['paused']['waits'] == side['before']
    assert left['before'] == left['after'] and not left['posts'] and not left['complete']
    assert not left['between_posts']
    assert right['between_posts'] == [[right['after'][0], right['before'][1]]]
    assert [w['state'] for w in right['before']] == [2, 2]
    assert [w['state'] for w in right['after']] == [1, 1]
    assert len(right['waits']) == 2 and len({w['handle'] for w in right['waits']}) == 2
    assert [row[1] for row in right['posts']] == [[w['handle'], 2] for w in right['waits']]
    assert [row[2] for row in right['complete']] == [graph, graph]
    assert right['next_mail']['queued'] and right['next_mail']['column'] == 1


class FirstGraph(Graph):
    initial_mailboxes = len(NODES)

    def launch(self, graph):
        t, g = self.t, self.gs
        for lane in range(1, 5):  # Graph.bind already initialized 0 and 5
            t.run(g.list_init, SCHEDULER+0x2c+lane*12)
        t.run(g.list_init, SCHEDULER+0xb0+4*12)
        dispatch_first(self, graph)
        table = word(t, graph+4)
        self.workers = {}
        for i, (lane, column) in enumerate(NODES):
            node = word(t, table+4*(lane*15+column))
            task = word(t, node+4)
            ensure_page(t, task)
            if i >= 4:
                assert not word(t, task+0x20)
                t.run(g.worker+0x3c, task, PARAMETER, stop=g.worker_constructor+0x1e)
            queue, worker = t.unpack(task+0x20, '2I')
            assert queue == 0x1000001+i and worker == g.worker | 1
            self.workers[lane, column] = task, queue

    def advance_all(self, graph, peers_only=False):
        """Schedule only receivers with the exact next packet in a guest mailbox."""
        t, g = self.t, self.gs
        events = []
        peers = ((2, 0), (3, 0))
        batches = (peers,) if peers_only else (((0, 1), *peers), ((4, 2), (0, 2), (5, 2)), ((5, 3), (0, 3)))
        for batch, nodes in enumerate(batches):
            if batch:
                select_task(t, self.wait, SCHEDULER_TCB)
                pending = self.flags.bits(self.handle)
                assert pending == (0x21 if batch == 2 else 1)
                enter(t, self.loop, g.scheduler_sleep, SCHED_STACK, (SCHEDULER,))
                assert not self.flags.bits(self.handle)
            for lane, column in nodes:
                task, queue = self.workers[lane, column]
                slot = MAIL + (queue-0x1000001)*0x24
                packet = graph+0xec+lane*0x2c
                assert word(t, slot+8) == queue
                check_chain(word(t, slot+0x14), [packet], lambda a: word(t, a))
                assert t.unpack(packet+8, '5I') == (packet, g.complete | 1, GRAPH_COMMAND, packet-8, graph)
                assert word(t, packet-8) == word(t, graph)
                tc = WORK_BASE+0x100*(NODES.index((lane, column))+2)
                t.put(tc+0x2b, 'B', 1)
                select_task(t, self.wait, tc)
                with source_probe(t):
                    enter(t, g.receiver, g.complete, WORK_BASE+0x4000, (task,))
                    tag, selected = registers(t.cpu, R0, R1)
                    assert tag == (lane << 28 | column << 24) and selected == graph
                    assert not word(t, slot+0x14)
                    t.advance(g.complete, g.receiver+0x20, thumb=True)
                events.append((lane, column, task, queue, packet, tag, selected, states(t, graph)[:6]))
        if peers_only:
            assert states(t, graph) == [1, 3, 3, 3, 0, 0]+[3]*5 and not self.flags.bits(self.handle)
        else:
            assert states(t, graph) == [3]*11
        return events

    def follow(self, frame, graph, arg, variant, metadata):
        deliver = variant != 'delay'
        publish = variant in ('published', 'bundle')
        t = self.t
        s, q = SITES[self.build], GRAPH_QUEUE[self.build]
        lookup, test, branch, store = GATE[self.build]
        decoder = BINDINGS[self.build]['graph'][-1] & ~1
        # Worker wrapper: CBNZ on arg+4 bypasses the operations BLX even
        # though the task still reports completion to the same graph.
        check = self.gs.dispatch-0x46
        routes = []
        sites = (q.terminal, s.graph_notice, decoder, s.return_case, s.clear_owner, s.mask_store,
                 s.after_graph_mask, s.release_call, s.submit_notice, lookup, test, branch, store,
                 check, check+0x68, self.gs.dispatch)
        visits, predicates, tested = [], [], []

        def observe(cpu, pc, width, unused):
            a, b, c, d = registers(cpu, R0, R1, R2, R4)
            if pc == test+4:
                tested.append(a)
                return
            if pc in sites[-3:]:
                assert word(t, d) == arg
                routes.append((pc, word(t, d+0x28), a, b))
                return
            visits.append((pc, a, b, c, d))
            if pc in (branch, branch+8):
                base = hits(test)[-1][0]
                predicates.append((base, word(t, base+4), word(t, base+0x14)))

        def hits(site):
            return [row[1:] for row in visits if row[0] == site]

        fields = ((frame+12, 1), (arg+0x6c, 4), (arg+4, 4), (frame+0x94, 4), (frame+0xa8, 4))
        with watch_writes(t, fields) as writes, code_hooks(t, dict.fromkeys((*sites, test+4, branch+8), observe)):
            ready = wake(self, graph, deliver=deliver)
            if publish:
                peers = self.advance_all(graph, peers_only=True)
                column_one = next_wait(self, graph, frame, ready['next_mail'], metadata, variant == 'bundle')
            else:
                workers = self.advance_all(graph) if deliver else []
        end = dict(owner=t.unpack(frame+12, 'B')[0], membership=word(t, arg+0x6c),
                   active=contents(t, q.header+0x40), w8=word(t, frame+0x94), card=word(t, frame+0xa8),
                   pool=self.src['owner'].members(0x10), selected=contents(t, INPUT_SUPPLIER[self.build].ready+0x20),
                   held=word(t, self.admission['held_pair'][0]), lanes=states(t, graph))
        assert not hits(s.submit_notice) and not hits(s.release_call)
        assert not end['w8'] and not end['card'] and end['held'] == frame
        assert end['pool'] == self.admission['w8_pool']
        if publish:
            assert [row[0] for row in hits(lookup)] == [1, 2]
            assert predicates == [(b['object'], b['backing'], 1) for b in metadata['buffers']]
            assert tested == [row[0] for row in predicates]
            assert hits(branch)[0][0] == hits(branch+8)[0][0] == 1
            assert not hits(store) and not hits(q.terminal)
            assert not writes and not word(t, arg+4) and end['active'] == [graph]
            assert end['membership'] == 4 and end['owner'] == 7 and end['selected'] == [frame]
            return dict(wake=ready, test_base_04_14=predicates, tested_14=tested, task_routes=routes,
                        pc_r0_r1_r2_r4=visits, writes=writes, peers=peers, column_one=column_one, end=end)
        if deliver:
            assert [row[0] for row in hits(lookup)] == [1]
            assert len(predicates) == 1 and predicates[0][1:] == (
                metadata['buffers'][0]['backing'] if metadata else 0, 0)
            assert tested == ([predicates[0][0]] if metadata else [])
            assert hits(branch)[0][0] == 0 and hits(store)[0][-1] == arg
            assert [(tag, a) for pc, tag, a, _ in routes if pc == check] == [
                (0, 0), (1 << 28, 0), *((row[5], 1) for row in workers)]
            assert [(pc, tag, a) for pc, tag, a, _ in routes if pc == check+0x68] == [
                (check+0x68, worker[5], 1) for worker in workers], encode(routes)
            assert {tag for pc, tag, _, _ in routes if pc == self.gs.dispatch} == {0, 1 << 28}
            assert hits(q.terminal)[0][:2] == (0x43080001, graph)
            assert len(writes) == 3
            assert writes == [(store, arg+4, 4, 0, 1), (q.terminal+0xb0, arg+0x6c, 4, 4, 0),
                              (s.mask_store, frame+12, 1, 7, 5)]
            assert [pc for pc, *_ in visits] == list(sites[9:-3])+list(sites[:7]), encode(visits)
            assert hits(s.graph_notice)[0][:3] == (GRAPH_RETURN, frame, decoder | 1)
            assert hits(decoder)[0][:2] == (GRAPH_RETURN, frame)
            assert hits(s.clear_owner)[0][:2] == (frame, 2)
            assert hits(s.after_graph_mask)[0][0] == end['owner'] == 5
            assert not end['active'] and not end['membership'] and end['selected'] == [frame]
        else:
            assert not visits and not writes and end['active'] == [graph]
            assert end['membership'] == 4 and end['owner'] == 7 and end['selected'] == [frame]
        return dict(wake=ready, subsequent=workers, pc_r0_r1_r2_r4=visits, test_base_04_14=predicates,
                    tested_14=tested, writes=writes, task_routes=routes, end=end)

    def inspect(self, variant):
        metadata = prepare_metadata(self) if variant != 'cold' else None
        result = acquire_first(self, active=variant != 'inactive')
        if result is None:
            return self.admission
        frame, graph, arg = result
        self.launch(graph)
        if variant == 'source':
            return source_gate(self, frame)
        supplier = prepare_supplier_fixture(self, frame)
        inputs = metadata_input(self, frame, variant) if metadata else None
        result = self.follow(frame, graph, arg, variant, metadata)
        if not metadata:
            return {k: result[k] for k in ('test_base_04_14', 'tested_14', 'writes', 'end')}
        return dict(admission=self.admission, supplier=supplier, metadata=metadata, inputs=inputs, **result)


class Probe(Produced):
    producer_type = FirstGraph

    def attach(self, stack, rows):
        stack.enter_context(self.r.attached())
        raise Boundary(self.r.inspect(self.variant))


class Session:
    def __init__(self, scenario):
        self.scenario = scenario

    def prepare(self, t, build):
        initialise_card_templates(t)
        t.cpu.mem_map(CFG, 0x6000)
        mode, kind = select_movie_mode(t, build, rate=0, apply_snapshot_filter=True, config=CFG)
        assert (mode, kind) == (6, 9)
        t.put(t.pool_table+4*0x2c, 'I', CARD)
        pc = SURFACES[build].frame_source+0x80
        t.run(pc, stop=pc+4)
        pool = t.cpu.reg_read(R1)
        ensure_page(t, pool)
        return dict(mode=mode, kind=kind, source=None, pool=pool, backing=CARD,
                    capacity=240, owner=W8Owner(t, build))

    def connect(self, service, model, build, variant):
        p = Probe(service, model, build, variant, 'column0')
        p.variant = self.scenario
        return p


def replay(data, build):
    runs = {}
    with TemporaryDirectory() as temp, library(MODEL/'expeed6_h264.c') as lib:
        for case in ('inactive', 'source', 'cold', 'delay', 'resume', 'published', 'bundle'):
            try:
                execute(data, build, lib, 'AB', Path(temp)/(case+'.MOV'), producer=Session(case))
            except Boundary as end:
                runs[case] = end.args[0]
            else:
                raise AssertionError('unexpected movie completion')
    delayed, resumed = runs['delay'], runs['resume']
    for key in ('admission', 'supplier', 'metadata'):
        assert delayed[key] == resumed[key] == runs['published'][key] == runs['bundle'][key]
    assert delayed['inputs'] == resumed['inputs']
    assert runs['published']['inputs']['zero_inputs'] == resumed['inputs']['zero_inputs']
    for key in ('zero_inputs', 'visits', 'publication'):
        assert runs['published']['inputs'][key] == runs['bundle']['inputs'][key]
    for key in ('wake', 'peers', 'test_base_04_14', 'end'):
        assert runs['published'][key] == runs['bundle'][key]
    compare_barrier(encode(resumed['admission']), encode(delayed), encode(resumed))
    setting = {key: publication(data, build, fourth=key == 'all') for key in ('three', 'all')}
    result = dict(build=build, sha256=BUILDS[build][0], load_base=BASE, pin=PIN, run='PASS',
                  productive_graph='BLOCKED', second_clip='BLOCKED', bit10='OPEN',
                  inactive=runs['inactive'], source=runs['source'], common_admission=resumed['admission'],
                  common_supplier=resumed['supplier'], metadata=resumed['metadata'],
                  cold=runs['cold'], property=setting)
    for case in ('delay', 'resume', 'published', 'bundle'):
        result[case] = {k: v for k, v in runs[case].items() if k not in ('admission', 'supplier', 'metadata')}
    return json.loads(json.dumps(encode(result)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--trace', action='store_true')
    group.add_argument('--check-trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    result = replay(load_master(args.master, args.build), args.build)
    if args.check_trace and result != json.loads(TRACE.read_text())[args.build]:
        raise SystemExit('inspect --trace before changing the reference')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{args.build} PASS: two native wakes, graph return 7 -> 5, setting 0 -> 1; '
              'no W8 assignment or second movie')


if __name__ == '__main__':
    main()
