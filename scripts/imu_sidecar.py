#!/usr/bin/env python3
"""Validate a Z6ModKit IMU journal against its MOV and export Gyroflow GCSV."""

import argparse
import bisect
import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path


RECORD_TYPES = ('anchor', 'gyro', 'accel', 'event')
FAULTS = {'gap', 'loss', 'overflow', 'write_error', 'clock_reset'}
CLOCK_FIELDS = {'tick', 'epoch', 'reset_id'}
HEADER_FIELDS = {
    'format', 'version', 'session_id', 'clip_id', 'segment', 'movie_sha256',
    'duration_s', 'capture_fps', 'file_fps', 'clock', 'sensor',
    'calibration_source', 'bias_source', 'orientation', 'gyro', 'accel',
}


@dataclass
class Movie:
    sha256: str
    duration: Fraction
    fps: Fraction
    time_base: Fraction
    pts: list


@dataclass
class Journal:
    header: dict
    anchors: list
    gyro: list
    accel: list
    faults: list
    status: str


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fields(record, required, optional=()):
    require(isinstance(record, dict), 'expected an object')
    missing = required - record.keys()
    extra = record.keys() - required - set(optional)
    require(not missing and not extra,
            f'missing fields {sorted(missing)}, unexpected fields {sorted(extra)}')


def integer(value, name, minimum=None):
    require(type(value) is int and (minimum is None or value >= minimum),
            f'invalid {name}')
    return value


def number(value, name, minimum=None):
    require(type(value) is int or (type(value) is str and
            re.fullmatch(r'-?[0-9]+(?:/[1-9][0-9]*|\.[0-9]+)?', value)),
            f'invalid {name}: use an integer or exact numeric string')
    result = Fraction(value)
    require(minimum is None or result >= minimum, f'invalid {name}')
    return result


def positive(value, name):
    result = number(value, name)
    require(result > 0, f'{name} must be positive')
    return result


def nonempty(value, name):
    require(isinstance(value, str) and value.strip(), f'missing {name}')


def digest_string(value):
    require(isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value),
            'invalid SHA-256')


def vector(value, name, convert):
    require(isinstance(value, list) and len(value) == 3, f'invalid {name} triplet')
    return tuple(convert(component, name) for component in value)


def validate_header(header):
    fields(header, HEADER_FIELDS | {'type'})
    require(header['type'] == 'header' and header['format'] == 'z6modkit-imu' and
            integer(header['version'], 'version') == 1, 'unsupported journal header')
    for key in ('session_id', 'clip_id', 'sensor', 'calibration_source', 'bias_source'):
        nonempty(header[key], key)
    integer(header['segment'], 'segment', 0)
    digest_string(header['movie_sha256'])
    for key in ('duration_s', 'capture_fps', 'file_fps'):
        header[key] = positive(header[key], key)
    clock = header['clock']
    fields(clock, {'id', 'tick_hz', 'modulus', 'reset_id'})
    nonempty(clock['id'], 'clock id')
    nonempty(clock['reset_id'], 'reset id')
    integer(clock['tick_hz'], 'tick_hz', 1)
    integer(clock['modulus'], 'modulus', 2)
    orientation = header['orientation']
    require(isinstance(orientation, str) and re.fullmatch(r'[XxYyZz]{3}', orientation)
            and set(orientation.upper()) == set('XYZ'), 'invalid signed IMU orientation')
    for name, scale in (('gyro', 'scale_rad_s'), ('accel', 'scale_g')):
        channel = header[name]
        if name == 'accel' and channel is None:
            continue
        fields(channel, {'rate_hz', scale, 'bias'})
        channel['rate_hz'] = positive(channel['rate_hz'], f'{name} rate_hz')
        channel[scale] = positive(channel[scale], scale)
        channel['bias'] = vector(channel['bias'], f'{name} bias', number)


def unique_object(items):
    result = {}
    for key, value in items:
        require(key not in result, f'duplicate JSON key {key}')
        result[key] = value
    return result


def invalid_number(token):
    raise ValueError(f'non-finite JSON number {token}')


def read_record(line):
    require(line.endswith(b'\n'), 'record lacks terminating LF')
    record = json.loads(line.decode('utf-8'), object_pairs_hook=unique_object,
                        parse_constant=invalid_number)
    require(isinstance(record, dict) and isinstance(record.get('type'), str),
            'expected an object with a record type')
    return record


def timestamp(record, clock, previous):
    tick = integer(record['tick'], 'tick', 0)
    epoch = integer(record['epoch'], 'epoch', 0)
    require(record['reset_id'] == clock['reset_id'], 'clock reset or reset identity changed')
    modulus = clock['modulus']
    require(tick < modulus, 'tick outside clock modulus')
    if previous is not None:
        old_epoch, old_tick = previous
        require((epoch == old_epoch and tick >= old_tick) or
                (epoch == old_epoch + 1 and tick < old_tick),
                'nonmonotonic clock or inconsistent wrap epoch')
    return epoch * modulus + tick, (epoch, tick)


def validate_anchor(record):
    fields(record, CLOCK_FIELDS | {'type', 'frame', 'pts_s'},
           {'exposure_s', 'readout_s', 'readout_direction'})
    integer(record['frame'], 'frame', 0)
    record['pts_s'] = number(record['pts_s'], 'pts_s', 0)
    if 'exposure_s' in record:
        record['exposure_s'] = positive(record['exposure_s'], 'exposure_s')
    if 'readout_s' in record:
        record['readout_s'] = number(record['readout_s'], 'readout_s', 0)
        require('readout_direction' in record, 'readout_s needs readout_direction')
        require(integer(record['readout_direction'], 'readout_direction', 0) <= 3,
                'invalid readout_direction')
    else:
        require('readout_direction' not in record, 'readout_direction needs readout_s')


def validate_final(record, counts, digest):
    fields(record, {'type', 'status', 'counts', 'sha256'})
    require(record['status'] in ('complete', 'failed'), 'invalid finalization status')
    fields(record['counts'], set(RECORD_TYPES))
    require(all(integer(record['counts'][name], name, 0) == counts[name]
                for name in RECORD_TYPES), 'final record counts do not match')
    digest_string(record['sha256'])
    require(record['sha256'] == digest.hexdigest(), 'journal checksum mismatch')


def read_journal(path):
    """Verify the seal and read the records, including reported capture faults."""
    with path.open('rb') as stream:
        first = stream.readline()
        require(first, 'empty journal')
        header = read_record(first)
        validate_header(header)
        digest = hashlib.sha256(first)
        records = {name: [] for name in RECORD_TYPES}
        clock = header['clock']
        previous = None
        for line_num, line in enumerate(stream, 2):
            try:
                record = read_record(line)
                kind = record['type']
                if kind == 'final':
                    counts = {name: len(items) for name, items in records.items()}
                    validate_final(record, counts, digest)
                    require(not stream.read(1), 'data after final record')
                    return Journal(header, records['anchor'], records['gyro'], records['accel'],
                                   records['event'], record['status'])
                require(kind in RECORD_TYPES, f'unknown record type {kind}')
                digest.update(line)
                if kind == 'event':
                    fields(record, {'type', 'kind'}, {'detail'})
                    require(isinstance(record['kind'], str) and record['kind'] in FAULTS,
                            'unknown event kind')
                    if 'detail' in record:
                        nonempty(record['detail'], 'event detail')
                    records[kind].append(record)
                    continue
                if kind == 'anchor':
                    validate_anchor(record)
                    value = record
                else:
                    fields(record, CLOCK_FIELDS | {'type', 'xyz'})
                    require(header[kind] is not None, f'{kind} stream was not declared')
                    value = vector(record['xyz'], f'{kind} xyz', integer)
                ticks, previous = timestamp(record, clock, previous)
                channel = records[kind]
                require(not channel or ticks > channel[-1][0], f'nonmonotonic {kind} timestamps')
                channel.append((ticks, value))
            except ValueError as exc:
                raise ValueError(f'journal line {line_num}: {exc}') from exc
    raise ValueError('missing final record')


def run_media(arguments):
    try:
        output = subprocess.run(arguments, check=True, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
    except FileNotFoundError as exc:
        raise ValueError(f'{arguments[0]} is required on PATH') from exc
    except subprocess.CalledProcessError as exc:
        raise ValueError(f'{arguments[0]}: {exc.stderr.strip()}') from exc
    return output.stdout


def movie_data(path):
    """Independently read the MOV's video stream duration and presentation timeline."""
    path = path.resolve(strict=True)
    require(path.is_file() and path.suffix.lower() == '.mov', 'expected a MOV file')
    with path.open('rb') as stream:
        state = os.fstat(stream.fileno())
        sha256 = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            sha256.update(chunk)
        probe = json.loads(run_media([
            'ffprobe', '-v', 'error', '-select_streams', 'V', '-show_packets',
            '-show_streams', '-show_format', '-show_entries',
            'stream=time_base,start_pts,duration_ts,avg_frame_rate:'
            'packet=pts,duration,flags:format=format_name', '-of', 'json', str(path),
        ]))
        current = path.stat()
        require(os.path.samestat(state, current) and state.st_size == current.st_size and
                state.st_ctime_ns == current.st_ctime_ns and state.st_mtime_ns == current.st_mtime_ns,
                'MOV changed while reading')
    require('mov' in probe.get('format', {}).get('format_name', '').split(','),
            'expected a QuickTime container')
    require(len(probe.get('streams', [])) == 1, 'expected exactly one MOV video stream')
    video = probe['streams'][0]
    try:
        time_base = positive(video['time_base'], 'MOV time base')
        start = integer(video['start_pts'], 'MOV start_pts')
        duration = integer(video['duration_ts'], 'MOV duration_ts', 1)
        fps = positive(video['avg_frame_rate'], 'MOV average frame rate')
        packets = sorted((integer(item['pts'], 'video PTS'),
                          integer(item['duration'], 'video packet duration', 1))
                         for item in probe['packets'] if 'D' not in item['flags'])
    except KeyError as exc:
        raise ValueError(f'MOV timeline lacks {exc}') from exc
    require(start == 0, 'nonzero MOV video start time is unsupported')
    require(len(packets) >= 2 and packets[0][0] == start and
            packets[-1][0] + packets[-1][1] == start + duration,
            'MOV video timeline does not span the reported duration')
    require(all(pts + length == following for ((pts, length), (following, _))
                in zip(packets, packets[1:])), 'MOV has discontinuous video presentation timestamps')
    return Movie(sha256.hexdigest(), duration * time_base, fps, time_base,
                 [(pts - start) * time_base for pts, _ in packets])


def validate_segment(journal, movie):
    header = journal.header
    require(journal.status == 'complete', 'capture finalization failed')
    require(not journal.faults, 'capture reports ' + ', '.join(dict.fromkeys(
        item['kind'] for item in journal.faults)))
    require(header['movie_sha256'] == movie.sha256, 'MOV SHA-256 does not match the journal')
    require(header['duration_s'] == movie.duration, 'MOV duration does not match the journal')
    require(header['file_fps'] == movie.fps, 'MOV frame rate does not match the journal')
    require(header['capture_fps'] == header['file_fps'],
            'capture and file FPS differ: slow-motion export is unsupported')
    anchors = journal.anchors
    require(len(anchors) >= 2, 'at least two video frame anchors required')
    require(anchors[0][1]['frame'] == 0 and anchors[-1][1]['frame'] == len(movie.pts) - 1,
            'first and last presented video frames require anchors')
    previous_frame = -1
    for _, anchor in anchors:
        frame = anchor['frame']
        require(previous_frame < frame < len(movie.pts), 'invalid or nonmonotonic anchor frame')
        require(anchor['pts_s'] == movie.pts[frame], 'anchor PTS does not match the MOV')
        previous_frame = frame

    tick_hz = header['clock']['tick_hz']
    start, end = anchors[0][0], anchors[-1][0]
    slope = movie.pts[-1] / (end - start)
    require(abs(slope * tick_hz - 1) <= Fraction(1, 1000),
            'anchor clock rate differs from the declared tick rate by more than 1000 ppm')
    tolerance = Fraction(1, tick_hz) + movie.time_base
    require(all(abs((tick - start) * slope - anchor['pts_s']) <= tolerance
                for tick, anchor in anchors), 'anchors disagree with a single clock mapping')

    for name, channel in (('gyro', journal.gyro), ('accel', journal.accel)):
        if header[name] is None:
            continue
        require(len(channel) >= 2, f'fewer than two {name} samples')
        max_step = Fraction(3 * tick_hz, 2) / header[name]['rate_hz']
        # A decimated or repeated accelerometer stream can have many more rows
        # than physical observations. Reject a gross rate conflict in either
        # direction. This check can only assess timestamps supplied by the producer.
        mean_step = Fraction(channel[-1][0] - channel[0][0], len(channel) - 1)
        require(mean_step * header[name]['rate_hz'] >= Fraction(tick_hz, 2),
                f'{name} observation rate exceeds twice the declared rate')
        require(all(right[0] - left[0] <= max_step for left, right in zip(channel, channel[1:])),
                f'{name} timestamp gap exceeds 1.5 nominal sample periods')
    require(journal.gyro[0][0] <= start and journal.gyro[-1][0] >= end,
            'gyro observations must bracket both video endpoint anchors')
    return slope


@contextmanager
def new_output(path, mode):
    """Publish a complete file atomically without replacing any directory entry."""
    require(not os.path.lexists(path), f'output already exists: {path}')
    kwargs = {} if mode == 'wb' else {'encoding': 'utf-8', 'newline': '\n'}
    with tempfile.NamedTemporaryFile(mode=mode, dir=path.parent, **kwargs) as temporary:
        yield temporary
        temporary.flush()
        os.fsync(temporary.fileno())
        os.link(temporary.name, path)


def gcsv_number(value):
    encoded = float(value)
    require(math.isfinite(encoded) and (encoded != 0 or not value),
            'quantity outside GCSV floating-point range')
    return format(encoded, '.17g')


def export_gcsv(journal, slope, path):
    require(path.suffix.lower() == '.gcsv', 'output must have the .gcsv extension')
    first, last = journal.anchors[0][0], journal.anchors[-1][0]
    ticks = [tick for tick, _ in journal.gyro]
    begin, stop = bisect.bisect_left(ticks, first), bisect.bisect_right(ticks, last)
    rows = journal.gyro[begin:stop]
    derived = ticks[begin] != first
    if derived:
        left, right = journal.gyro[begin - 1], journal.gyro[begin]
        weight = Fraction(first - left[0], right[0] - left[0])
        rows.insert(0, (first, tuple(a + (b - a) * weight
                                    for a, b in zip(left[1], right[1]))))
    require(len(rows) >= 2, 'fewer than two gyro rows overlap video anchors')
    accel = dict(journal.accel)
    include_accel = bool(accel) and all(tick in accel for tick, _ in rows)
    header = journal.header
    readouts = {(anchor.get('readout_s'), anchor.get('readout_direction'))
                for _, anchor in journal.anchors}
    columns = 't,gx,gy,gz,ax,ay,az' if include_accel else 't,gx,gy,gz'
    gyro_bias = header['gyro']['bias']
    accel_bias = header['accel']['bias'] if include_accel else ()
    with new_output(path, 'w') as stream:
        stream.write('GYROFLOW IMU LOG\nversion,1.3\nid,Z6ModKit_IMU\n')
        stream.write(f"orientation,{header['orientation']}\ntscale,1\n")
        stream.write(f"gscale,{gcsv_number(header['gyro']['scale_rad_s'])}\n")
        if include_accel:
            stream.write(f"ascale,{gcsv_number(header['accel']['scale_g'])}\n")
        if len(readouts) == 1:
            readout_s, direction = next(iter(readouts))
            if readout_s is not None:
                stream.write(f'frame_readout_time,{gcsv_number(readout_s * 1000)}\n')
                stream.write(f'frame_readout_direction,{direction}\n')
        stream.write(columns + '\n')
        for tick, raw_gyro in rows:
            values = [(tick - first) * slope]
            values.extend(value - bias for value, bias in zip(raw_gyro, gyro_bias))
            if include_accel:
                values.extend(value - bias for value, bias in zip(accel[tick], accel_bias))
            stream.write(','.join(map(gcsv_number, values)) + '\n')
    return len(rows), include_accel, derived


def write_journal(path, header, records, status='complete'):
    """Seal records from an offline producer without replacing an earlier journal."""
    digest = hashlib.sha256()
    counts = dict.fromkeys(RECORD_TYPES, 0)
    with new_output(path, 'wb') as stream:
        def write(record):
            data = (json.dumps(record, ensure_ascii=False, allow_nan=False,
                               separators=(',', ':')) + '\n').encode('utf-8')
            stream.write(data)
            return data

        digest.update(write(header))
        for record in records:
            counts[record['type']] += 1
            digest.update(write(record))
        write({'type': 'final', 'status': status, 'counts': counts, 'sha256': digest.hexdigest()})


def make_demo(directory):
    """Generate real synthetic MOV bytes and a paired journal with an actual wrap."""
    directory.mkdir()
    movie_path = directory / 'demo.mov'
    journal_path = directory / 'demo.imu.jsonl'
    try:
        run_media(['ffmpeg', '-nostdin', '-v', 'error', '-n', '-f', 'lavfi',
                   '-i', 'color=black:s=32x32:r=25', '-frames:v', '8', '-c:v', 'mpeg4',
                   '-threads', '1', str(movie_path.resolve())])
        movie = movie_data(movie_path)
        tick_hz = 1_000_000
        modulus = 2 ** 20
        first_tick = modulus - 12_000
        reset_id = 'demo-clock-0'
        header = {
            'type': 'header', 'format': 'z6modkit-imu', 'version': 1,
            'session_id': 'synthetic-session', 'clip_id': 'synthetic-clip', 'segment': 0,
            'movie_sha256': movie.sha256, 'duration_s': str(movie.duration),
            'capture_fps': str(movie.fps), 'file_fps': str(movie.fps),
            'clock': {'id': 'demo-1mhz', 'tick_hz': tick_hz, 'modulus': modulus, 'reset_id': reset_id},
            'sensor': 'synthetic IMU', 'calibration_source': 'synthetic scale and orientation',
            'bias_source': 'synthetic fixture offsets', 'orientation': 'YXz',
            'gyro': {'rate_hz': 200, 'scale_rad_s': '1/1000', 'bias': [1, -2, 0]},
            'accel': {'rate_hz': 200, 'scale_g': '1/1000', 'bias': [0, 0, 0]},
        }
        records = []
        for index in range(-1, int(movie.pts[-1] * 200) + 2):
            epoch, tick = divmod(first_tick + index * 5000, modulus)
            stamp = {'tick': tick, 'epoch': epoch, 'reset_id': reset_id}
            records.append(dict(stamp, type='gyro', xyz=[index + 1, -2, -index]))
            records.append(dict(stamp, type='accel', xyz=[0, index, 1000]))
            if index in (0, 32, 56):
                frame = index // 8
                records.append(dict(stamp, type='anchor', frame=frame,
                                    pts_s=str(movie.pts[frame]), exposure_s='1/100',
                                    readout_s='1/200', readout_direction=0))
        write_journal(journal_path, header, records)
    except (OSError, ValueError):
        movie_path.unlink(missing_ok=True)
        journal_path.unlink(missing_ok=True)
        directory.rmdir()
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    demo = commands.add_parser('demo', help='create a synthetic MOV and IMU journal in a new directory')
    demo.add_argument('directory', type=Path)
    for name in ('validate', 'export'):
        command = commands.add_parser(name)
        command.add_argument('journal', type=Path)
        command.add_argument('movie', type=Path)
        if name == 'export':
            command.add_argument('output', type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            make_demo(args.directory)
            print(f'Created {args.directory / "demo.mov"} and {args.directory / "demo.imu.jsonl"}')
            return
        journal = read_journal(args.journal)
        movie = movie_data(args.movie)
        slope = validate_segment(journal, movie)
        if args.command == 'validate':
            print(f'Valid MOV and journal: {len(journal.anchors)} anchors, '
                  f'{len(journal.gyro)} gyro and {len(journal.accel)} accel samples')
        else:
            count, accel, derived = export_gcsv(journal, slope, args.output)
            print(f'Wrote {count} GCSV rows, accel {"included" if accel else "omitted"}, '
                  f't=0 gyro {"interpolated from adjacent observations" if derived else "observed"}')
    except (OSError, ValueError, OverflowError) as exc:
        parser.exit(1, f'{parser.prog}: {exc}\n')


if __name__ == '__main__':
    main()
