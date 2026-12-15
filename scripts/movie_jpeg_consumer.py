"""Verify the stock movie STOP report and its four Nikon metadata-box consumers."""

from dataclasses import asdict, dataclass
from hashlib import sha256
from struct import pack, unpack_from

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

from analyze_frame_producer import BASE, BUILDS, RAM, STACK, STOP, Trace
from trace_card_avc import source_probe
from trace_mipu_registration import resume
from trace_mipu_wait import LR, R0, SP, ensure_page


@dataclass(frozen=True)
class ConsumerSites:
    callback: int
    result_test: int
    report_thunk: int
    report_submit: int
    report_ram: int
    upper40_call: int
    report_consumer: int
    pack: int
    scratch_get: int
    scratch_table: int
    scratch_init: int
    scratch_release: int
    context_seed: int
    context_open: int
    context_word: int
    context_ram: int
    pack_locked: int
    compose: int
    ncdt: int
    boxes: tuple
    pack_output_word: int
    ncdb_fields: int
    reader: int
    read_index: int
    parse: int
    metadata_init: int
    decode_tags: int
    cache: int
    select: int
    read: int
    read_request: int
    media_read: int
    ptp_operations: tuple
    publish: int
    movie_copy: int
    writer_copy: int
    writer4: int
    fs_request: int
    fs_handler: int
    fs_close: int
    udta: int
    finalize: int

    @property
    def scratch5(self):
        return self.scratch_table + 5 * 0x14


SITES = {
    'C1.62': ConsumerSites(
        callback=0x103CE32A, result_test=0x10326686, report_thunk=0x10665B6C,
        report_submit=0x1045AAC6, report_ram=0xC2971F7C, upper40_call=0x10459D20,
        report_consumer=0x1045B48C, pack=0x1045B6C0, scratch_get=0x104764E6,
        scratch_table=0xC2972110, scratch_init=0x10476376, scratch_release=0x1047647C,
        context_seed=0x1045AAB0, context_open=0x10459840, context_word=0xC296BABC,
        context_ram=0xC296EAE0, pack_locked=0x1055CF7A, compose=0x104AEB72, ncdt=0x104AEAAE,
        boxes=(0x104AEDAC, 0x104AED4E, 0x104AECDA, 0x104AEC66),
        pack_output_word=0xC18885D4, ncdb_fields=0xC28F683C,
        reader=0xC18885BC, read_index=0xC28DD28C, parse=0x104AD896,
        metadata_init=0x104F256A, decode_tags=0x104AD80E, cache=0x104AD73C,
        select=0x104AD61C, read=0x104ADD66, read_request=0x104ADE24, media_read=0x1055CA92,
        ptp_operations=((0x100A, 0x119D953C, 0x104B0678),
                        (0x90C4, 0x119D96E0, 0x104B0730),
                        (0x920F, 0x119D992C, 0x104B0924)),
        publish=0x10491BFE,
        movie_copy=0x1048857C, writer_copy=0x104A795E, writer4=0x104A7CC4,
        fs_request=0x104DEF7E, fs_handler=0x104DE850, fs_close=0x104DDDA4,
        udta=0x1051FD84, finalize=0x10538A00,
    ),
    'C1.70': ConsumerSites(
        callback=0x103CF15A, result_test=0x10326FFA, report_thunk=0x10662E58,
        report_submit=0x1045B99A, report_ram=0xC2974C3C, upper40_call=0x1045ABF4,
        report_consumer=0x1045C360, pack=0x1045C594, scratch_get=0x104773BA,
        scratch_table=0xC2974DD0, scratch_init=0x1047724A, scratch_release=0x10477350,
        context_seed=0x1045B984, context_open=0x1045A714, context_word=0xC296E77C,
        context_ram=0xC29717A0, pack_locked=0x10560F86, compose=0x104B236E, ncdt=0x104B22AA,
        boxes=(0x104B25A8, 0x104B254A, 0x104B24D6, 0x104B2462),
        pack_output_word=0xC1888A54, ncdb_fields=0xC28F94FC,
        reader=0xC1888A3C, read_index=0xC28DFF4C, parse=0x104B1092,
        metadata_init=0x104F5EC6, decode_tags=0x104B100A, cache=0x104B0F38,
        select=0x104B0E18, read=0x104B1562, read_request=0x104B1620, media_read=0x10560A9E,
        ptp_operations=((0x100A, 0x119F1E8C, 0x104B413C),
                        (0x90C4, 0x119F2030, 0x104B41F4),
                        (0x920F, 0x119F227C, 0x104B43E8)),
        publish=0x10492ACE,
        movie_copy=0x1048944C, writer_copy=0x104A882E, writer4=0x104A8B94,
        fs_request=0x104E286E, fs_handler=0x104E2140, fs_close=0x104E1694,
        udta=0x105236E0, finalize=0x1053C4BC,
    ),
}

# NCDT order, not encode request order. The offsets denote fields of the
# in-memory tag context (NCTG on disk), not JPEG SOF parsing or NCDB offsets.
BOXES = ((3, 'NCTH', 0x18, None), (0, 'NCVW', 0x28, None),
         (1, 'NCM1', 0x38, 0xB6), (2, 'NCM2', 0x48, 0xBA))
SHAPES = ((160, 120), (3840, 2160), (640, 360), (1920, 1080))
READER_CAPS = (0x10000, 0x300000, 0x12800, 0xA5000)
READ_REQUESTS = (2, 1, 4, 5)
ROLES = ('fixed thumbnail', 'primary still preview', 'large thumbnail', 'Full HD still preview')


class ConsumerProbe(Trace):
    def memory_helper(self, cpu, address, size, unused):
        # Execute the original copy/clear instructions, including ARM-state
        # memcpy entries. No host memory-copy replacement in these probes.
        pass


def static_contract(data, sites):
    decode = Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm

    def instruction(address):
        return next(decode(data[address - BASE:address - BASE + 4], address, count=1))

    def branch(pc, mnemonic, target):
        actual = instruction(pc)
        assert (actual.mnemonic, int(actual.op_str.removeprefix('#'), 0)) == (mnemonic, target)

    assert instruction(sites.callback).op_str == 'r2'
    assert instruction(sites.callback).mnemonic == 'bx'
    result = instruction(sites.result_test)
    assert result.mnemonic == 'cbz' and result.op_str.startswith('r2, ')
    assert [instruction(sites.result_test + offset).op_str for offset in (0xA, 0x14, 0x1E, 0x28)] == [
        'r1, [r0, #8]', 'r1, [r0, #0x20]', 'r1, [r0, #0x10]', 'r0, [r0, #0x18]',
    ]
    branch(sites.result_test + 0x34, 'bl', sites.report_thunk)
    branch(sites.report_thunk, 'b.w', sites.report_submit)
    branch(sites.upper40_call, 'bl', sites.report_consumer)
    branch(sites.report_consumer + 0x4C, 'bl', sites.pack)
    branch(sites.pack + 0x2A, 'bl', sites.scratch_get)
    branch(sites.pack + 0x62, 'bl', sites.pack_locked)
    branch(sites.pack_locked + 0x10, 'bl', sites.compose)
    branch(sites.compose + 0x40, 'bl', sites.ncdt)
    branch(sites.report_consumer + 0x66, 'bl', sites.publish)
    assert instruction(sites.context_seed).op_str == 'r1, [r0]'
    assert instruction(sites.context_open).op_str == 'r8, [r4, #4]'
    for pc, offset in zip(sites.boxes, (0x66, 0x76, 0x86, 0x96)):
        branch(sites.ncdt + offset, 'bl', pc)
    assert instruction(sites.fs_request + 0x6A).op_str == 'r1, #0x20'
    assert instruction(sites.fs_handler + 0x202).op_str == 'r0, r6, #0x1a'
    branch(sites.fs_handler + 0x22C, 'bl', sites.fs_close)
    branch(sites.fs_close + 0x70, 'bl', sites.udta)
    branch(sites.fs_close + 0xBE, 'bl', sites.finalize)
    branch(sites.read_request + 0x90, 'bl', sites.read)
    for code, table, entry in sites.ptp_operations:
        assert unpack_from('<I', data, table - BASE) == (code,)
        assert unpack_from('<I', data, table - BASE + 0x14) == (entry | 1,)
    for (_, _, entry), offset, request in zip(sites.ptp_operations[1:], (0x7A, 0x48), (4, 5)):
        assert instruction(entry + offset - 2).op_str == f'r0, #{request}'
        branch(entry + offset, 'bl', sites.media_read)
    return {
        'work_view_pointer_offsets': [0x20, 0x08, 0x10, 0x18],
        'view_pointer_and_length_offsets': [8, 12],
        'pack_fields': {'destination': 0x4, 'capacity': 0x8, 'metadata_ref': 0xC},
        'context_metadata_offset': 0x2134,
        'temporary_metadata_pointer_offset': 0x330C,
        'storage_route': {
            'fs_post': sites.fs_request + 0x72, 'flag': 0x20,
            'fs_flag_test': sites.fs_handler + 0x202, 'close_call': sites.fs_handler + 0x22C,
            'udta_call': sites.fs_close + 0x70, 'finalize_call': sites.fs_close + 0xBE,
        },
        'type_31': {
            'open_allocator_call': sites.scratch_init + 0x98,
            'required_capacity': 0x599008,
            'active_store': sites.scratch_init + 0xB6,
            'pointer_capacity_store': sites.scratch_init + 0xD0,
            'active_read': sites.scratch_get + 0x0E,
            'absent_branch': sites.scratch_get + 0x12,
            'release_call': sites.scratch_release + 0x1A,
            'nc_metadata_capacity': 0x500000,
        },
        'skips_if': 'upper report index >= movie count, index >= 10, or scratch slot 5 absent',
    }


def atom(kind, body):
    return pack('>I', len(body) + 8) + kind + body


def probe_udta(trace, sites, context, payload, length):
    """Run the native capacity gate and udta initializer without calling I/O."""
    cpu = trace.cpu
    cpu.mem_write(context, bytes(0x500))
    trace.run(sites.udta, context, payload, length)
    assert cpu.reg_read(R0) == 1
    assert bytes(cpu.mem_read(context + 0x408, 12)) == bytes(12)
    assert trace.unpack(context + 0x460, 'I') == (0,)

    capacity = (length + 0x1007) & ~0xFFF
    trace.put(context + 0x418, 'Q', capacity)
    trace.put(context + 0x4B8, 'Q', capacity)
    trace.run(sites.udta, context, payload, length)
    assert cpu.reg_read(R0) == 0
    header = bytes(cpu.mem_read(context + 0x408, 8))
    assert header == pack('>I4s', length + 8, b'udta')
    assert trace.unpack(context + 0x410, 'I') == (payload,)
    assert trace.unpack(context + 0x460, 'I') == (1,)
    return header


def probe_consumers(data, build, sites):
    """Round-trip distinguishable marker bytes through native box writers and file reader.

    The private NCDB/NCTG fixture only supplies shape and structure. The probe
    does not feed a JPEG decoder, reproduce kernel scheduling, or close a file.
    """
    trace = ConsumerProbe(data, BUILDS[build][1])
    cpu = trace.cpu
    args, report, inp, out, cursor, selection, context = (
        RAM + offset for offset in (0x7000, 0x7180, 0x7200, 0x7400, 0x7700, 0x8000, 0x2000))
    cached = sites.read_index - 0x28
    for addr in (sites.pack_output_word, sites.ncdb_fields, cached, sites.reader,
                 sites.report_ram, sites.scratch5):
        ensure_page(trace, addr)
    trace.run(sites.scratch_get, 5, selection, selection + 4)
    assert cpu.reg_read(R0) == 0 and trace.unpack(selection, '2I') == (0, 0)

    payloads = [b'\xff\xd8' + bytes([0x50 + view]) * (15 + view) + b'\xff\xd9'
                for view, *_ in BOXES]
    pointers = [inp + i * 0x20 for i in range(len(BOXES))]
    for address, payload in zip(pointers, payloads):
        cpu.mem_write(address, payload)

    pairs = [value for address, payload in zip(pointers, payloads)
             for value in (address, len(payload))]
    trace.put(report, '9I', 19, *pairs)
    trace.run(sites.report_thunk, report, stop=sites.report_submit + 0x18)
    assert trace.unpack(sites.report_ram, '9I') == (19, *pairs)
    trace.run(sites.report_consumer, stop=sites.report_consumer + 0x18)
    assert trace.unpack(cpu.reg_read(SP) + 0x10, '9I') == (19, *pairs)

    for i, (_, _, offset, _) in enumerate(BOXES):
        trace.put(args + offset, '2I', *pairs[2 * i:2 * i + 2])
    trace.put(sites.pack_output_word, 'I', out)
    file_token = 1  # Same cached object; do not enter the file-open service.
    trace.put(sites.reader + 0x10, '2I', out, sites.ncdb_fields)
    trace.put(cached, '5I', *(RAM + 0x7800 + i * 0x40 for i in range(5)))

    sizes = [size for shape in SHAPES[1:] for size in shape]
    results = {}
    for name in ('all_dimensions', 'missing_secondary_widths'):
        negative = name == 'missing_secondary_widths'
        fields = sizes if not negative else (sizes[0], sizes[1], 0, sizes[3], 0, sizes[5])
        trace.put(sites.ncdb_fields + 0xB2, '6H', *fields)
        trace.put(cursor, 'I', 0)
        trace.put(cached + 0x14, '5I', *(0,) * 5)
        box_lengths = {}
        marker_boxes = []
        for pc, (_, kind, _, dimensions), payload in zip(sites.boxes, BOXES, payloads):
            begin = trace.unpack(cursor, 'I')[0]
            trace.run(pc, args, cursor)
            end = trace.unpack(cursor, 'I')[0]
            body = b'' if negative and dimensions is not None else payload
            expected = atom(kind.encode('ascii'), body)
            actual = bytes(cpu.mem_read(out + begin, end - begin))
            assert actual == expected
            marker_boxes.append(actual)
            box_lengths[kind] = len(body)

        children = (atom(b'NCHD', b'Nikon\0\x02\0\0\0') + atom(b'NCDB', atom(b'free', b''))
                    + b''.join(marker_boxes) + atom(b'NCTG', atom(b'free', b'')))
        ncdt = atom(b'NCDT', children)
        container = atom(b'udta', ncdt)
        cpu.mem_write(out, container)
        trace.run(sites.parse)
        assert cpu.reg_read(R0) == 1
        parsed = trace.unpack(sites.read_index + 0x10, '8I')
        for offset, length, box in zip(parsed[::2], parsed[1::2], marker_boxes):
            assert container[offset - 8:offset + length] == box
        trace.run(sites.cache)

        selections = []
        expected_indices = (0, 1, None, None) if negative else (0, 1, 2, 3)
        for index, (request, expected) in enumerate(zip(READ_REQUESTS, expected_indices)):
            trace.run(sites.select, index, selection, selection + 4, selection + 8)
            selected = trace.unpack(selection, 'H2xH2xB')
            assert cpu.reg_read(R0) == int(expected is not None), (name, index, selected)
            assert selected == ((0, 0, 0) if expected is None else (*SHAPES[expected], expected))
            trace.put(sites.reader + 4, 'I', file_token)
            trace.put(selection, '6I', file_token, selection + 0x40, 0x200, 0, 0, 0)
            trace.run(sites.read_request, request, selection)
            length, width, height = trace.unpack(selection + 0xC, '3I')
            assert cpu.reg_read(R0) == int(expected is not None)
            if expected is None:
                assert (length, width, height) == (0, 0, 0)
                selections.append(None)
            else:
                payload = payloads[expected]
                assert (length, width, height) == (len(payload), *SHAPES[expected])
                assert bytes(cpu.mem_read(selection + 0x40, length)) == payload
                selections.append(dict(box=BOXES[expected][1], dimensions=[width, height], bytes=length))

        assert probe_udta(trace, sites, context, out + 8, len(ncdt)) == container[:8]
        results[name] = dict(box_payload_lengths=box_lengths, selections=selections,
                             logical_udta_size=len(container), ncdt_sha256=sha256(ncdt).hexdigest())

    bad_name = container.replace(b'NCVW', b'XXXX', 1)
    cpu.mem_write(out, bad_name)
    trace.put(sites.read_index, '18I', *(0,) * 18)
    trace.run(sites.parse)
    assert cpu.reg_read(R0) == 0
    results['renamed_ncvw_rejected'] = True
    return results


def checked_master(data, build):
    digest = sha256(data).hexdigest()
    if digest != BUILDS[build][0]:
        raise ValueError(f'{build}: unsupported master')
    return digest


def audit(data, build):
    """Return JSON-compatible static evidence and bounded native controls."""
    digest = checked_master(data, build)
    sites = SITES[build]
    return dict(status='PASS', build=build, master_sha256=digest, load_base=BASE,
                sites=asdict(sites), stock=static_contract(data, sites),
                views=[dict(view=view, box=kind, pack_offset=offset, dimension_fields=dimensions,
                            selector=index, dimensions=list(SHAPES[index]),
                            reader_limit=READER_CAPS[index], read_request=READ_REQUESTS[index],
                            role=ROLES[index])
                       for index, (view, kind, offset, dimensions) in enumerate(BOXES)],
                isolated_controls=probe_consumers(data, build, sites),
                limits=['Native calls with marker spans, RAM and dimension fixtures; no JPEG decode.',
                        'Stock NCDT/udta path is not a continuous STOP or a finalized MOV.'])


def probe_ncdt(data, build, ncdt):
    """Run the stock udta gate, parser, NCTG decoder and view selectors on one NCDT."""
    checked_master(data, build)
    if not 8 <= len(ncdt) <= 0x500000 or unpack_from('>I4s', ncdt) != (len(ncdt), b'NCDT'):
        raise ValueError('expected one bounded NCDT atom')
    sites = SITES[build]
    trace = ConsumerProbe(data, BUILDS[build][1])
    cpu = trace.cpu

    # File-parser callbacks are initialised data, not arbitrary zero RAM.
    # Only the first master-declared copy supplies this table; no file API.
    source, dest, length, routine = trace.unpack(0x10034000, '4I')
    assert routine == 0x1002006C and dest <= sites.reader < dest + length
    cpu.mem_map(dest, (length + 0xFFF) & ~0xFFF)
    cpu.mem_write(dest, data[source - BASE:source - BASE + length])

    out, context, selection = 0x50000000, RAM + 0x2000, RAM + 0x6000
    cpu.mem_map(out, (len(ncdt) + 0x1007) & ~0xFFF)
    cpu.mem_write(out + 8, ncdt)
    header = probe_udta(trace, sites, context, out + 8, len(ncdt))
    cpu.mem_write(out, header)

    ensure_page(trace, sites.read_index)
    trace.put(sites.reader + 0x10, '2I', out, 0)
    trace.run(sites.parse)
    assert cpu.reg_read(R0) == 1
    tag_offset, tag_length = trace.unpack(sites.read_index + 8, '2I')
    assert tag_length and bytes(cpu.mem_read(out + tag_offset - 4, 4)) == b'NCTG'
    with source_probe(trace):
        trace.run(sites.metadata_init)
        cpu.reg_write(SP, STACK)
        cpu.reg_write(LR, STOP | 1)
        resume(trace, sites.decode_tags, STOP, count=200_000)
    assert trace.unpack(sites.reader + 0x14, 'I') == (sites.ncdb_fields,)
    declared = trace.unpack(sites.ncdb_fields + 0xB2, '6H')

    result = []
    for index, (view, kind, _, _) in enumerate(BOXES):
        offset, length = trace.unpack(sites.read_index + 0x10 + 8 * index, '2I')
        assert 8 <= offset <= offset + length <= len(ncdt) + 8
        assert unpack_from('>I4s', ncdt, offset - 16) == (length + 8, kind.encode('ascii'))
        trace.run(sites.select, index, selection, selection + 4, selection + 8)
        width, height, selected = trace.unpack(selection, 'H2xH2xB')
        accepted = cpu.reg_read(R0) == 1
        body = ncdt[offset - 8:offset - 8 + length]
        result.append(dict(view=view, box=kind, ncdt_payload_offset=offset - 8,
                           bytes=length, sha256=sha256(body).hexdigest(), accepted=accepted,
                           selected_index=selected if accepted else None,
                           selected_box=BOXES[selected][1] if accepted else None,
                           dimensions=[width, height] if accepted else None))
    return dict(ncdt_bytes=len(ncdt), ncdt_sha256=sha256(ncdt).hexdigest(),
                udta_header=header.hex(), udta_without_capacity_return=1,
                udta_with_capacity_return=0, tag_dimensions=list(declared), views=result,
                limits='Guest RAM admission and selectors only; no file write, playback DMA or decode.')
