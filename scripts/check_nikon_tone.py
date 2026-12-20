"""Carry stock ROM tone-table A/B through the conditional mode-7 model MOV.

The native uploader is replayed separately. Copy only its six RGB register
windows at the modeled MIPU START boundary, not the original selector or
HDMI pipeline. Neither the reference tables nor this synthetic scene prove
an active Picture Control, real packing, or a physical recording.
"""
import argparse
import json
from pathlib import Path
from struct import iter_unpack, pack
from tempfile import TemporaryDirectory

import numpy as np

from analyze_frame_producer import BUILDS, load_master
from avc_pixel_model import library
from avc_pixel_planes import CHROMA, digest, planar_chroma
from avc_w8_mipu import BASE as MIPU_BASE, FILL
from check_avc_pixels import execute
from check_nikon_joint import require_equal
from check_nikon_mipu import Developed, DevelopedMovie, HEIGHT, JoinedMipu
from check_tone_bank_pixels import CASES, RGB, SITES, prepare
from movie_iip_model import MODEL


ARMS = (('ordinary', 'STANDARD', 'ordinary'), ('reference', 'STANDARD', 'both'),
        ('bank1_only', 'STANDARD', 'bank1'), ('neutral', 'NEUTRAL', 'ordinary'),
        ('bank0_only', 'STANDARD', 'bank0'), ('restore', 'STANDARD', 'restore'))
WINDOW_BYTES = 412  # 205 LE halfwords followed by the uploader's 2 pad bytes
REGISTER_BYTES = 0x6000


def register_image(read):
    return b''.join(pack('<I', read(offset)) for offset in range(0, REGISTER_BYTES, 4))


def install_tables(lib, tables, extra=()):
    require_equal('uploader register image size', len(tables), REGISTER_BYTES)
    before = register_image(lib.w8_read)
    expected = bytearray(before)
    for offset, size in (*((off, WINDOW_BYTES) for off in RGB), *extra):
        payload = tables[offset:offset + size]
        expected[offset:offset + size] = payload
        for i, (word,) in enumerate(iter_unpack('<I', payload)):
            lib.w8_write(offset + i * 4, word)
    after = register_image(lib.w8_read)
    if after != expected:
        raise ValueError('MIPU table readback or non-tone register mismatch')
    return digest(before)


class ToneMipu(JoinedMipu):
    extra = ()
    neutral = True

    def __init__(self, producer, registers):
        self.registers_input = registers
        self.active_y = None
        super().__init__(producer, shape=(2014, HEIGHT, 3024))

    def store(self, cpu, action, addr, width, value, unused):
        super().store(cpu, action, addr, width, value, unused)
        if self.writes[-1] == (self.go, 8, 1):
            # Native START has armed the job, but the model callback has not
            # yet consumed the windows. This is the only intervention.
            self.initial_registers = install_tables(self.lib, self.registers_input, self.extra)

    def surfaces(self, variant, *, first_only=False):
        assert variant == 'A'
        results = []
        for i, pair in enumerate(self.pairs):
            y, c = [np.frombuffer(self.t.cpu.mem_read(addr, rows * self.stride),
                                  np.uint8).reshape(rows, self.stride)
                    for addr, rows in zip(pair, (self.height, self.height // 2))]
            for plane in (y, c):
                assert np.all(plane[:, self.width:] == FILL[0])
            active = y[:, :self.width].tobytes()
            if self.active_y is None:
                self.active_y = active
                self.card_y = y[:1080, :1920].tobytes()
                self.active_c = c[:, :self.width].tobytes()
                self.card_c = c[:540, :1920].tobytes()
                if self.neutral:
                    assert self.card_c == CHROMA and np.all(c[:, :self.width] == 128)
            untouched = first_only and i != 0
            assert active == (FILL * len(active) if untouched else self.active_y)
            assert c[:, :self.width].tobytes() == (FILL * len(self.active_c) if untouched else self.active_c)
            results.append(dict(pair=pair, y=digest(active), c=digest(c[:, :self.width].tobytes())))
        return results


class TonePlanes(Developed):
    source_type = ToneMipu

    def __init__(self, service, model, build, variant, case, registers):
        super().__init__(service, model, build, variant, case)
        self.registers_input = registers

    def bind_source(self, stack):
        self.up = self.r.upstream = self.source_type(self.r, self.registers_input)
        stack.callback(self.r.dev.lib.probe_peer, None)

    def start_source(self):
        super().start_source()
        # Snapshot expectations upstream, before the first IIP transfer.
        self.idr_y = {3: self.up.card_y}
        self.expected_c = CHROMA if self.up.neutral else self.up.card_c


class ToneMovie(DevelopedMovie):
    planes_type = TonePlanes

    def __init__(self, image, profile, registers):
        super().__init__(image, profile)
        self.registers_input = registers

    def connect(self, service, model, build, variant):
        self.planes = self.planes_type(service, model, build, variant, self.case, self.registers_input)
        return self.planes

    def expected_y(self, variant):
        assert variant == 'A'
        return self.planes.idr_y[3]


def run_arm(image, build, lib, profile, tables, path, *, movie_type=ToneMovie):
    movie = movie_type(image, profile, tables)
    row = execute(image, build, lib, 'A', path, producer=movie, fhd30=True,
                  target=movie.expected_y)
    records, inputs, info = row['results'], row['inputs'], row['file']
    planes = movie.planes
    require_equal('FHD30 samples and IDs',
                  (len(records), len(inputs), info['decoded'], info['ffprobe_packets'],
                   info['timescale'], info['duration'], info['idr_count'], info['p_skip_count']),
                  (15, 15, 15, 15, 30000, 15015, 1, 14))
    assert len(planes.r.observed) == 15 and len(planes.refills) == 3
    assert not planes.r.dev.denied and planes.up.refill_checks == 3 and not planes.up.lib.w8_hits()
    assert [r['generation'] for r in records] == [3] + [None] * 14
    assert not any(row['reads'] for row in records[1:])
    assert all(r['fresh'] and r['transactions'] == 3240 and r['submit']['result'] == 1 for r in inputs)
    third = inputs[2]
    y = movie.expected_y('A')
    assert {row['y_sha256'] for row in inputs} == {digest(y)}
    assert [read['address'] for read in records[0]['reads']] == [third['y'], third['c']]
    assert [read['sha256'] for read in records[0]['reads']] == [third['y_sha256'], third['c_sha256']]
    assert {row['c_sha256'] for row in inputs} == {digest(planes.expected_c)}
    assert info['decoded_sha256'] == digest(y + planar_chroma(planes.expected_c))
    first_fe, = planes.up.generations
    assert first_fe['generation'] == 1
    native_tone = [(pc, offset, value) for pc, offset, value in planes.up.writes
                   if any(base <= offset < base + WINDOW_BYTES for base in RGB)]
    require_equal('native MIPU0 RGB writes in the joined run', native_tone, [])
    return y, dict(picture=planes.r.src['joined']['output']['snapshot'], raw_sha256=first_fe['raw'],
                   mipu_start=planes.up.go, initial_registers=planes.up.initial_registers,
                   mipu_rgb_writes=native_tone, w8_pairs=planes.up.pairs,
                   rgb_sha256=[digest(tables[offset:offset + WINDOW_BYTES]) for offset in RGB],
                   mipu_y_sha256=planes.up.job['surfaces'][0]['y'], w1_y_sha256=third['y_sha256'],
                   idr_reads=records[0]['reads'],
                   movie={key: info[key] for key in ('sha256', 'bytes', 'decoded_sha256', 'decoded',
                                                     'timescale', 'duration', 'p_skip_count')})


def compare_arms(reports):
    base, ref, second, neutral, first, restore = (reports[name] for name, *_ in ARMS)
    assert restore == base
    assert first['picture'] == base['picture']
    assert first['rgb_sha256'][::2] == ref['rgb_sha256'][::2]
    assert first['rgb_sha256'][1::2] == base['rgb_sha256'][1::2]
    for key in ('raw_sha256', 'mipu_start', 'initial_registers', 'w8_pairs'):
        assert all(row[key] == base[key] for row in reports.values()), key
    assert base['picture'] == ref['picture'] == second['picture']
    assert base['picture']['preset_name'] == 'STANDARD' and neutral['picture']['preset_name'] == 'NEUTRAL'
    assert base['picture']['converted'] != neutral['picture']['converted']
    assert base['rgb_sha256'] == neutral['rgb_sha256']
    for bank in (0, 1):
        assert all(a != b for a, b in zip(base['rgb_sha256'][bank::2], ref['rgb_sha256'][bank::2]))
    assert second['rgb_sha256'][::2] == base['rgb_sha256'][::2]
    assert second['rgb_sha256'][1::2] == ref['rgb_sha256'][1::2]
    for key in ('mipu_y_sha256', 'w1_y_sha256', 'idr_reads', 'movie'):
        assert base[key] == second[key] == neutral[key], key
        assert first[key] == ref[key], key
    for key in ('mipu_y_sha256', 'w1_y_sha256'):
        assert base[key] != ref[key], key
    assert base['movie']['decoded_sha256'] != ref['movie']['decoded_sha256'], 'decoded reference'


def run_build(build, master, lib, folder):
    image = load_master(master, build)
    prepared = dict(zip((name for name, _ in CASES), prepare(image, build)))
    arms = {}
    for name, profile, tables in ARMS:
        y, arms[name] = run_arm(image, build, lib, profile, prepared[tables],
                                folder / f'{build}-{name}.MOV')
        if name == 'ordinary':
            ordinary = np.frombuffer(y, np.uint8)
        arms[name]['decoded_changed_y_bytes'] = int(np.count_nonzero(ordinary != np.frombuffer(y, np.uint8)))
    compare_arms(arms)
    chooser, store, ordinary, reference, _ = SITES[build]
    return dict(status='PASS', master_sha256=BUILDS[build][0], load_base=0x10020000,
                uploader=dict(chooser=chooser, store=store, ordinary=ordinary, reference=reference,
                              mmio=[MIPU_BASE + offset for offset in RGB]), arms=arms)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not __debug__ or not (args.master_170 or args.master_162):
        parser.error('supply at least one pinned EG master and do not use -O')
    with TemporaryDirectory() as folder, library(MODEL / 'expeed6_h264.c') as lib:
        reports = {build: run_build(build, master, lib, Path(folder))
                   for build, master in (('C1.70', args.master_170), ('C1.62', args.master_162))
                   if master is not None}
    if args.json:
        print(json.dumps(reports, sort_keys=True))
    else:
        for build, report in reports.items():
            changed = report['arms']['reference']['decoded_changed_y_bytes']
            print(f'{build}: PASS, reference changes {changed}/2073600 luma bytes per decoded sample; '
                  'bank 1 only and NEUTRAL controls match ordinary (conditional model only)')


if __name__ == '__main__':
    main()
