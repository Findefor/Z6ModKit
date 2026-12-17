"""Compare stock W8/MIPU geometry and model write widths for movie modes 6/7.

The same-CPU Nikon fixture supplies output state and mode. An explicit ROM
profile and modeled allocator provide native resource-0x1A descriptors.
The pinned FE/MIPU model uses a synthetic scene and writes 8-bit rows; the
result neither implements packed W8 output nor proves camera behavior.
"""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory

from analyze_frame_producer import CTX, load_master
from avc_pixel_planes import C_SIZE, Y_SIZE, digest
from avc_producer_config import descriptor
from avc_producer_stream import fresh_output
import avc_w8_mipu as mipu
from avc_w8_owner import W8Owner
from check_nikon_joint import require_equal
from avc_pixel_model import library
from check_avc_pixels import execute
from check_nikon_wide import Marked, Wide, WidePlanes, check_movie, prepare
from movie_iip_model import MODEL
from trace_card_avc import ENCODER, prepare_encoder
from trace_iip_completion import completion_fixture
from trace_mipu_wait import code_hooks, return_from_service, word


WIDTHS = {6: (2014, 2016, 2, 0), 7: (2014, 3024, 1, 2)}
HEIGHT = 1130


class JoinedMipu(mipu.Mipu):
    def configure(self, frame, arg):
        # Both depth arms in the joined fixture return to the mailbox, unlike
        # the independent legacy mode-6 fixture's peer handshake.
        super().configure(frame, arg, return_to_mailbox=True)


def verify_geometry(mode, desc, registers, tail, write_lengths):
    width, pitch, tag, image_format = WIDTHS[mode]
    require_equal('native descriptor geometry',
                  (desc['tag'], desc['format'], desc['active'], desc['pitch'], desc['crop']),
                  (tag, image_format, (width, HEIGHT), (pitch, pitch), (4, 4)))
    require_equal('MIPU geometry', registers,
                  {'crop_y_height': (4 << 16) | HEIGHT, 'width_crop_x': (width << 16) | 4,
                   'pitch': pitch})
    require_equal('model widths on Y/C', write_lengths, [width])
    require_equal('untouched bytes at end of pitch', tail, pitch - width)


def submit_model_planes(producer, source):
    """Prove a bus read of the written prefix without calling it packed data."""
    t, b = producer.t, producer.build
    expected = mipu.luminance('A', *source.crop, width=source.width,
                              height=source.height)[:1080, :1920].tobytes()
    y, c = source.pairs[0]
    pair = producer.frames[0][4]
    # Disable the LV peer. Otherwise an IIP result can have a matching Y
    # plane without reading the first MIPU DRAM generation.
    producer.dev.lib.probe_peer(None)
    producer.dev.targets = list(zip(pair, (Y_SIZE, C_SIZE)))
    with code_hooks(t, dict.fromkeys(ENCODER[b].ring_locks, return_from_service)):
        _, packet = producer.submit(1, producer.tick)
    require_equal('queued slot', bool(packet), True)
    require_equal('stock submit result', producer.events[-1]['result'], 1)
    actual_y, actual_c = [bytes(t.cpu.mem_read(addr, size)) for addr, size in producer.dev.targets]
    transfers = [op for op in producer.dev.io if not (op[0] == 'read' and 0xc0000000 <= op[1] < 0xc3000000)]
    require_equal('current W8 DRAM to W1 model copy',
                  fresh_output(transfers, pair, expected, actual_y, actual_c,
                               source=y, pitch=source.stride, gap=c - y), True)
    require_equal('LV peer reads', source.lib.w8_hits(), 0)
    return {'native': producer.events[-1], 'source': (y, c), 'planes': pair,
            'transfers': len(transfers), 'w1_sha256': [digest(actual_y), digest(actual_c)]}


def owned_pool(t, b, image, mode, profile='STANDARD'):
    card = prepare(t, b, image, profile=profile, sink='response' if mode == 7 else 'eight_bit')
    require_equal('selected native mode', card['mode'], mode)
    owner = W8Owner(t, b, mode=mode, rate=4)
    owner.prepare(CTX)
    owned = owner.slots[0]['descriptor']
    require_equal('owned descriptor vs input constructor',
                  {k: v for k, v in owned.items() if k != 'planes'},
                  {k: v for k, v in card['source_descriptor'].items() if k != 'planes'})
    card.update(owner=owner, source=None, source_descriptor=owned)
    return card


class Developed(WidePlanes):
    # The model's linear tone and gain arrays are not derived from Picture
    # Control. Verify the same scene under two different stock conversions.
    def bind_source(self, stack):
        self.idr_y = {3: mipu.target('A')}
        self.up = self.r.upstream = JoinedMipu(self.r, shape=(2014, HEIGHT, 3024))
        stack.callback(self.r.dev.lib.probe_peer, None)

    def start_source(self):
        self.up.start()
        self.r.dev.lib.probe_peer(None)  # require real DRAM traffic for every row

    def source(self, n, base):
        u = self.up
        assert base == u.pairs[(n - 1) % 2][0]
        frame = self.r.frames[n - 1][0]
        assert descriptor(self.t, word(self.t, frame + 0x94))['planes'] == u.pairs[(n - 1) % 2]
        u.tick(n)
        assert u.lib.w8_hits() == 0 and u.lib.w8_generation() == 1
        return self.idr_y[3], digest(self.t.cpu.mem_read(base, u.stride * u.height))


class DevelopedMovie(Wide):
    def __init__(self, image, profile):
        super().__init__(image)
        self.profile = profile

    def prepare(self, t, b):
        return owned_pool(t, b, self.image, 7, self.profile)

    def connect(self, s, m, b, v):
        self.planes = Developed(s, m, b, v, self.case)
        return self.planes


def develop(build, image, profile, lib):
    stream = DevelopedMovie(image, profile)
    with TemporaryDirectory() as folder:
        run = execute(image, build, lib, 'A', Path(folder) / 'scene.MOV', producer=stream,
                      fhd30=True, target=mipu.target)
    check_movie(run, modeled_scene=True)
    p = stream.planes
    assert len(p.r.observed) == 15 and not p.r.dev.denied
    assert p.up.refill_checks == 3 and not p.up.lib.w8_hits()
    info = run['file']
    return dict(picture=p.r.src['joined']['output']['snapshot'], raw_job=p.up.job['traffic'],
                w8_pairs=p.up.pairs, submits=p.r.observed, config=p.up.config_packet,
                start=p.up.start_packet, idr_reads=run['results'][0]['reads'],
                movie={key: info[key] for key in ('sha256', 'bytes', 'decoded_sha256', 'decoded',
                                                 'timescale', 'duration', 'p_skip_count')})


def run_case(build, image, mode):
    def configure(t, b):
        return owned_pool(t, b, image, mode)

    with completion_fixture(image, build, prepare_card=configure) as (t, flags, card, *_):
        prepare_encoder(t, build)
        producer = Marked(SimpleNamespace(trace=t, flags=flags, card=card), build,
                          SimpleNamespace(inputs=[0] * 64), 'enabled')
        with producer.attached():
            for n in range(1, 5):
                producer.acquire(n)
            producer.batch()
            desc = card['source_descriptor']
            width, pitch = desc['active'][0], desc['pitch'][0]
            # Supply only the Python readback dimensions. The pinned C model
            # still decodes every register and writes the rows.
            source = producer.upstream = JoinedMipu(producer, shape=(width, HEIGHT, pitch))
            try:
                producer.start()
                source.start()
                regs = {'crop_y_height': source.lib.w8_read(0x400),
                        'width_crop_x': source.lib.w8_read(0x40c),
                        'pitch': source.lib.w8_read(0x4c8)}
                y, c = source.pairs[0]
                plane_events = [(addr, size) for op, addr, size in source.io
                                if op == 'W' and addr not in source.raw_addresses]
                lengths = sorted({size for _, size in plane_events})
                tails = [bytes(t.cpu.mem_read(addr + width, pitch - width)) for addr in (y, c)]
                require_equal('first row tail bytes', tails, [mipu.FILL * (pitch - width)] * 2)
                verify_geometry(mode, desc, regs, pitch - width, lengths)
                submitted = submit_model_planes(producer, source)
                return {'descriptor': desc, 'mipu': regs, 'config_return': source.reg.os_receive,
                        'request': list(source.config_packet), 'start': list(source.start_packet),
                        'start_pc': source.go,
                        'copies': source.copies, 'io': source.job['traffic'],
                        'write_lengths': lengths, 'untouched_tail': pitch - width,
                        'width_3_over_2': width * 3 // 2, 'submitted_model_prefix': submitted}
            finally:
                producer.dev.lib.probe_peer(None)


def movie_witness(build, movie):
    """Project verified container observables, never permission or wire depth."""
    info = movie['movie']
    rate = info['decoded'] * info['timescale'] / info['duration']
    return dict(id='model-fhd30-'+movie['picture']['preset_name'].lower(), build=build,
                provenance='claim.nikon-developed: conditional lower OPEN, modeled scene, MOV '+info['sha256'],
                inputs=dict(frame_mode='1080p30', container='mov'),
                observed=dict(file_fps=f'{rate:.2f}', video_codec='h264_avc'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--json', action='store_true')
    output.add_argument('--witnesses', action='store_true', help='one build; input for roadmap/compare')
    args = parser.parse_args()
    if not (args.master_170 or args.master_162):
        parser.error('supply at least one pinned stock EG master')
    if args.witnesses and args.master_170 and args.master_162:
        parser.error('select a single witness build')
    if not __debug__:
        parser.error('do not run with -O')
    reports = {}
    for build, path in (('C1.70', args.master_170), ('C1.62', args.master_162)):
        if path is not None:
            image = load_master(path, build)
            cases = {str(mode): run_case(build, image, mode) for mode in WIDTHS}
            with library(MODEL / 'expeed6_h264.c') as lib:
                pair = [develop(build, image, profile, lib) for profile in ('STANDARD', 'NEUTRAL')]
            assert pair[0]['picture']['converted'] != pair[1]['picture']['converted']
            assert pair[0]['movie'] == pair[1]['movie']
            reports[build] = dict(cases, movies=pair)
    if args.witnesses:
        print(json.dumps([movie_witness(b, movie) for b, cases in reports.items()
                          for movie in cases['movies']], sort_keys=True))
    elif args.json:
        print(json.dumps(reports, sort_keys=True))
    else:
        for build, cases in reports.items():
            print(f'{build}: PASS mode-6/7 geometry; mode-7 model writes '
                  f'{cases["7"]["write_lengths"][0]} bytes at 3024 pitch; equal modeled STANDARD/NEUTRAL MOVs (not packed W8)')


if __name__ == '__main__':
    main()
