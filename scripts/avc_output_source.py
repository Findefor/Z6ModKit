"""Supply a modeled AVC codec result and trace its stock group publication."""

from hashlib import sha256
from typing import NamedTuple

from trace_avc_service import CONTROLLER, TIMER_STACK
from trace_card_wait import enter, select_task
from trace_iip_completion import wait_state
from trace_mipu_wait import (
    R0, R1, R2, SET, STOP, code_hooks, ensure_page, registers, return_from_service, word,
)


class OutputSites(NamedTuple):
    allocate: int
    callback: int
    release: int
    drain: int
    stage_copy: int
    format_group: int
    debit: int
    publish: int
    receiver: int
    codec_config: int
    result_ring: int


SITES = {
    'C1.62': OutputSites(0x104bb61c, 0x104a3d74, 0x104bb634, 0x104a39d8, 0x104a3a6e,
                         0x104a369a, 0x104a358e, 0x104a3ab0, 0x10487c0a,
                         0xc1d3f1cc, 0xc1d3f4d0),
    'C1.70': OutputSites(0x104bf0d8, 0x104a4c44, 0x104bf0f0, 0x104a48a8, 0x104a493e,
                         0x104a456a, 0x104a445e, 0x104a4980, 0x10488ada,
                         0xc1d41c4c, 0xc1d41f50),
}
START_CODE = b'\x00\x00\x00\x01'
RESULT_SIZE = 0xc4
BUNDLE_SIZE = 0x3f0
RETIRE_NOTICE, OUTPUT_NOTICE = 0x420c0002, 0x420c0003


def _nal_records(payload, address):
    prefix, *units = payload.split(START_CODE)
    if prefix or not units or any(not unit for unit in units):
        raise ValueError('expected Annex B with four-byte start codes')
    types = tuple(unit[0] & 31 for unit in units)
    if (len(units[0]) != 2 or types[:-1] not in ((9,), (9, 7, 8))
            or types[-1] not in (1, 5)):
        raise ValueError('expected six-byte AUD, optional SPS/PPS, and one picture NAL')
    records = []
    for kind, unit in zip(types, units):
        length = len(START_CODE) + len(unit)
        records.append((kind, length, address))
        address += length
    return records


def _map_span(trace, address, length):
    for page in range(address & ~0xfff, address + length, 0x1000):
        ensure_page(trace, page)


def publish_output(service, build, *, payloads, case):
    """Deliver a group of type-4 codec callbacks, or withhold them.

    The supplied bytes and NAL descriptors stand in for codec output. The
    original allocator, record release, worker, formatter, and registered
    output receiver execute normally. This does not start or model an encoder.
    Leave the outer task ready for its caller to run, without draining lane 0.
    """
    if case not in ('main', 'empty', 'below', 'reject'):
        raise ValueError(f'unknown AVC output case: {case}')
    trace, flags = service.trace, service.flags
    cpu, sites = trace.cpu, SITES[build]
    ring = sites.result_ring
    stream = ring - 0x30
    stage = ring + 0x89d8
    bundle = stage + 0x2df4
    inner, outer = service.loops[1], service.loops[0]
    group_limit, = trace.unpack(sites.codec_config + 4, 'H')
    assert group_limit == 15, (build, group_limit)
    controller, = trace.unpack(CONTROLLER, 'B')
    assert controller in (2, 4, 5), (build, controller)
    assert word(trace, CONTROLLER + 0x30) == sites.callback | 1
    assert word(trace, CONTROLLER + 8) == sites.receiver | 1
    assert wait_state(trace, flags, service.waits[1])['state'] == 2

    _map_span(trace, stage, bundle + BUNDLE_SIZE - stage)
    _map_span(trace, ring, (group_limit + 1) * RESULT_SIZE + 8)
    base, capacity = trace.unpack(stream, '2I')
    address = base + 0x1000
    assert len(payloads) == group_limit
    stride = (max(map(len, payloads)) + 0xfff) & ~0xfff
    assert capacity >= 0x1000 + group_limit * stride
    offered = {'empty': 0, 'below': group_limit - 1}.get(case, group_limit)
    group = [(address + i * stride, unit) for i, unit in enumerate(payloads[:offered])]
    records = [_nal_records(data, start) for start, data in group]
    if case == 'reject':
        # Keep the identical bytes; change only the first picture type
        # reported to the formatter, which accepts only 1 or 5.
        _, size, start = records[0][-1]
        records[0][-1] = (0, size, start)
    state_address = stream + 0x14
    latch_address = service.encoder.queue + 0x198
    before = dict(cursors=trace.unpack(ring, '2I'), staged=word(trace, bundle - 4),
                  debit=word(trace, state_address), latch=word(trace, latch_address))
    assert before['cursors'] == (0, 0) and before['staged'] == before['latch'] == 0
    start = len(flags.calls)
    visits, notices, publications, receiver_rows, debit_args = [], [], [], [], []
    sources, source_records = [], []
    copies = 0

    def check_staged_records():
        assert [bytes(cpu.mem_read(stage + i * RESULT_SIZE, RESULT_SIZE))
                for i in range(offered)] == source_records

    def observe(cpu, pc, width, unused):
        nonlocal copies
        r0, r1, r2 = registers(cpu, R0, R1, R2)
        visits.append(pc)
        if pc == sites.release:
            assert r0 == sources[-1]
        elif pc == sites.stage_copy:
            assert (r0, r1, r2) == (stage + copies * RESULT_SIZE, ring + 8 + (copies + 1) * RESULT_SIZE, RESULT_SIZE)
            assert bytes(cpu.mem_read(r1, RESULT_SIZE)) == source_records[copies]
            copies += 1
        elif pc == sites.format_group:
            check_staged_records()
        elif pc == sites.debit:
            debit_args.append((r0, r1, r2))
        elif pc == sites.publish:
            assert (r0, r1, r2) == (OUTPUT_NOTICE, bundle, sites.receiver | 1)
            assert word(trace, bundle - 4) == group_limit
            assert all(bytes(cpu.mem_read(sample_at, len(data))) == data for sample_at, data in group)
            assert word(trace, state_address) == before['debit'] + word(trace, bundle + 4)
            publications.append(bytes(cpu.mem_read(bundle, BUNDLE_SIZE)))
        elif pc == sites.receiver:
            notices.append((r0, r1))
            if r0 == OUTPUT_NOTICE:
                receiver_rows.append(bytes(cpu.mem_read(r1, BUNDLE_SIZE)))

    snapshot = cpu.context_save()
    current = word(trace, service.wait.current)
    markers = (sites.callback, sites.release, sites.drain, sites.stage_copy, sites.format_group,
               sites.debit, sites.publish, sites.receiver)
    with code_hooks(trace, {**dict.fromkeys(markers, observe),
                            **dict.fromkeys(service.encoder.ring_locks, return_from_service)}):
        try:
            if offered:
                argument = TIMER_STACK - 8
                wrapper = word(trace, CONTROLLER + 0x34)
                assert wrapper and word(trace, wrapper + 4) == sites.callback | 1
                for i, ((sample_at, data), items) in enumerate(zip(group, records), 1):
                    _map_span(trace, sample_at, len(data))
                    cpu.mem_write(sample_at, data)
                    trace.run(sites.allocate, len(items))
                    source = cpu.reg_read(R0)
                    assert source and word(trace, source) == len(items)
                    assert trace.unpack(source - 4, 'B') == (1,)
                    sources.append(source)
                    for j, record in enumerate(items):
                        trace.put(source + 4 + j * 12, '3I', *record)
                    source_records.append(bytes(cpu.mem_read(source, RESULT_SIZE)))
                    trace.put(argument, '2I', 4, source)
                    enter(trace, sites.callback, STOP, argument, (wrapper, argument))
                    assert trace.unpack(ring, '2I') == (i, i - 1)
                    assert trace.unpack(source - 4, 'B') == (0,)
                    assert not any(cpu.mem_read(source + 4, len(items) * 12))
                    assert wait_state(trace, flags, service.waits[1])['state'] == 1
                    assert service.resume_to_park(1) == (inner[1], inner[2], 0x21)
        finally:
            cpu.context_restore(snapshot)
            select_task(trace, service.wait, current)

    after = dict(cursors=trace.unpack(ring, '2I'), staged=word(trace, bundle - 4),
                 debit=word(trace, state_address), latch=word(trace, latch_address))
    posts = [(args[0], args[1]) for _, action, args, _ in flags.calls[start:] if action == SET]
    output = dict(case=case, controller=controller, group_limit=group_limit, offered=offered,
                  callback=sites.callback, callback_type=4, result_ring=ring, stage=stage,
                  source=sources[0] if sources else None, source_releases=visits.count(sites.release),
                  source_objects=sorted(set(sources)), source_pool_flag='1 -> 0' if sources else None,
                  raw_limit=word(trace, stream + 0x10), stream_base=base, stream_size=capacity,
                  stage_copy=sites.stage_copy, formatter=sites.format_group, release=sites.release,
                  allocate=sites.allocate, drain=sites.drain, group_field=sites.codec_config + 4,
                  records_sha256=sha256(b''.join(source_records)).hexdigest() if sources else None,
                  primary_records=records[0] if sources else [], payload_bytes=len(payloads[0]) if sources else 0,
                  payload_address=address if sources else None, payload_sha256=sha256(payloads[0]).hexdigest() if sources else None,
                  input_stride=stride, input_total_bytes=sum(len(data) for _, data in group),
                  sender=sites.publish, receiver=sites.receiver, bundle_address=bundle,
                  retire_notices=sum(tag == RETIRE_NOTICE for tag, _ in notices),
                  output_notices=len(receiver_rows), before=before, after=after)
    if case == 'empty':
        assert not any((visits, notices, posts, publications, receiver_rows))
        assert before == after
        return output

    prefix_visits = [sites.callback, sites.release, sites.drain, sites.receiver, sites.stage_copy] * offered
    callback_posts = [(inner[1], 0x40), (outer[1], 0x100)] * offered
    retire_notices = [(RETIRE_NOTICE, 0)] * offered
    assert after['cursors'] == (offered, offered)
    assert all(bytes(cpu.mem_read(sample_at, len(data))) == data for sample_at, data in group)
    if case == 'below':
        assert visits == prefix_visits and notices == retire_notices and posts == callback_posts
        assert (after['staged'], after['debit'], after['latch']) == (offered, before['debit'], 0)
        assert not any((publications, receiver_rows, debit_args))
        check_staged_records()
        return output

    assert visits == prefix_visits + [sites.format_group, sites.debit, sites.publish, sites.receiver], visits
    assert notices == retire_notices + [(OUTPUT_NOTICE, bundle)]
    assert len(publications) == 1 and publications == receiver_rows
    assert after['staged'] == 0
    count, status, total = word(trace, bundle + 0x3c8), *trace.unpack(bundle, '2I')
    assert after['debit'] - before['debit'] == total
    assert debit_args == [(total, count, stream)]
    if case == 'main':
        spans = [trace.unpack(bundle + 8 + i * 0x10, '4I') for i in range(count)]
        assert (status, count, total) == (1, group_limit, sum(len(data) for _, data in group) + 0x114)
        assert spans == [(sample_at, len(data), 0, 0) for sample_at, data in group]
        assert after['latch'] == 0 and posts == callback_posts + [(outer[1], 0x40)], posts
        prefix_spans = (trace.unpack(bundle + 0x3d0, '4I'), trace.unpack(bundle + 0x3e0, '4I'))
        if len(records[0]) == 4:
            assert prefix_spans == tuple((start, length, 0, 0) for _, length, start in records[0][1:3])
        else:
            assert not any(prefix_spans[0] + prefix_spans[1])
    else:
        assert (status, count, total, after['latch']) == (0, 0, 0, 1)
        assert publications[0] == bytes(BUNDLE_SIZE)
        assert posts == callback_posts + [(outer[1], 0x1000)], posts
        spans, prefix_spans = [], ()
    output.update(status=status, members=count, accounted_bytes=total, spans=spans, prefix_spans=prefix_spans,
                  notice=OUTPUT_NOTICE, debit_call=sites.debit, output_post=posts[-1],
                  output_sha256=sha256(publications[0]).hexdigest())
    return output
