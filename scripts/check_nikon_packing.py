"""Trace native W8/HDMI row allocation and the live IIP input format; no pixel DMA."""

import argparse
from difflib import SequenceMatcher
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack
from types import SimpleNamespace

from analyze_frame_producer import ARG, BASE, BUILDS, CFG, OBJ, POOL, Trace
from avc_producer_config import descriptor
from avc_w8_owner import SITES as OWNER
from check_nikon_mipu import JoinedMipu, owned_pool
from check_nikon_wide import Marked
from compare_hdmi_card import SITES as VIDEO, construct_hdmi_descriptor
from movie_chroma_stock import SITES as IIP_SITES, control_word
from movie_iip_model import IIP
from trace_iip_completion import completion_fixture
from trace_mipu_wait import LR, PC, R0, R1, STACK, code_hooks, registers, word

# Stock W8 branch reading the dimensions record, immediately before LDRH.
W8_DIMENSIONS = {'C1.62': 0x103080ac, 'C1.70': 0x103088e4}
SIZES = ((2014, 1130), (2017, 1130), (2027, 1130), (2027, 1131))
HDMI_SIZES = (((1920, 1080), (1920, 1088)), ((1929, 1080), (1936, 1088)),
              ((1929, 1089), (1936, 1152)))
ALLOCATION = 0x580001ff


def align(value, alignment):
    return (value + alignment - 1) & -alignment


def w8_pitch(width, data_format):
    return align(width * 3 // 2 if data_format == 2 else width, 16)


def check_geometry(image, build, sizes=SIZES):
    """Change dimension inputs, not executable bytes or descriptor outputs."""
    trace = Trace(image, BUILDS[build][1])
    sites = VIDEO[build]
    result = {}
    for depth in (0, 1):
        tag, fmt = (1, 2) if depth == 0 else (2, 0)
        hdmi = []
        for (width, height), storage in HDMI_SIZES:
            dims, fields = construct_hdmi_descriptor(trace, sites, depth, 0, 0, ALLOCATION,
                                                      (width, height), (0, 1, 4))
            pitch = w8_pitch(storage[0], fmt)
            assert dims == (*storage, width, height)
            assert fields == dict(YCbCrFormat=tag, DataFormat=fmt, LineBytesY=pitch, LineBytesC=pitch,
                                  AddressY=align(ALLOCATION, 512), AddressC=align(ALLOCATION, 512) + 0x33b900,
                                  **{'AddressC-AddressY Offset': 0x33b900})
            hdmi.append(dict(active=(width, height), storage=dims[:2], pitch=pitch,
                             planes=(fields['AddressY'], fields['AddressC'])))

        w8 = []
        for index, (width, height) in enumerate(sizes):
            reads = []

            def dimensions(cpu, _pc, _size, _unused):
                table = cpu.reg_read(R0)
                assert BASE <= table < BASE + len(image) - 4
                assert trace.unpack(table, '2H') == SIZES[0]
                reads.append(table)
                if index:
                    trace.put(ARG + 0x180, '2H', width, height)
                    cpu.reg_write(R0, ARG + 0x180)

            # The preceding HDMI constructor has supplied depth, mode family
            # and flags. W8 takes its dimensions from ROM, not the HDMI rectangle.
            with code_hooks(trace, {W8_DIMENSIONS[build]: dimensions}):
                trace.run(sites.input_surface, OBJ, CFG, 0x1a)
            pitch = w8_pitch(width, fmt)
            base = align(ALLOCATION, 512)
            desc = descriptor(trace, OBJ)
            assert len(reads) == 1
            assert desc == dict(tag=tag, format=fmt, active=(width, height), storage=(width, height),
                                pitch=(pitch, pitch), crop=(4, 4), planes=(base, align(base + pitch * height, 16)))
            w8.append(dict(desc, dimension_record=reads[0], substituted_dimensions=bool(index)))
        result[str(depth)] = dict(w8=w8, hdmi=hdmi)
    return result


def start_mipu_command(upstream):
    """Take the original START packet through its stores; intentionally do not fire DMA."""
    t, reg = upstream.t, upstream.reg
    assert t.cpu.reg_read(PC) == reg.caller + 0x1f0
    t.advance(reg.caller + 0x1f0, reg.os_send, thumb=True)
    packet = registers(t.cpu, R1)[0]
    payload = t.unpack(packet, '7I')
    assert payload[2:] == (packet, upstream.m.image_event | 1, 0x42190803, 0, 0)
    lr = upstream.receive(upstream.task, STACK)
    t.advance(lr, upstream.go + 2, thumb=True)
    assert upstream.writes[-2:] == [(upstream.go - 12, 0x10, 1), (upstream.go, 8, 1)]
    return payload


class BeforeDma(Exception):
    """The per-frame ARM path has parked, and the IIP timer was not fired."""


def live_ports(image, build, mode):
    def configure(trace, version):
        return owned_pool(trace, version, image, mode)

    with completion_fixture(image, build, prepare_card=configure) as (trace, flags, card, *_):
        producer = Marked(SimpleNamespace(trace=trace, flags=flags, card=card), build,
                          SimpleNamespace(inputs=[0] * 64), 'enabled')
        sites, owner = IIP_SITES[build], card['owner']
        part = dict(w8=card['source_descriptor'], hdmi=card['hdmi_descriptor'], w1=card['card_descriptor'],
                    backing=trace.unpack(word(trace, owner.catalog + 4), '5I'),
                    spans=[entry['span'] for entry in owner.slots])
        seen_builders, seen_commits = {}, {}

        def observe_builder(cpu, _address, _width, _unused):
            source, window, lr = registers(cpu, R0, R1, LR)
            seen_builders[window] = (source, (lr & ~1) - 4, bytes(cpu.mem_read(source, 0x1c)))

        def observe_commit(cpu, _address, _width, _unused):
            node = bytes(cpu.mem_read(cpu.reg_read(R0), 16))
            channel, window = node[1], int.from_bytes(node[12:16], 'little')
            if channel in (8, 1):
                assert channel not in seen_commits
                seen_commits[channel] = window, node, bytes(cpu.mem_read(window, 0x40))

        with producer.attached(), code_hooks(trace, {sites.iip_builder: observe_builder,
                                                     sites.iip_pack: observe_commit}):
            for n in range(1, 5):
                producer.acquire(n)
            producer.batch()
            width, height = part['w8']['active']
            upstream = producer.upstream = JoinedMipu(producer, shape=(width, height, part['w8']['pitch'][0]))
            try:
                producer.start()
                start_packet = start_mipu_command(upstream)

                def stop_at_dma():
                    raise BeforeDma

                try:
                    producer.submit(1, stop_at_dma)
                except BeforeDma:
                    pass
                else:
                    raise AssertionError('missing stock IIP wait boundary')
                assert not producer.dev.io and not upstream.io and not upstream.lib.w8_generation()
            finally:
                producer.dev.lib.probe_peer(None)

        assert list(seen_commits) == [8, 1]
        windows = {}
        for channel, (window, node, raw_window) in seen_commits.items():
            dist = 0x400 + 0x40 * channel
            stores = [(pc, off, value) for pc, off, value in producer.mmio if dist <= off < dist + 52]
            assert [(pc, off) for pc, off, _ in stores] == [(sites.iip_store, dist + n * 4) for n in range(13)]
            assert (sites.iip_store + 10, 0x2c, channel) in producer.mmio
            words = tuple(value for _, _, value in stores)
            assert control_word(raw_window) == words[0]
            source, call, raw = seen_builders[window]
            tag, fmt, py, pc, _, _, width, height, _, _, y, c = unpack('<BB8H2x2I', raw)
            assert words[4:6] == (py, pc) and words[8] == (height << 16 | width)
            assert words[9:11] == (0, c - y) and words[2:4] == (0, 0)
            assert (words[0] >> 16) & 7 == fmt // 2 and (words[0] >> 8) & 15 == (2 if tag == 2 else 0)
            windows[channel] = dict(descriptor=source, window=window, builder_call=call, words=words,
                                    raw_descriptor=raw.hex(), raw_window=raw_window.hex(), raw_node=node.hex())

        copy_start, copy_stop = OWNER[build].iip_copy
        first_copy = producer.request['input'] + 0x18
        records = [descriptor(trace, first_copy + 0x68 * n) for n in range(4)]
        assert [d['planes'] for d in records] == [upstream.pairs[n % 2] for n in range(4)]
        assert [r['planes'] for r in upstream.copies] == [d['planes'] for d in records]
        assert windows[8]['descriptor'] == first_copy + 0x18
        assert windows[8]['words'][9:11] == (0, records[0]['planes'][1] - records[0]['planes'][0])
        assert windows[1]['descriptor'] != card['hdmi'] + 0x18
        assert windows[1]['words'][4:6] == part['w1']['pitch']
        handle, base, total, chunk, count = part['backing']
        assert (handle, count, total) == (0x1a0000, 2, count * chunk)
        assert part['spans'] == [(base, chunk), (base + chunk, chunk)]
        part.update(windows=windows, iip_copy=(copy_start, copy_stop), iip_copies=records,
                    iip_mailbox=producer.request['payload'][4], iip_start=producer.events[-1],
                    mipu_config=upstream.config_packet, mipu_start=start_packet, mipu_start_pc=upstream.go,
                    mipu_registers={off: (pc, value) for pc, off, value in upstream.writes
                                    if off in (0x400, 0x40c, 0x488, 0x498, 0x4c8)},
                    dma_executed=False)
        return part, upstream.writes


def verify_iip_words(prior, observed, changed, expected):
    """Require the entire register vector to match an isolated input change."""
    result = list(prior)
    if changed is not None:
        result[changed] = expected
    assert tuple(result) == observed, (tuple(result), observed)


def replay_iip_fields(image, build, live):
    """Replay the same original live builder and packer with one field changed."""
    trace = Trace(image, BUILDS[build][1])
    sites = IIP_SITES[build]
    source, node, window = ARG, ARG + 0x100, ARG + 0x200
    original = bytes.fromhex(live['raw_descriptor'])
    previous_window = bytes.fromhex(live['raw_window'])
    cases = (
        ('unchanged', None, None, None),
        ('format_zero', (1, 'B', 0), 0, 0x09000001),
        ('tag_two', (0, 'B', 2), 0, 0x09010201),
        ('pitch_y', (2, 'H', 3072), 4, 3072),
        ('pitch_c', (4, 'H', 3088), 5, 3088),
        ('width', (0x0a, 'H', 2000), 8, 1130 << 16 | 2000),
        ('crop_x_ignored', (0x0e, 'H', 18), None, None),
        # Contrast moving absolute C in the source with moving only the
        # normalized C offset in the live builder's independent input.
        ('absolute_c', (0x18, 'I', unpack('<I', original[24:28])[0]+512), None, None),
        ('window_gap', (0x14, 'I', live['words'][10]+512), 10, live['words'][10]+512),
    )
    rows = {}
    for name, substitute, changed, expected in cases:
        trace.cpu.mem_write(source, original)
        trace.cpu.mem_write(window, previous_window)
        for start, size in ((0, 0x10), (0x20, 4), (0x32, 6)):
            trace.cpu.mem_write(window + start, b'\xa5' * size)
        trace.cpu.mem_write(node, bytes.fromhex(live['raw_node']))
        trace.put(node + 12, 'I', window)
        # Only the builder's fields are under test. Other chain stages seeded
        # the remaining bytes, including normalized Y/C addresses and direction.
        if substitute:
            offset, fmt, value = substitute
            target = window if name == 'window_gap' else source
            trace.put(target + offset, fmt, value)
        trace.run(sites.iip_builder, source, window)
        trace.run(sites.iip_pack, node, stop=sites.iip_store + 0x0c)
        words = trace.unpack(IIP + 0x600, '13I')
        assert word(trace, IIP + 0x2c) == 8
        verify_iip_words(live['words'], words, changed, expected)
        rows[name] = dict(input=substitute, changed_word=changed, words=words,
                          origin='window' if name == 'window_gap' else 'descriptor')
    return rows


def inspect(image, build):
    assert sha256(image).hexdigest() == BUILDS[build][0], f'{build}: unrecognized master input'
    geometry = check_geometry(image, build)
    normal, normal_writes = live_ports(image, build, 6)
    wide, wide_writes = live_ports(image, build, 7)
    diff = SequenceMatcher(None, normal_writes, wide_writes, autojunk=False)
    mipu_changes = [dict(mode6=normal_writes[a:b], mode7=wide_writes[c:d])
                    for op, a, b, c, d in diff.get_opcodes() if op != 'equal']
    final_words = [{off: value for _, off, value in writes} for writes in (normal_writes, wide_writes)]
    separate_controls = (0x404, 0x408, 0x410, 0x42c, 0xe14)
    assert [tuple(words[off] for off in separate_controls) for words in final_words] == [
        (1, 1, 1, 3, 0), (2, 0, 0, 2, 1)]
    assert normal['backing'] == wide['backing'] and normal['spans'] == wide['spans']
    assert normal['windows'][1]['words'] == wide['windows'][1]['words']
    assert normal['windows'][8]['words'][0] == 0x09000201
    assert wide['windows'][8]['words'][0] == 0x09010001
    assert normal['mipu_registers'][0x4c8][1] == 2016 and wide['mipu_registers'][0x4c8][1] == 3024
    sites = IIP_SITES[build]
    pcs = dict(w8_constructor=VIDEO[build].input_surface, w8_dimension_load=W8_DIMENSIONS[build],
               hdmi_constructor=VIDEO[build].surface, iip_builder=sites.iip_builder,
               iip_packer=sites.iip_pack, iip_port_store=sites.iip_store, iip_commit=sites.iip_store + 10)
    controls = replay_iip_fields(image, build, wide['windows'][8])
    return dict(status='PASS', master_sha256=BUILDS[build][0], load_base=BASE, pcs=pcs,
                file_offsets={name: pc - BASE for name, pc in pcs.items()}, geometry=geometry,
                mode6=normal, mode7=wide, iip_controls=controls, mipu_mode_changes=mipu_changes,
                first_missing='Physical MIPU and live IIP DMA semantics after native START and port commit; '
                              'no packing, unpacking, byte order, or low-bit use was tested.')


# Geometry hypotheses, not a sensor mode list. Widths 1984..2047
# sample all residues mod 32 twice, including physically odd controls.
GATE_TARGETS = ((1920, 1280), (3008, 2000), (6048, 4024))


def stride_models(width):
    # Minimal footprints for complete width in ONE row, not all Y+C data.
    return {
        'byte': align(width, 16),
        'tight_10': align((width * 10 + 7) // 8, 16),
        'three_in_word': align((width + 2) // 3 * 4, 16),
        'tight_12': align((width * 12 + 7) // 8, 16),
        'two_in_three': align((width + 1) // 2 * 3, 16),
        'separate_8_plus_4_aligned': align(width, 16) + align((width + 1) // 2, 16),
        'word': align(width * 2, 16),
    }


def gate_budget(width, height, pitch, span):
    from fractions import Fraction
    if width <= 0 or height <= 0 or width % 2 or height % 2:
        raise ValueError('even Bayer/420 target dimensions required')
    sizes = {str(b): ((width*b+7)//8)*height for b in (10, 12)}
    # Both are possible *footprint* models; format tags do not establish rows.
    planes = {'420': pitch*(height + height//2), '422': pitch*height*2}
    ratio = Fraction(width, height)
    return dict(target=[width, height], square_pixel_dar=str(ratio),
                sar_for_exact_3_2=str(Fraction(3, 2)/ratio),
                raw_minimum_bytes=sizes, raw12_pair_bytes=sizes['12']*2,
                raw12_four_slots_bytes=sizes['12']*4,
                raw12_bytes_per_second={str(fps): sizes['12']*fps for fps in (25, 30, 60)},
                raw12_mb_s_at_25=sizes['12']*25/1e6,
                wide_plane_bytes=planes, w8_single_slot_bytes=span,
                hypothetical_spare={k: span-size for k, size in planes.items()},
                sensor_window=None, binning=None, crop=None, preview=None, codec=None)


def gate_probe(image, build, base):
    sizes = SIZES[:1] + tuple((w, 1130) for w in range(1984, 2048)) + GATE_TARGETS
    measurements = check_geometry(image, build, sizes)
    rows = measurements['0']['w8']
    sweep = rows[1:65]
    models = {}
    for key in stride_models(1):
        observations = []
        for row in sweep:
            width = row['active'][0]
            pitch = row['pitch'][0]
            predicted = stride_models(width)[key]
            observations.append((width, predicted, pitch))
        models[key] = {parity: dict(
            match=sum(p == actual for w, p, actual in observations if w%2 == odd),
            exceeds=sum(p > actual for w, p, actual in observations if w%2 == odd),
            first_mismatch=next((x for x in observations if x[0]%2 == odd and x[1] != x[2]), None))
            for odd, parity in enumerate(('even', 'odd'))}
    span, = {s for _, s in base['mode7']['spans']}
    estimates = []
    for row in rows[-3:]:
        width, height = row['active']
        pitch = row['pitch'][0]
        estimates.append(dict(gate_budget(width, height, pitch, span), pitch=pitch,
                              c_offset=row['planes'][1]-row['planes'][0]))
    assert models['tight_12']['even']['match'] == 32
    assert models['word']['even']['exceeds'] == 32
    assert all(estimate['hypothetical_spare']['422'] > 0 for estimate in estimates[:2])
    assert estimates[2]['c_offset'] > span
    return dict(input='substituted W8 dimensions, no pixel transfer or allocation',
                native=measurements, stride_predictions=models, estimates=estimates)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--gate', action='store_true', help='include isolated width sweep and gate budgets')
    args = parser.parse_args()
    if not (args.master_170 or args.master_162):
        parser.error('supply at least one pinned stock EG master')
    if not __debug__:
        parser.error('do not run with -O')
    images = {}
    for build, path in (('C1.70', args.master_170), ('C1.62', args.master_162)):
        if path is not None:
            try:
                image = path.read_bytes()
            except OSError as error:
                parser.error(str(error))
            if sha256(image).hexdigest() != BUILDS[build][0]:
                parser.error(f'{build}: unsupported master image')
            images[build] = image
    reports = {build: inspect(image, build) for build, image in images.items()}
    if args.gate:
        for build, image in images.items():
            reports[build]['gate'] = gate_probe(image, build, reports[build])
    if args.json:
        print(json.dumps(reports, sort_keys=True))
    else:
        for build in reports:
            print(f'{build}: PASS native W8/HDMI allocation and IIP format/pitch controls; no DMA or pixel claim')


if __name__ == '__main__':
    main()
