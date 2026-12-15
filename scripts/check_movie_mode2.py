"""Follow a single stock mode-2 movie STOP through its registered tasks."""

import argparse
from contextlib import ExitStack, contextmanager
import hashlib
import json
from pathlib import Path

from unicorn import UC_HOOK_MEM_WRITE

from analyze_frame_producer import BASE, load_master
from check_avc_stop_pending import replay
from movie_mode2_upper import Mode2Movie, SITES
from movie_mode2_work import Mode2Work
from movie_mux_worker import MUX_STATE, MovieMuxWorker
from movie_tail_inventory import CLOSE_CALLS, FirstRecordOwner, tail_inventory, watch_disposition
from trace_mipu_registration import format_hex
from trace_mipu_wait import PC, R0, R1, code_hooks, word


TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/movie-mode2-trace.json'
CASES = ('standard', 'empty', 'preexisting_error')
LATCH = MUX_STATE + 0x18


@contextmanager
def observe_close(movie, build):
    """Place discard and writer error propagation on the same clock as STOP."""
    trace = movie.trace
    read, store = {'C1.62': (0x104a79c0, 0x104885f4),
                   'C1.70': (0x104a8890, 0x104894c4)}[build]
    pop, clear, reset = CLOSE_CALLS[build]
    sites = {pop: 'lane1_pop_null', clear: 'ring_reset', reset: 'inlet_reset',
             read: 'writer_latch_load', store: 'movie_error_store'}
    seen = []

    def record(cpu, pc, width, unused):
        seen.append(pc)
        if pc == read:
            assert cpu.reg_read(R0) == MUX_STATE and word(trace, LATCH) == 1
            movie.log(sites[pc], pc=pc, address=LATCH, value=word(trace, LATCH))
        elif pc == store:
            assert cpu.reg_read(R0) == 1
            movie.log(sites[pc], pc=pc, address=cpu.reg_read(R1) + 4, value=cpu.reg_read(R0))
        else:
            movie.log(sites[pc], pc=pc, address=cpu.reg_read(R0))

    def latch_write(cpu, access, addr, width, value, unused):
        movie.log('writer_latch_write', pc=cpu.reg_read(PC), address=addr, width=width, value=value)

    hook = trace.cpu.hook_add(UC_HOOK_MEM_WRITE, latch_write, begin=LATCH, end=LATCH + 3)
    try:
        with code_hooks(trace, dict.fromkeys(sites, record)):
            yield
        assert seen == [pop, clear, reset, read, store], seen
    finally:
        trace.cpu.hook_del(hook)


def run_case(data, build, *, subscribe=True, preexisting_error=False, work_factory=Mode2Work):
    timeline = []
    with ExitStack() as stack:
        def prepare(service, version):
            movie = Mode2Movie(service, version, timeline)
            movie.mux = MovieMuxWorker(service, version)
            movie.mux_open = movie.mux.open()
            assert word(movie.trace, LATCH) == 0
            if preexisting_error:
                # The only changed starting condition in this paired case.
                movie.trace.put(LATCH, 'I', 1)
            movie.log('writer checkpoint', error_latch=word(movie.trace, LATCH))
            movie.owner = FirstRecordOwner(service, version, subscribe=subscribe)
            stack.enter_context(movie.owner.observe())
            movie.work = work_factory(service, version, timeline)
            stack.enter_context(movie.work.observe())
            stack.enter_context(movie.observe())
            stack.enter_context(observe_close(movie, version))
            movie.follows_source_worker = True
            return movie

        def finish(movie, alarm):
            with watch_disposition(movie.service, build) as disposition:
                movie.reach_work()
                work = movie.work.run_ready(alarm)
                upper = movie.finish_upper(alarm, work['result'])
            return dict(mux_open=movie.mux_open, movie_posts=movie.movie_posts(),
                        transitions=list(movie.transitions), work=work, disposition=disposition, **upper)

        report = replay(data, build, True, late_offer=True, clock_delivery='deliver', movie_runner=prepare,
                        inventory=tail_inventory, movie_completion=finish, event_capacity=40)
    # The prefix-only name does not describe the slot after the worker ran.
    slot = report.pop('model_slot_unchanged')
    assert slot == (0x20006400, int(not subscribe))
    return dict(subscribe=subscribe, preexisting_error=preexisting_error, timeline=timeline,
                final_frame_pointer_and_pool_count=slot, **report)


def checkpoint(reports):
    """Keep ordered observations, not the full kernel register and timer dump."""
    common = reports['standard']['inventory_after_stop']
    cases = {}
    for name in CASES:
        case = reports[name]
        assert case['inventory_after_stop'] == common
        phases = case['following_movie_phases']
        timeline = case['timeline']
        events = [row['event'] for row in timeline]
        has_a = case['subscribe']
        assert events.count('owner STOP') == events.count('common teardown') == 1
        assert events.count('work_callback') == events.count('higher 0x80 poster') == 1
        assert events.count('first_record') == events.count('report_copy') == int(has_a)
        assert events.count('movie requests writer stop') == events.count('writer ACK 2') == 1
        # The queue copies one or two payload bytes into a zeroed 92-byte
        # envelope. Compare the callback and both bytes at each native BLX.
        sent = [(r['callback'], r['payload'].ljust(4, '0')) for r in timeline
                if r['event'] == 'dispatch enqueue']
        received = [(r['callback'], r['payload']) for r in timeline if r['event'] == 'dispatch receive']
        assert sent[:-1] == received and sent[-1][1] == '0100'
        assert [p for _, p in received] == [
            '0200', '0204', '0205', '0200', '0206', '0200', '0300', '0400', '0207']
        assert events.index('work_callback') < events.index('higher 0x80 poster') < events.index('common teardown')
        assert (events.index('writer ACK 2') < events.index('higher 0x80 poster')) == has_a
        assert [row['notice'] for row in timeline if row['event'] == 'avc_notice'] == [0x420c0001, 0x420c0002]
        assert [row['bits'] for row in timeline if row['event'] == 'higher handles'] == (
            [0x20, 0x40, 0x80] if has_a else [0x20, 0x80])
        poster = timeline[events.index('higher 0x80 poster')]
        assert (poster['higher_state'], poster['dispatch_stage']) == (2, 7)
        assert phases['closed']['phase10_output'] == 1
        assert [(r['notice'], r['argument']) for r in timeline if r['event'] == 'higher emit'][-2:] == [
            (0x04180101, 3), (0x04180003, 0)]
        idle = phases['higher_idle']
        assert (idle['higher_state'], idle['higher_wait']['state'], idle['pending_dispatch']) == (0, 2, 1)
        assert phases['phase4']['close_returns'] == [1] and phases['phase4']['writer_latch'] == 1
        assert events.index('writer_latch_write') < events.index('writer ACK 2')
        assert events.index('writer_latch_load') < events.index('movie_error_store') < events.index('movie ACK 0x10')
        cases[name] = dict(subscribed=has_a, initial_writer_error=case['preexisting_error'],
                           timeline=timeline, movie_posts=phases['movie_posts'], work=phases['work'],
                           final_frame_pointer_and_pool_count=case['final_frame_pointer_and_pool_count'],
                           disposition=phases['disposition'], after_outer=phases['outer']['inventory'])
    normal, error = (cases[k]['timeline'] for k in ('standard', 'preexisting_error'))
    assert len(normal) == len(error)
    assert [a['event'] for a, b in zip(normal, error) if a != b] == [
        'writer checkpoint', 'movie requests writer stop']
    return format_hex(dict(master_sha256=reports['sha256'], load_base=reports['base'],
                           shared_inventory_at_avc_reply=common, cases=cases))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    parser.add_argument('master', type=Path)
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--trace', action='store_true', help='emit only the per-build reference fields')
    output.add_argument('--check-trace', action='store_true', help='compare with the tracked offline trace')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without optimization to keep trace assertions enabled')
    data = load_master(args.master, args.build)
    reports = dict(sha256=hashlib.sha256(data).hexdigest(), base=BASE,
                   standard=run_case(data, args.build), empty=run_case(data, args.build, subscribe=False),
                   preexisting_error=run_case(data, args.build, preexisting_error=True))
    actual = checkpoint(reports)
    if args.check_trace:
        expected = json.loads(TRACE.read_text(encoding='utf-8'))[args.build]
        if expected != actual:
            raise SystemExit(f'{args.build}: trace differs; inspect --trace before changing the reference')
        print(f'{args.build} PASS: single mode-2 STOP, empty list, pre-existing writer error')
        print(f'{args.build} BLOCKED: physical release, codec output and finalized MOV')
    else:
        print(json.dumps(actual if args.trace else format_hex(reports), indent=2))


if __name__ == '__main__':
    main()
