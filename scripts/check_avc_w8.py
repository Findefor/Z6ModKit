"""Trace mode-6 MIPU DRAM generation, IIP reads, H.264 and the movie writer."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from analyze_frame_producer import BASE, BUILDS, CTX, load_master
from avc_pixel_model import MODEL_SHA256, library
from avc_pixel_planes import CHROMA, digest
from avc_producer_config import PRESET, prepare_fhd_pool
from avc_producer_stream import Produced, Stale, transfers
from avc_w8_crop import inspect_crop
from avc_w8_mipu import H, STRIDE, Mipu, luminance, target
from avc_w8_owner import W8Owner, run_case
from check_avc_output import encode
from check_avc_pixels import execute
from check_avc_producer import summarize_movie
from movie_iip_model import CHROMA_PATCH, HASHES, LIVE_PATCH, MODEL, PHASE_PATCH, PIN, W8_PATCH
from trace_mipu_wait import word

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/avc-w8-source.json'


class W8:
    def __init__(self, case):
        self.case = case

    def prepare(self, trace, build):
        card = prepare_fhd_pool(trace, build, source=None)
        owner = W8Owner(trace, build)
        self.startup = owner.prepare(CTX)
        card.update(owner=owner, source_descriptor=owner.slots[0]['descriptor'])
        return card

    def connect(self, service, model, build, variant):
        self.planes = Pipeline(service, model, build, variant, self.case)
        return self.planes


class Pipeline(Produced):
    def bind_source(self, stack):
        self.idr_y = {1: target('A'), 61: target('B')}
        self.up = self.r.upstream = Mipu(self.r)
        self.w8_before = []
        stack.callback(self.r.dev.lib.probe_peer, None)

    def start_source(self):
        self.up.start()

    def cached(self, n, io, y, active, chroma):
        # Diagnostic only. Follow unchanged-generation hits up to the
        # first out-of-row attempt, without declaring any of them fresh.
        return (self.r.case == 'cache' and n < 61 and not io and y == active
                and chroma == CHROMA and self.inputs[-1]['previous'] is not None)

    def source(self, n, base):
        u = self.up
        index = (n-1) % 2
        obj = u.owner.issued[n-1]
        assert base == u.pairs[index][0] == obj['planes'][0]
        assert word(self.t, obj['frame'] + 0x94) == obj['object']
        assert not word(self.t, u.owner.static)
        if n % 4 == 1:
            assert not u.owner.members(0x90)
            job = self.r.request['input']
            for i, member in enumerate(u.owner.issued[-4:]):
                addr = job + 0x18 + i * 0x68
                assert self.t.cpu.mem_read(addr, 0x68) == self.t.cpu.mem_read(member['object'], 0x68)
        if n == 61:
            assert self.m.frames == 55 and self.inputs[-1]['generation'] == 60
        u.tick(n)
        self.w8_before.append(u.lib.w8_generation())
        assert u.lib.w8_hits() == 9 * (n-1)
        return self.idr_y[1 if n <= 60 else 61], digest(self.t.cpu.mem_read(base, STRIDE * H))

def continuous(case, run):
    p = case.planes
    u, r, owner = p.up, p.r, p.up.owner
    issued = owner.issued
    assert len({m['object'] for m in issued}) == len(issued) == 120
    assert owner.members(0x70) == [m['object'] for m in issued[4:]]
    assert not owner.members(0x90) and not owner.members(0x50)
    assert r.src['mode'] == 6 and r.src['kind'] == 9 and run['setup']['preset'] == PRESET
    assert u.status_at_write == [0, 0x1000, 0x1000]
    assert p.w8_before == [1] * 60 + [2] * 60
    assert u.lib.w8_hits() == 120 * 9 and not r.dev.denied
    assert [f['y_sha256'] for f in p.inputs] == [
        digest(p.idr_y[1])] * 60 + [digest(p.idr_y[61])] * 60
    sources = [m['planes'][0] for m in issued]
    movie = summarize_movie(run, p, sources)
    assert movie['file']['sync'] == [1, 61]
    movie['row_shape'].update(source_y_cycle=sources[:2], source_c_cycle=[c for _, c in u.pairs])
    for n, idr in zip((1, 61), movie['idrs']):
        m = issued[n-1]
        idr.update(w8=dict(frame=m['frame'], descriptor=m['object'], backing=m['allocation'],
                           planes=m['planes'], generation=p.w8_before[n-1]))
    # +70 is NOT an ownership release: the pinned status never requests
    # a new MIPU bank. +90, in contrast, is consumed every four submissions.
    return dict(startup=case.startup, first_four=issued[:4], owner=dict(
                    frame_94=[m['object'] for m in issued],
                    backing_indices=[m['index'] for m in issued],
                    requests_left_70=len(owner.members(0x70)), requests_left_90=0,
                    gate_8c=word(p.t, u.reg.handler_context + 0x8c)),
                mipu=u.report(), generation_before_iip=p.w8_before, movie=movie)


def rejected(case, reason):
    p = case.planes
    u, r = p.up, p.r
    if case.case == 'cache':
        # The original have=true branch suppresses unchanged writes, then
        # invalidates *all* old encoder entries when the LV generation changes.
        assert type(reason) is ValueError and reason is r.dev.error
        assert p.m.frames == 55 and len(p.inputs) == 60 and u.lib.w8_generation() == 2
        hits = [row['generation'] for row in p.inputs if not row['fresh']]
        assert hits[0] == 31
        pending = [57, 58, 59, 60]
        expected = [(addr, size) for n in pending
                    for op, addr, size in transfers(p.pair(n)) if op == 'write']
        assert r.dev.denied == expected
        for n in pending:
            assert digest(p.t.cpu.mem_read(p.pair(n)[0], 1920*1080)) == digest(target('A'))
        return dict(first_unchanged_hit=hits[0], hit_count=len(hits), at=61, completed=55,
                    generation=2, scheduled=p.pair(61), attempted=[p.pair(n) for n in pending],
                    pending=pending, first_denied=expected[0], denied_writes=len(expected))
    assert isinstance(reason, Stale)
    n, row, count, first = reason.args
    assert row['submit']['result'] == 1 and count == 3240 and not row['fresh']
    assert first == list(transfers((row['y'], row['c']), u.pairs[0][0]))[:2]
    obs = u.generations[-1]
    if case.case == 'same_key':
        assert n == 61 and obs['counter'] == 61 and obs['generation'] == 1
        assert obs['traffic']['writes'] == 0 and not u.io
        assert obs['scene'] != u.generations[0]['scene']
        assert obs['surfaces'] == u.generations[0]['surfaces']
        assert row['y_sha256'] == digest(target('A')) != row['expected_y']
    else:
        assert n == 1 and u.crop in ((0, 4), (4, 0))
        shifted = luminance('A', *u.crop)[:1080, :1920].tobytes()
        assert row['y_sha256'] == digest(shifted) != row['expected_y']
    return dict(at=n, crop=u.crop, stores=[w for w in u.registers if w[1] in (0x400, 0x40c)],
                observation=obs, first_iip_transfers=first, rejected=row)


def replay(data, build, lib, directory):
    case = W8('good')
    path = directory / (build + '-w8.MOV')
    result = continuous(case, execute(data, build, lib, 'AB', path, producer=case, target=target))
    controls = {}
    for name in ('same_key', 'cache', 'zero_x', 'zero_y'):
        negative = W8(name)
        try:
            execute(data, build, lib, 'AB', directory / name, producer=negative, target=target)
        except (Stale, ValueError) as error:
            controls[name] = rejected(negative, error)
        else:
            raise AssertionError(f'negative control passed unexpectedly: {name}')
    alt = run_case(data, build, profile=3)
    assert alt['startup']['slots'][0]['planes'] != result['startup']['slots'][0]['planes']
    controls.update(profile3=alt['startup'], absent_resource=run_case(data, build, resource=False),
                    separate_iip_only=inspect_crop(data, build))
    return encode(dict(status='PASS', build=build, sha256=BUILDS[build][0], load_base=BASE,
        pin=PIN, h264=MODEL_SHA256, iip=HASHES['expeed6_iip.c'],
        patches={p.name: digest(p.read_bytes()) for p in (PHASE_PATCH, CHROMA_PATCH, LIVE_PATCH, W8_PATCH)},
        continuous=result, controls=controls))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    parser.add_argument('--output', type=Path, help='keep verified movie in this directory')
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--trace', action='store_true')
    options.add_argument('--check-trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    data = load_master(args.master, args.build)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with library(MODEL / 'expeed6_h264.c') as lib, TemporaryDirectory(dir=args.output) as temp:
        result = replay(data, args.build, lib, Path(temp))
        if args.check_trace and result != json.loads(TRACE.read_text())[args.build]:
            raise SystemExit(f'{args.build}: inspect --trace before changing the reference')
        if args.output:
            src = Path(temp) / (args.build + '-w8.MOV')
            dst = args.output / src.name
            try:
                os.link(src, dst)
            except FileExistsError:
                if dst.is_symlink() or src.read_bytes() != dst.read_bytes():
                    parser.error(f'refusing to overwrite {dst}')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        file = result['continuous']['movie']['file']
        print(f"{args.build} PASS: {file['sha256']}, 2 MIPU generations, 120 decoded frames; "
              "stale, speculative writes and crop controls detected")


if __name__ == '__main__':
    main()
