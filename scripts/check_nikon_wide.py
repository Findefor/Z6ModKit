"""One-CPU HDMI/PC/card gate and a matched 30000/1001 MOV control.

No live camera. The frame window starts at a supplied **phase message**;
it is not a successful user-level START or a proof of routing on hardware.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from contextlib import ExitStack

from unicorn.arm_const import UC_ARM_REG_R6 as R6

from analyze_frame_producer import BASE, BUILDS, CFG, load_master
from analyze_frame_input import SOURCE as FACTORY
from avc_pixel_model import library
from avc_pixel_planes import CHROMA, C_SIZE, Y_SIZE, digest
from avc_producer_config import map_avc_preset, prepare_fhd_pool
from avc_producer_stream import (SOURCE, Produced, Producer, Scenario, fresh_output,
                                 source_bytes)
from avc_w8_frame import SITES as FRAME
from check_avc_output import before_open, session, counts
from check_avc_pixels import execute, SITES as CODEC, LIMIT
from check_nikon_joint import CASES, Replay, validate as validate_joint
from check_nikon_output import apply_output, validate as validate_output
from check_nikon_profile import apply_saved_profile, profile_snapshot, validate_profile
from movie_iip_model import MODEL
from trace_card_avc import AVC_ACTIVE, ENCODER, MUTEX_LOCK, SERIES, prepare_factory_mutexes
from trace_mipu_registration import initialise
from trace_mipu_wait import (LR, R0, R4, R5, R8, REGISTRATION, WaitTrace,
                             code_hooks, return_from_service, word)

PITCH, GAP = 3024, 0x342420


def prepare(t, b, image, *, profile='STANDARD', sink='response'):
    g = Replay(b, image, CASES[sink], cpu=t.cpu)
    try:
        transport = g.replay()
        validate_joint(b, sink, transport)
        settings = apply_saved_profile(g, profile)
        output = apply_output(g)
        if profile == 'STANDARD' and sink == 'response':
            validate_output(b, output)
        pic = profile_snapshot(g, CFG)
        assert pic == output['snapshot']
        validate_profile(b, profile, True, pic)
        assert pic['depth_tone'] == [int(sink == 'eight_bit'), 0, 0, 0]
        assert pic['format'] == [0, 1, 4] and pic['flags'] == 4
        assert not any(pic['rectangle'])
    finally:
        g.detach()
    cells = {key: g.cell(key) for key in (0x126d, 0x126e, 0x16a5, 0x1688, 0x16bf,
                                           0x168c, 0x161e, 0x1620, 0x1624, 0xc1e)}
    values = (int(sink == 'eight_bit'), 0, *output['live'], 1, 1, 4, 0, settings['saved_selection'])
    assert tuple(word(t, cell) for cell in cells.values()) == values
    profile_bytes = bytes(t.cpu.mem_read(CFG + 0x4f0, 0x58))
    card = prepare_fhd_pool(t, b, rate=4, from_snapshot=True)
    card['profile_bytes'] = profile_bytes
    card['live_cells'] = dict(zip(cells.values(), values))
    assert (card['mode'], card['kind']) == (output['mode'], output['job'])
    card['joined'] = dict(report=transport['report'], notice=transport['notice'],
                          initial=transport['output'], settings=settings, output=output)
    return card


class Marked(Producer):
    seed_legacy_config = False

    def bind(self):
        super().bind()
        self.observed = []
        t, b = self.t, self.build
        assert not word(t, CFG+0x16bc)
        # Recording has an existing mutex pool. Do not initialize a second one.
        if MUTEX_LOCK in self.flags.services:
            t.run(0x1026c758 if b == "C1.70" else 0x1026c61c)
        else:
            prepare_factory_mutexes(t, self.flags, b)
        for pc in (SERIES[b].register_notification, SERIES[b].register_forward):
            t.run(pc, stop=pc+6)
        # The display callback observes the original STOP through this event.
        start, slot = {'C1.70': (0x10637288, 0xc181c584),
                       'C1.62': (0x1063b7b0, 0xc181c324)}[b]
        assert not word(t, slot)
        t.run(start)
        assert word(t, slot) == slot-4

    def frame_fields(self, frame, n):
        t, sites = self.t, FRAME[self.build]
        if n == 1:
            self.samples = []
            d = self.dispatcher = word(t, sites.phase + 0x248)
            assert not word(t, d+0x114) and not word(t, d+0x124)
            if self.case != 'held':
                # Stage input only: mode-zero phase 3. Stop after the arm store.
                t.put(frame+0x800+8, 'BB', 0, 3)
                t.run(sites.phase, frame+0x800, stop=sites.phase+0x5c)
                assert t.unpack(d+0x12, 'BB') == (3, 0) and word(t, d+0x114) == 1
        # Run the original mode branch and signed-remainder path. The field
        # helper is entered via its actual factory BL; intervening work omitted.
        factory = FACTORY[self.build].factory
        t.run(factory+0x13e, stop=factory+0x176,
              regs=((R4, frame), (R5, 0), (R6, CFG), (R8, self.src['mode'])))
        t.run(factory+0x220, stop=factory+0x226, regs=((R4, frame),))
        mark = word(t, frame+0x270)
        flag, ordinal = t.unpack(frame+0x30, '2I')
        assert mark == 1 and (flag, ordinal) == ((0, 0) if self.case == 'held' else (1, n))
        self.samples.append((mark, flag, ordinal))

    def enqueue(self, slot):
        # Re-read the live frame's config at the native BL, not only before OPEN.
        t = self.t
        frame = self.frames[len(self.observed)][0]
        address = word(t, frame + 0x144)
        assert address == CFG and slot == word(t, frame + 0xa8)
        pic = self.src['joined']['output']['snapshot']
        assert bytes(t.cpu.mem_read(address + 0x4f0, 0x58)) == self.src['profile_bytes']
        assert all(word(t, cell) == value for cell, value in self.src['live_cells'].items())
        assert word(t, address + 0xac) == 4
        assert word(t, address + 0x544) == pic['preset_pointer']
        assert list(t.unpack(address + 0x46c, '4B')) == pic['depth_tone']
        assert list(t.unpack(address + 0x4d4, '3B')) == pic['format']
        assert t.unpack(address + 0x540, 'H')[0] == pic['preset_id']
        self.observed.append((frame, address, slot, word(t, address + 0x544)))
        if self.case != 'closed':
            return super().enqueue(slot)
        assert not t.unpack(AVC_ACTIVE, 'B')[0]
        pc = (t.cpu.reg_read(LR) & ~1) - 4
        triple = t.unpack(t.cpu.reg_read(R0), '3I')
        assert pc == t.s.event_a8+0x52 and triple == (slot+0x18, 1, 0)
        t.advance(t.s.submit, pc+4, thumb=True)
        assert t.cpu.reg_read(R0) == 0
        return pc, triple, None, 0


def probe(image, build, case):
    def configure(t, b):
        return prepare(t, b, image, profile='NEUTRAL' if case == 'neutral' else 'STANDARD',
                       sink='eight_bit' if case == 'eight' else 'response')

    with ExitStack() as stack:
        if case == 'closed':
            s, alarm = stack.enter_context(before_open(image, build, 48, None, configure))
        else:
            s, alarm, _, _ = stack.enter_context(session(
                image, build, [], LIMIT, preset=(1, 2, 0), prepare_card=configure, event_capacity=48))
            assert s.trace.unpack(CODEC[build].codec_config, '4BH') == (1, 2, 3, 0, 15)
        t, card = s.trace, s.card
        p = Marked(s, build, SimpleNamespace(inputs=[0]*64), case)
        with p.attached(), code_hooks(t, dict.fromkeys(ENCODER[build].ring_locks, return_from_service)):
            for n in range(1, 5):
                p.acquire(n)
            p.batch()
            frame, graph, arg, slot, pair = p.frames[0]
            row = dict(**card['joined'], fields=p.samples, table=word(t, graph+4),
                       descriptors={k:card[k+'_descriptor'] for k in ('source','hdmi','card')},
                       avc_active=t.unpack(AVC_ACTIVE,'B')[0], case=case)
            assert counts(t, s.encoder.queue) == ([0, 0], [])
            if case == 'held':
                assert row['avc_active'] == 1
                visited = []
                with code_hooks(t, {t.s.submit: lambda *_: visited.append(True)}):
                    t.run(t.s.event_a8, arg)
                assert not visited and not t.cpu.reg_read(R0)
                assert counts(t, s.encoder.queue) == ([0, 0], [])
                return dict(row, reached_submit=False)
            p.start()
            pitch = card['source_descriptor']['pitch'][0]
            gap = pitch * 1130
            fill = 0xa2 if case == 'tail' else 0xf1
            y = bytes([0x50 + int(case == 'prefix')]) + bytes([0x50])*(Y_SIZE-1)
            t.cpu.mem_write(SOURCE, source_bytes(y, pitch=pitch, fill=fill))
            t.cpu.mem_write(SOURCE+gap, source_bytes(CHROMA, 2, pitch=pitch, fill=fill))
            p.dev.targets = list(zip(pair, (Y_SIZE, C_SIZE)))
            _, packet = p.submit(1, p.tick)
            active, c = [bytes(t.cpu.mem_read(addr,size)) for addr,size in p.dev.targets]
            io = [op for op in p.dev.io if not (op[0]=='read' and 0xc0000000 <= op[1] < 0xc3000000)]
            assert fresh_output(io, pair, y, active, c, pitch=pitch, gap=gap)
            assert bool(packet) == (case != 'closed')
            queue = counts(t, s.encoder.queue)
            assert queue == (([0, 0], []) if case == "closed" else ([1, 0], [0]))
            return dict(row, queue=queue, observed=p.observed, reached_submit=True, submit=p.events[-1], ports=p.ports,
                        transfers=len(io), y=digest(active), c=digest(c))


class WidePlanes(Produced):
    producer_type = Marked
    gop = 15
    order = (3, 1, 2, 6, 4, 5)

    def start_source(self):
        self.t.cpu.mem_write(SOURCE + GAP, source_bytes(CHROMA, 2, pitch=PITCH))

    def source(self, n, base):
        assert base == SOURCE
        y = self.idr_y.get(n) or bytes([16 + (3 * n) % 220]) * Y_SIZE
        data = source_bytes(y, pitch=PITCH)
        self.t.cpu.mem_write(SOURCE, data)
        return y, digest(data)


class Wide(Scenario):
    def __init__(self, image):
        super().__init__('good')
        self.image = image

    def prepare(self, t, b):
        return prepare(t, b, self.image)

    def connect(self, s, m, b, v):
        self.planes = WidePlanes(s, m, b, v, self.case)
        return self.planes


def map_rate(image, build):
    # This mapper supplies its own property checkpoint; never overwrite the
    # joined CPU with that separate table. Check the lower OPEN against it.
    t = WaitTrace(image, BUILDS[build][1])
    initialise(t, REGISTRATION[build])
    result = map_avc_preset(t, build, 1, 4)
    assert result == dict(preset=(1, 2, 0), size=(1920, 1080), rate=(30000, 1001),
                          grouping=3, pictures=15)
    assert map_avc_preset(t, build, 1, 0)['rate'] == (120000, 1001)
    return result


def check_descriptors(descriptors, wide):
    source, hdmi, card = (descriptors[key] for key in ('source', 'hdmi', 'card'))
    for desc, pitch, fmt, tag in [
            (source, PITCH if wide else 2016, 2 if wide else 0, 1 if wide else 2),
            (hdmi, 2880 if wide else 1920, 2 if wide else 0, 1 if wide else 2),
            (card, 1920, 0, 2)]:
        assert desc['pitch'] == (pitch, pitch)
        assert (desc['format'], desc['tag']) == (fmt, tag)
        assert desc['active'] == ((2014, 1130) if desc is source else (1920, 1080))
    assert card['storage'] == (1920, 1088)
    assert card['planes'][1] - card['planes'][0] == 0x1ffe00
    assert len({addr for desc in descriptors.values() for addr in desc['planes']}) == 6


def check_movie(run, *, modeled_scene=False):
    records, inputs, info = run['results'], run['inputs'], run['file']
    assert len(records) == len(inputs) == info['decoded'] == info['ffprobe_packets'] == 15
    assert (info['timescale'], info['duration'], info['idr_count'], info['p_skip_count']) == (
        30000, 15015, 1, 14)
    assert all(r['fresh'] and r['transactions'] == 3240 and r['submit']['result'] == 1 for r in inputs)
    assert [r['generation'] for r in records] == [3] + [None] * 14
    assert not any(r['reads'] for r in records[1:])
    third = inputs[2]
    assert [read['address'] for read in records[0]['reads']] == [third['y'], third['c']]
    assert [read['sha256'] for read in records[0]['reads']] == [third['y_sha256'], third['c_sha256']]
    if modeled_scene:
        assert {r['y_sha256'] for r in inputs} == {
            'd1f1960e520e49f6b45875955df085be5c0385f8a6437a8136e6cb57b5b3feb0'}
        assert info['sha256'] == 'b099773aad71012974cb38693f62a0653f8c7bdad8aecc6b410f5a7431db2f83'
    else:
        assert len({r['y_sha256'] for r in inputs}) == 15
        assert info['sha256'] == '7ec1fb484ba994425ed741fa72146a6db01d53ded5c598a99a589efe12379e3b'


def run_cases(build, path, lib):
    image = load_master(path, build)
    mapping = map_rate(image, build)
    rows = {}
    for case in ('enabled', 'held', 'closed', 'neutral', 'eight', 'tail', 'prefix'):
        row = rows[case] = probe(image, build, case)
        check_descriptors(row['descriptors'], case != 'eight')
        assert row['avc_active'] == int(case != 'closed')
        if case != 'held':
            assert row['transfers'] == 3240 and row['submit']['result'] == int(case != 'closed')
    base = rows['enabled']
    for case in ('held', 'closed', 'tail', 'prefix'):
        assert rows[case]['output'] == base['output']
    for case in ('closed', 'tail', 'neutral', 'eight', 'prefix'):
        assert rows[case]['c'] == base['c']
        assert (rows[case]['y'] == base['y']) == (case != 'prefix')
    with TemporaryDirectory() as folder:
        stream = Wide(image)
        run = execute(image, build, lib, 'A', Path(folder)/'probe.MOV', producer=stream, fhd30=True)
        assert mapping['preset'] == run['setup']['preset']
        check_movie(run)
        p = stream.planes.r
        assert p.src['joined']['output'] == base['output']
        assert len(p.observed) == 15
        result = {k: run['file'][k] for k in ('bytes', 'sha256', 'timescale', 'duration', 'decoded',
                                              'decoded_sha256', 'elst', 'ctts', 'p_skip_count')}
        result.update(submits=p.observed, fields=p.samples, setup=run['setup'],
                      output=p.src['joined'], idr_reads=run['results'][0]['reads'])
    return dict(load_base=BASE, sha256=BUILDS[build][0], mapping_control=mapping,
                cases=rows, movie=result, upper_start='unknown', profile_pixels='unknown',
                physical_hdmi='unknown', packed_conversion='unknown')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not __debug__ or not (args.master_170 or args.master_162):
        parser.error('supply at least one pinned EG master and do not use -O')
    with library(MODEL / 'expeed6_h264.c') as lib:
        reports = {b: run_cases(b, path, lib)
                   for b, path in [('C1.70', args.master_170), ('C1.62', args.master_162)] if path}
    if args.json:
        print(json.dumps(reports, sort_keys=True))
    else:
        for b, report in reports.items():
            print(b, 'PASS: 30000/1001, 15 samples, IDR from submission 3,',
                  report['movie']['sha256'], 'upper START and profile pixels open')


if __name__ == '__main__':
    main()
