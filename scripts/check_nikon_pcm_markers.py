"""Audit the guest's own PCM payload and RAW impulse times in the 8-bit handoff."""
import argparse
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
from unittest.mock import patch

import check_nikon_handoff as handoff
from run_nikon_pcm_neighbor import NEIGHBOR
from check_nikon_live import require
from check_nikon_mov_presentation import clock, edit_interval
from relink_nikon_pcm_markers import EXPECTED
import w8_recorded_mov as mov

HZ = 48000
NS = 10**9
STEP = Fraction(1001 * HZ, 30000)


def audio(path, count):
    """Read sowt bytes in stsc order; confirm both demuxer interpretations."""
    data = path.read_bytes()
    moov = mov.one(mov.boxes(data), 'moov')
    scale, length = clock(data, mov._child(data, moov, 'mvhd'))
    video, sound = [t for t in mov.boxes(data, moov.body, moov.end) if t.kind == 'trak']
    track, spans = mov._track(data, sound)
    samples = len(spans)
    require((scale, length) == (30000, count * 1001) and samples == count * STEP
            and track['channels'] == 2 and track['sample_rate'] == HZ
            and track['stts'] == [(samples, 1)] and not track['ctts']
            and all(b-a == 4 for a, b in spans), 'unexpected audio clock')
    video_edit, _ = edit_interval(data, video, scale, scale, length)
    sound_edit, _ = edit_interval(data, sound, scale, HZ, samples)
    require(video_edit['rows'] == [(length, 1001, 1, 0)] and not sound_edit['rows'],
            'different MOV edits')
    payload = b''.join(data[a:b] for a, b in spans)
    for ignore in ('1', '0'):
        packets = json.loads(subprocess.check_output([
            'ffprobe', '-v', 'error', '-ignore_editlist', ignore, '-select_streams', 'a:0',
            '-show_entries', 'packet=pts,dts,duration,size,pos,flags', '-of', 'json',
            str(path)]))['packets']
        offset = 0
        for p in packets:
            pos, size = int(p['pos']), int(p['size'])
            require(p['pts'] == p['dts'] == offset and size == p['duration']*4 > 0
                    and 'D' not in p['flags'] and data[pos:pos+size] == payload[offset*4:offset*4+size],
                    'PCM packet timing or bytes')
            offset += p['duration']
        require(offset == samples, 'incomplete PCM demux')
    return payload


@dataclass
class Block:
    first: int
    count: int
    start: int
    end: int
    address: str
    done: int = 0
    digest: str = ''

    def render(self, events):
        data = bytearray(self.count*4)
        for j in range(self.count):
            index = self.first + j
            struct.pack_into('<HH', data, 4*j, index % 16384, index // 16384)
        markers = {}
        for fe, t in events.items():
            j = (t-self.start)*HZ // NS
            if 0 <= j < self.count:
                require(t <= self.done and j not in markers, 'unobserved or colliding impulse')
                data[j*4+3] |= 0x40
                markers[j] = fe
        require(self.done and sha256(data).hexdigest() == self.digest, 'RX payload or completion')
        return data, markers


def ledger(lines):
    arms, events = {}, {}
    next_index = busy = previous_ns = 0
    for line in lines:
        if line.startswith('TP ') and ' raw ' in line:
            _, ns, _, fe = line.split()
            require(int(fe) == len(events)+1 and int(ns) > events.get(len(events), -1),
                    'missing or nonmonotone RAW')
            events[int(fe)] = int(ns)
            stamp = int(ns)
        elif line.startswith('RX arm '):
            _, _, index, n, now, start, end, dst, unit, channel = line.split()
            first, size, now, start, end = map(int, (index, n, now, start, end))
            require(first == next_index and size == 96096 and start == max(now, busy)
                    and end == start + size*NS//(4*HZ) and unit == '1' and channel in ('2', '3'),
                    'wrong RX DMA order, format or time')
            arms[first] = Block(first, size//4, start, end, dst)
            next_index += size//4
            busy = end
            stamp = now
        elif line.startswith('RX done '):
            _, _, index, ns, dst, status, digest = line.split()
            b = arms.get(int(index))
            require(b and not b.done and int(ns) >= b.end and dst == b.address and status == '0',
                    'invalid RX DMA completion')
            b.done, b.digest = int(ns), digest
            b.render(events)
            stamp = int(ns)
        elif line.startswith('RX '):
            raise ValueError('unknown RX event')
        else:
            continue
        require(stamp >= previous_ns, 'out of order RX/RAW witness')
        previous_ns = stamp
    require(arms and events, 'absent DMA or RAW')
    return list(arms.values()), events


def match(payload, blocks, events):
    """Match complete RX blocks by unique bytes, not just pulse count."""
    size = 96096
    require(len(payload) >= 2*size and len(payload) % size == 0, 'not complete PCM blocks')
    available = {b.digest: b for b in blocks if b.done}
    require(len(available) == sum(bool(b.done) for b in blocks), 'ambiguous RX payload')
    selected, pulses = [], {}
    for offset in range(0, len(payload), size):
        chunk = payload[offset:offset+size]
        block = available.get(sha256(chunk).hexdigest())
        require(block, 'not an RX block')
        data, markers = block.render(events)
        require(data == chunk and (not selected or
                (selected[-1].first+selected[-1].count == block.first and
                 selected[-1].end == block.start and selected[-1].done < block.done)),
                'repeat, swap, gap or corrupt RX')
        selected.append(block)
        for j, fe in markers.items():
            require(fe not in pulses, 'duplicate RAW pulse')
            pulses[fe] = offset//4+j
    return selected, pulses


def negatives(payload, blocks, events):
    size = 96096
    a, b, tail = payload[:size], payload[size:2*size], payload[2*size:]
    failures = {}
    for test, data in [('shift_one', payload[4:]+payload[:4]), ('repeat', a+a+tail),
                       ('swap', b+a+tail)]:
        try:
            match(data, blocks, events)
        except ValueError as exc:
            failures[test] = str(exc)
        else:
            raise ValueError('accepted '+test)
    return failures


def source_window(payload, blocks, events, *, first_index):
    """Falsify RX continuity, and account for the entire observed non-RX tail.

    Decode the leading index, then predict the bytes from completed DMA
    witnesses until the first absent completion, never from MOV length.
    """
    require(payload and len(payload) % 4 == 0, 'not whole stereo frames')
    left, right = struct.unpack_from('<HH', payload)
    index = left + ((right & 0x3fff) << 14)
    # Pin the measured origin for regression: a whole-file shift could
    # otherwise look like a different, perfectly legitimate leading cut.
    require(index == first_index, 'different first RX frame')
    block, = [b for b in blocks if b.first <= index < b.first+b.count]
    skip = index-block.first
    require(0 < skip < block.count and block.done, 'not a partial head')
    lead = (block.count-skip)*4
    data, markers = block.render(events)
    require(payload[:lead] == data[skip*4:], 'wrong RX head')
    rest = blocks[blocks.index(block)+1:]
    stop = next((i for i, b in enumerate(rest) if not b.done), None)
    require(stop is not None and stop >= 2, 'missing RX break or complete blocks')
    gap = rest[stop]
    fresh = gap.first-index
    middle = payload[lead:fresh*4]
    selected, pulses = match(middle, blocks, events)
    require(selected == rest[:stop] and block.end == selected[0].start
            and block.done < selected[0].done and selected[-1].end == gap.start,
            'missing RX adjacency')
    pulse_index = {fe: j-skip for j, fe in markers.items() if j >= skip}
    pulse_index.update({fe: j+lead//4 for fe, j in pulses.items()})
    # The next scheduled destination was previously written. Test its
    # last completed version, not an arbitrary matching block.
    earlier = [b for b in blocks if b.address == gap.address and 0 < b.done <= gap.start]
    require(earlier, 'no earlier RX write')
    old = max(earlier, key=lambda b: b.done)
    previous, _ = old.render(events)
    tail = payload[fresh*4:]
    nonzero = next((j+1 for j in reversed(range(len(tail)//4)) if any(tail[j*4:j*4+4])), 0)
    require(old.first < block.first and 0 < nonzero*4 < len(tail) <= len(previous)
            and previous[:nonzero*4] == tail[:nonzero*4], 'not stale RX prefix then silence')
    return [block]+selected, pulse_index, dict(
        skip=skip, fresh=fresh, gap=gap.first, stale_index=old.first, stale=nonzero,
        zeros=len(tail)//4-nonzero, destination=gap.address, negative=negatives(middle, blocks, events))


def positions(frames, events, selected, pulses, skip=0):
    start, end = selected[0].start, selected[-1].end
    start += Fraction(skip*NS, HZ)
    require(set(pulses) == {fe for fe, t in events.items() if start <= t < end},
            'incomplete impulse coverage')
    rows = []
    for i, frame in enumerate(frames):
        fe, t = frame['source_fe'], frame['raw_ns']
        require(events[fe] == t and frame['sample'] == i+1, 'different video source')
        s = Fraction((t-start)*HZ, NS)
        p = pulses.get(fe)
        row = dict(fe=fe, sample=i+1, ns=t, index=p, raw_position=str(s))
        if p is not None:
            require(0 <= s-p < 1, 'wrong impulse bin')
            row['coded_difference'] = str(p-i*STEP)
            if i:
                row['edited_difference'] = str(p-(i-1)*STEP)
        rows.append(row)
    result = dict(start_ns=str(start), end_ns=end, first_index=selected[0].first+skip,
                  dma_blocks=len(selected), pulses=pulses, rows=rows)
    for name in ('coded', 'edited'):
        key = name+'_difference'
        shifts = [Fraction(r[key]) for r in rows if key in r]
        require(shifts, 'no common '+name+' impulses')
        expected = len(rows)-(name == 'edited')
        within = sum(abs(x) <= 1 for x in shifts)
        result[name] = dict(common=len(shifts), expected=expected, minimum=str(min(shifts)),
                            maximum=str(max(shifts)), within_one=within,
                            aligned='PASS' if within == expected else 'FAIL')
    return result


def verify(directory, control, model, iip, tape, neighbor=False):
    keys = {'preroll_early': NEIGHBOR} if neighbor else {}
    with patch.object(handoff, 'EXPECTED', EXPECTED), patch.dict(handoff.active.ref.KEYS, keys):
        run = handoff.verify(directory, model, iip, tape)
    ref = handoff.verify(control, model, iip, tape)
    require(run['build'] == ref['build'] and run['host'] == ref['host'] == 'PASS'
            and run['movie']['clock'] == ref['movie']['clock'] == 'PASS', 'unmatched controls')
    n = run['movie']['coded']
    require(n == ref['movie']['coded'] == 60, 'not the 60-picture control')
    for f, g in zip(run['frames'], ref['frames']):
        require(all(f[k] == g[k] for k in ('raw', 'source_fe', 'raw_ns', 'diagnostic_sha256',
                                            'vcl_sha256', 'sync_ns')), 'video control divergence')
    movie = 'replay/record/DSC_0001.MOV'
    pcm = audio(directory/movie, n)
    silent = audio(control/movie, n)
    require(not any(silent), 'non-silent control')
    lines = directory.with_suffix('.log').read_text().splitlines()
    blocks, events = ledger(lines[lines.index('Case: '+run['build']+' record')+1:])
    selected, pulses, tail = source_window(pcm, blocks, events, first_index=903048)
    require((tail['gap'], tail['stale_index']) == (984984, 720720), 'different RX break')
    # Regression values from independent guests, not model inputs.
    cuts = {'C1.70': {41960: 2064, 41950: 2016}, 'C1.62': {41960: 2016, 41950: 2064}}
    stop = 41950 if neighbor else 41960
    require(tail['stale'] == cuts[run['build']][stop], 'different zero-fill boundary')
    run['rx'] = positions(run['frames'], events, selected, pulses, tail['skip'])
    run['rx'].update(**tail, stop_ms=stop,
                     continuity='PASS' if tail['fresh']*4 == len(pcm) else 'FAIL',
                     sha256=sha256(pcm).hexdigest(),
                     silent_control=ref['movie']['sha256'])
    return run


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--neighbor', action='store_true', help='verify the 41.950 s STOP instead')
    for name in ('control', 'model', 'iip', 'tape'):
        parser.add_argument('--'+name, type=Path, required=True)
    print(json.dumps(verify(**vars(parser.parse_args())), indent=2, sort_keys=True))
