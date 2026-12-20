#!/usr/bin/env python3
"""Report source and DNG export provenance for a local xioi ZRV v13 clip."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import struct


CONVERTER_COMMIT = 'a8d40f959316cc35890f0fd9fac944670357ec5b'
PAGE = 4096
READ_CHUNK = 64 * 1024
HEADER = struct.Struct('<4s15I')
WB = struct.Struct('<4s5I')
FILL = 'duplicate-previous'
MODES = (FILL, 'skip')
SAMPLE_RATE = 48000
WORD_MASK = 0xFFFFFFFF


def read_header(data):
    if len(data) < PAGE:
        raise ValueError('truncated ZRV header page')
    words = HEADER.unpack_from(data)
    if words[:4] != (b'ZRS1', 13, 0x01700062, HEADER.size):
        raise ValueError('expected Z62 C1.70 ZRV v13')
    src_w, src_h, stride, code_bits, fps_n, fps_d, cfa, w, h, x, y, bits = words[4:]
    fhd = (w, h) == (1920, 1080) and src_w <= 2100 and src_h <= 1200
    uhd = 3800 <= w <= 3840 and 2136 <= h <= 2160 and src_w <= 4096 and src_h <= 2304
    if (not (fhd or uhd) or (w | h | src_w | src_h | x | y) & 1
            or not src_w * 3 // 2 <= stride <= 8192
            or code_bits != 12 or bits not in (0, 10, 12) or cfa != 0x02010100
            or not fps_n or not fps_d):
        raise ValueError('unsupported Z62 v13 geometry, bit depth or frame rate')
    # Optional ZEI1: xioi a75fcf9 read_exposure_index; see the export card.
    tag, version, ei, base, step, gain = WB.unpack_from(data, 28 * 4)
    if tag != bytes(4) or any((version, ei, base, step, gain)):
        groups = {100: (100, 125, 160, 200, 250, 320, 400),
                  800: (800, 1000, 1250, 1600, 2000, 2500, 3200)}
        q12 = (4096, 5161, 6502, 8192, 10321, 13004, 16384)
        if (tag != b'ZEI1' or version != 1 or base not in groups or step >= len(q12)
                or ei != groups[base][step] or gain != q12[step]):
            raise ValueError('invalid ZEI1 exposure-index metadata')
    return w, h, fps_n, fps_d


def read_wb(data, offset):
    magic, version, *gains = WB.unpack_from(data, offset)
    if magic == bytes(4) and version == 0 and not any(gains):
        return None
    if magic != b'ZWB1' or version != 1 or any(not 16 <= gain <= 4096 for gain in gains):
        raise ValueError(f'invalid WB metadata at byte {offset}')
    return gains


def aligned(size):
    return (size + PAGE - 1) // PAGE * PAGE


def read_stream(source, file_size):
    digest = hashlib.sha256()

    def read_exact(size):
        data = source.read(size)
        if len(data) != size:
            raise ValueError(f'ZRV ended without a valid footer (short read at byte {source.tell()})')
        digest.update(data)
        return data

    def consume(size, payload_digest=None):
        while size:
            data = read_exact(min(size, READ_CHUNK))
            if payload_digest is not None:
                payload_digest.update(data)
            size -= len(data)

    header = read_exact(PAGE)
    width, height, fps_n, fps_d = read_header(header)
    def samples_at(time_index):
        return time_index * SAMPLE_RATE * fps_d // fps_n

    payloads, missing, audio = [], [], []
    wb = read_wb(header, 22 * 4)
    offset = PAGE
    records = timed = total_ms = max_ms = wav_cursor = 0
    while offset + HEADER.size <= file_size:
        block = read_exact(HEADER.size)
        magic, size, third, *words = HEADER.unpack(block)
        body = offset + HEADER.size
        if size != HEADER.size:
            raise ValueError(f'invalid block header at byte {offset}')
        if magic == b'ZEND':
            if (body != file_size or not 1 <= third <= 8
                    or words[:2] != [records, timed] or timed != records
                    or words[8:10] != [total_ms & WORD_MASK, max_ms]):
                raise ValueError(f'invalid ZRV footer at byte {offset}')
            return (payloads, missing, audio, records, third, samples_at(records),
                    wav_cursor, digest.hexdigest(), fps_n, fps_d)
        if magic == b'MXD1':
            if third != PAGE or offset + PAGE > file_size:
                raise ValueError(f'invalid MXD1 block at byte {offset}')
            consume(PAGE - HEADER.size)
            offset += PAGE
            continue
        if magic == b'ZAV1':
            start, count, lead, pcm, status, rate, channels, bits = words[:8]
            nominal_start = samples_at(start)
            nominal_end = samples_at(start + count)
            duration = nominal_end - nominal_start
            span = aligned(HEADER.size + count * 12 + pcm * 4)
            if (not 1 <= count <= 25 or third != span
                    or start != timed or start + count > records
                    or status > 4 or (rate, channels, bits) != (SAMPLE_RATE, 2, 16)
                    or lead + pcm > duration or (status == 0 and pcm != duration)):
                raise ValueError(f'invalid audio timing at byte {offset}')
            if offset + span > file_size:
                break
            pcm_offset = body + count * 12
            for _, elapsed, queued in struct.iter_unpack('<3I', read_exact(pcm_offset - body)):
                if not 1 <= queued <= 3:
                    raise ValueError(f'invalid audio queue depth at byte {offset}')
                total_ms += elapsed
                max_ms = max(max_ms, elapsed)
            consume(offset + span - pcm_offset)
            # v0.4.3 WAV export compares block-relative lead to an absolute cursor.
            wav_start = max(wav_cursor, lead)
            wav_cursor = max(wav_start + pcm, lead + duration)
            pcm_start = nominal_start + lead
            audio.append(dict(first_time_index=start, time_positions=count,
                              nominal_group_start_sample_frame=nominal_start,
                              nominal_group_end_sample_frame_exclusive=nominal_end,
                              block_lead_sample_frames=lead, group_duration_sample_frames=duration,
                              pcm_sample_frames=pcm, pcm_file_offset=pcm_offset, status=status,
                              nominal_pcm_start_sample_frame=pcm_start if pcm else None,
                              nominal_pcm_end_sample_frame_exclusive=pcm_start + pcm if pcm else None,
                              v043_wav_pcm_start_sample_frame=wav_start if pcm else None))
            timed += count
        else:
            ordinal, encoding = words[0], words[-1]
            if (magic != b'ZFR1' or ordinal != records + 1 or encoding not in (1, 3)
                    or (third == 0) != (encoding == 3) or third > width * height * 19 // 8):
                raise ValueError(f'invalid frame record at byte {offset}')
            span = aligned(HEADER.size + third)
            if offset + span > file_size:
                break
            update = read_wb(block, 8 * 4)
            if update is not None:
                wb = update
            if encoding == 1:
                payload_digest = hashlib.sha256()
                consume(third, payload_digest)
                payloads.append(dict(record_ordinal=ordinal, time_index=ordinal - 1,
                                     payload_file_offset=body, payload_bytes=third,
                                     payload_sha256=payload_digest.hexdigest(), wb_gains=wb))
            else:
                missing.append(ordinal)
            consume(span - HEADER.size - third)
            records += 1
        offset += span
    raise ValueError(f'ZRV ended without a valid footer (next block at byte {offset})')


def payload_repetitions(payloads):
    groups = {}
    runs = []
    for payload in payloads:
        ordinal = payload['record_ordinal']
        digest = payload['payload_sha256']
        group = groups.setdefault(digest, [])
        if group and group[-1] == ordinal - 1:
            if runs and runs[-1][-1] == ordinal - 1:
                runs[-1].append(ordinal)
            else:
                runs.append([ordinal - 1, ordinal])
        group.append(ordinal)
    return dict(distinct_payload_digests=len(groups),
                repeated_payload_records=len(payloads) - len(groups),
                repeated_payload_groups=[group for group in groups.values() if len(group) > 1],
                contiguous_repeat_runs=runs)


def output_plan(payloads, records, mode, limit):
    plan = []
    for index, donor in enumerate(payloads):
        start = donor['record_ordinal']
        stop = start + 1
        if mode == FILL:
            stop = payloads[index + 1]['record_ordinal'] if index + 1 < len(payloads) else records + 1
        for ordinal in range(start, stop):
            if limit and len(plan) == limit:
                return plan
            plan.append(dict(record_ordinal=ordinal, time_index=ordinal - 1,
                             donor_record_ordinal=start, artificial_copy=ordinal != start,
                             wb_gains=donor['wb_gains']))
    return plan


def audio_summary(blocks, duration, wav_end):
    status = 'projected'
    if not blocks:
        status = 'no-timing-blocks'
    elif 4 * duration + 36 >= WORD_MASK:
        status = 'rejected-riff-size'
    pcm_frames = sum(block['pcm_sample_frames'] for block in blocks)
    return dict(sample_rate=SAMPLE_RATE, blocks=blocks, nominal_timeline_sample_frames=duration,
                source_pcm_sample_frames=pcm_frames,
                nominal_silence_fill_sample_frames=duration - pcm_frames,
                v043_wav_status=status,
                v043_wav_declared_sample_frames=duration if status == 'projected' else None,
                v043_wav_projected_written_sample_frames=max(duration, wav_end)
                if status == 'projected' else None)


def read_capture(path, rst_path, records, payloads):
    capture = dict(notification_count=None, capture_attempt_count=None,
                   first_written_capture_ordinal=None, notifications_before_zrv=None,
                   notifications_after_zrv=None,
                   evidence='not observable from ZRV alone; see separate paired RST capture')
    if rst_path is None:
        return capture
    with rst_path.open('rb') as source:
        header = source.read(HEADER.size)
        if len(header) != HEADER.size:
            raise ValueError('truncated RST header')
        (magic, version, row_bytes, rows, overflow, hz, origin, first, written,
         submissions, dropped, _, clip, volume, error, last) = HEADER.unpack(header)
        if (magic != b'RST1' or (version, row_bytes) not in ((6, 260), (7, 260), (8, 268), (9, 268))
                or rows > 512 or hz != 48000000 or clip >= 1000 or volume > 1):
            raise ValueError('invalid RST capture header')
        row_end = (rows + 1) * row_bytes
        length = source.seek(0, 2)
        has_bench = version in (7, 9) and length == row_end + 192
        if length != row_end and not has_bench:
            raise ValueError('invalid or interrupted RST rows/trailer')
        if has_bench:
            source.seek(row_end)
            if source.read(24) != struct.pack('<4s5I', b'WBEN', 1, 16, 2, volume, clip):
                raise ValueError('invalid RST benchmark trailer')
    stem = f'Z62V{clip:03}'
    if written != records or path.stem.upper() != stem or rst_path.stem.upper() != stem:
        raise ValueError('RST clip names or written-record count disagree with ZRV')

    notifications = (last - origin) & WORD_MASK
    if records and (not payloads or payloads[0]['record_ordinal'] != 1
                    or first == 0 or first + records - 1 > notifications):
        raise ValueError('RST and ZRV disagree on writer origin or bounds')
    capture.update(evidence='matched RST header; not a cryptographic pairing',
                   rst_version=version, notification_origin_counter=origin,
                   final_notification_counter=last, notification_count=notifications,
                   diagnostic_rows=rows, diagnostic_row_overflow=overflow,
                   encoder_submissions=submissions, writer_drop_counter=dropped, capture_error=error,
                   first_written_capture_ordinal=first if records else None,
                   first_zrv_notification_counter=(origin + first) & WORD_MASK if records else None,
                   notifications_before_zrv=first - 1 if records else None,
                   notifications_after_zrv=notifications - (first + records - 1) if records else None)
    return capture


def verify_report(report, result):
    export = result['dng_export']
    rows = export['frames']
    expected = dict(input_sha256=result['input_sha256'], zrv_version=13,
                    fps_numerator=result['zrv']['fps_numerator'],
                    frame_step=result['zrv']['frame_step'],
                    dropped_frames=export['dropped_frames'], frames=len(rows),
                    duplicated_frames=export['artificial_copies'],
                    leading_missing_frames=len(result['zrv']['missing']['leading']),
                    ordinals=[row['record_ordinal'] for row in rows])
    if not isinstance(report, dict):
        raise ValueError('expected an upstream DNG JSON report')
    for key, value in expected.items():
        if report.get(key) != value:
            raise ValueError(f'upstream DNG report disagrees on {key}')
    stream = report.get('stream')
    if (not isinstance(stream, dict)
            or stream.get('records') != result['zrv']['record_count']
            or stream.get('missing_frames') != result['zrv']['explicit_missing_count']
            or stream.get('end_reason') != result['zrv']['end_reason']):
        raise ValueError('upstream DNG report disagrees on stream summary')
    paths, hashes = report.get('outputs'), report.get('output_sha256')
    if (not isinstance(paths, list) or not isinstance(hashes, list)
            or len(paths) != len(rows) or len(hashes) != len(rows)
            or any(not isinstance(path, str) or not path for path in paths)
            or any(not isinstance(digest, str) or len(digest) != 64
                   or any(c not in '0123456789abcdef' for c in digest) for digest in hashes)):
        raise ValueError('invalid upstream DNG paths or hashes')
    for row, path, digest in zip(rows, paths, hashes):
        row.update(reported_output=path, reported_sha256=digest)
    export['evidence'] = 'matched-converter-report'


def manifest(path, mode=FILL, limit=0, report=None, *, rst_path=None):
    if mode not in MODES or not 0 <= limit <= 0xFFFFFFFFFFFFFFFF:
        raise ValueError('invalid dropped frame mode or limit')
    with path.open('rb') as source:
        before = os.fstat(source.fileno())
        if before.st_size < PAGE:
            raise ValueError('truncated ZRV header page')
        payloads, missing, audio, records, reason, duration, wav_end, digest, fps_n, fps_d = (
            read_stream(source, before.st_size))
        after = os.fstat(source.fileno())
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError('ZRV changed while being read')

    first = payloads[0]['record_ordinal'] if payloads else None
    last = payloads[-1]['record_ordinal'] if payloads else None
    plan = output_plan(payloads, records, mode, limit)
    result = dict(
        schema_version=1, converter_commit=CONVERTER_COMMIT, input_sha256=digest,
        capture=read_capture(path, rst_path, records, payloads),
        zrv=dict(fps_numerator=fps_n, frame_step=fps_d, record_count=records, end_reason=reason,
                 first_payload_record_ordinal=first, last_payload_record_ordinal=last,
                 written_payload_count=len(payloads), written_payloads=payloads,
                 payload_repetitions=payload_repetitions(payloads),
                 explicit_missing_count=len(missing),
                 missing=dict(leading=[n for n in missing if first is None or n < first],
                              interior=[n for n in missing if first is not None and first < n < last],
                              trailing=[n for n in missing if last is not None and n > last])),
        dng_export=dict(evidence='projected', dropped_frames=mode, limit=limit or None,
                        output_count=len(plan), artificial_copies=sum(row['artificial_copy'] for row in plan),
                        frames=plan),
        audio=audio_summary(audio, duration, wav_end))
    if report is not None:
        verify_report(report, result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path, help='local, finalized ZRV v13 file')
    parser.add_argument('--dropped-frames', choices=MODES, default=FILL)
    parser.add_argument('--limit', type=int, default=0, help='maximum DNGs including copies; 0 means no limit')
    parser.add_argument('--report', type=Path, help='match a local v0.4.3 DNG converter JSON report')
    parser.add_argument('--rst', type=Path, help='match an original, paired Z62Vnnn.RST v6-v9 capture header')
    args = parser.parse_args(argv)
    try:
        report = None
        if args.report is not None:
            report = json.loads(args.report.read_text(encoding='utf-8'))
            if not isinstance(report, dict):
                raise ValueError('expected an upstream DNG JSON report')
        result = manifest(args.input, args.dropped_frames, args.limit, report, rst_path=args.rst)
    except (OSError, ValueError, struct.error) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
