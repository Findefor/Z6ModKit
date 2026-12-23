"""Verify same-guest RX provenance, the producer's two time cuts and writer service."""
import argparse
import json
from pathlib import Path
import re
import struct

import check_nikon_pcm_markers as markers
import check_nikon_writer_service as service
from check_nikon_fidelity import cold, digest, envelope, require
from fw_inspect import BASE
from relink_nikon_pcm_lifetime import EXPECTED
from run_nikon_pcm_lifetime import sites

CHUNK = 96096


def isolated(image, build):
    """Run the two original cuts through the timestamp helper up to the input call."""
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_PROT_EXEC, UC_PROT_READ
    from unicorn.arm_const import (UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1, UC_ARM_REG_R2 as R2,
                                   UC_ARM_REG_R4 as R4, UC_ARM_REG_R5 as R5, UC_ARM_REG_R6 as R6,
                                   UC_ARM_REG_R10 as R10,
                                   UC_ARM_REG_PC as PC, UC_ARM_REG_SP as SP, UC_CPU_ARM_CORTEX_A15)
    require(digest(image) == cold.MASTERS[build], 'unknown firmware')
    pts = sites(build)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
    size = (len(image)+4095) & ~4095
    cpu.mem_map(BASE, size)
    cpu.mem_write(BASE, image)
    cpu.mem_protect(BASE, size, UC_PROT_READ | UC_PROT_EXEC)
    record, ptr = 0x30000000, 0x60000000
    cpu.mem_map(record, 4096)

    def cut(head, delta, expected):
        for addr, ticks in ((record+12, 1000), (record+32, 1000+delta)):
            cpu.mem_write(addr, struct.pack('<II', 0, ticks))
        cpu.mem_write(record, struct.pack('<II', ptr, CHUNK))
        for reg, value in ((R0, record+12), (R1, record+32), (R4, record), (R5, record), (R6, 0)):
            cpu.reg_write(reg, value)
        start = pts['head' if head else 'tail']
        end = start+(42 if head else 22)
        cpu.emu_start(start | 1, end, count=32)
        require(cpu.reg_read(PC) == end and [cpu.reg_read(reg) for reg in (R0, R1, R2)] == expected,
                'different original producer arithmetic')
        return expected[1]

    def split(head_ticks, delta):
        # Keep the outstanding fourth-slot extent. Stop at calls, resume at
        # their returns without touching PCM, performing DMA or posting work.
        used = cut(True, head_ticks, [ptr+192*head_ticks, CHUNK-192*head_ticks, 0])
        remaining = cut(False, delta, [ptr, delta*192, 2])
        slot, stack = record+64, record+512
        cpu.mem_write(stack, struct.pack('<I', slot))
        cpu.reg_write(SP, stack)
        cpu.reg_write(R10, 2)
        pieces = []
        while remaining:
            cpu.mem_write(slot, struct.pack('<IIIII', 0, ptr, 0x18000, CHUNK, used))
            cpu.reg_write(R5, remaining)
            cpu.emu_start((pts['copy']-34) | 1, pts['copy'], count=32)
            copied = min(remaining, CHUNK-used)
            require(cpu.reg_read(PC) == pts['copy'] and cpu.reg_read(R0) == ptr+used
                    and cpu.reg_read(R2) == copied, 'different copy split')
            used += copied
            # A full slot branches to the 1 -> 2 lane transfer, a partial skips it.
            end = pts['copy']+(56 if used == CHUNK else 60)
            cpu.emu_start(pts['copied'] | 1, end, count=32)
            require(cpu.reg_read(PC) == end and bytes(cpu.mem_read(slot+16, 4)) == struct.pack('<I', used)
                    and (used != CHUNK or (cpu.reg_read(R1), cpu.reg_read(R2)) == (1, 2)),
                    'different original full-slot branch')
            cpu.emu_start((pts['copy']+60) | 1, pts['copy']+64, count=4)
            remaining -= copied
            require(cpu.reg_read(R5) == remaining, 'different native carry')
            if used < CHUNK:
                cpu.emu_start((pts['pad']-28) | 1, pts['pad'], count=32)
                require(cpu.reg_read(PC) == pts['pad'] and cpu.reg_read(R0) == ptr+used
                        and cpu.reg_read(R1) == 0 and cpu.reg_read(R2) == CHUNK-used, 'wrong final pad')
            pieces.append([copied, CHUNK-used])
            used = 0  # Conditional on the original worker obtaining another free slot.
        return pieces

    tests = (41, 42, 43, 44, 146, 147, 148, 149, 294, 295, 296, 297)
    return dict(splits={str(h): {str(d): split(h, d) for d in tests} for h in (295, 296)},
                head=[cut(True, d, [ptr+skip, CHUNK-skip, 0])
                      for d, skip in ((0, 0), (295, 56640), (501, CHUNK))],
                tail=[cut(False, d, [ptr, max(0, d)*192, 2]) for d in (-1, 0, 42, 43, 295, 296)])


def retirements(lines, blocks):
    """Match EB clears with the active channel, not the last arm at an address."""
    armed, pending, cancelled = {}, {}, {}
    last = -1
    for line in lines:
        if line.startswith('RX arm '):
            _, _, index, _, now, _, _, _, _, channel = line.split()
            index, now = int(index), int(now)
            require(channel not in pending and index not in armed, 'unretired RX')
            pending[channel] = index
            armed[index] = now
        elif line.startswith('RX done '):
            _, _, index, now, *_ = line.split()
            index, now = int(index), int(now)
            channels = [k for k, v in pending.items() if v == index]
            require(len(channels) == 1, 'completion after retirement')
            del pending[channels[0]]
        elif line.startswith('RC '):
            _, now, index, addr, unit, channel, elapsed, mode = line.split()
            index, now = int(index), int(now)
            b = blocks[index]
            require(unit == '1' and pending.pop(channel, None) == index and addr == b.address
                    and mode == '0' and not b.done and now < b.end
                    and int(elapsed) == max(now-b.start, 0)*markers.HZ//markers.NS,
                    'wrong RX cancellation')
            cancelled[index] = now
        else:
            continue
        require(now >= last, 'RX retirement order')
        last = now
    require(set(armed) == set(blocks) and all(blocks[index].end > 48*markers.NS for index in pending.values()),
            'missing RX retirement')
    return armed, cancelled


def timeline(lines, events, build):
    mapping = {str(pc): name for name, pc in sites(build).items()}
    marks = [(mapping[m[2]], int(m[1])) for line in lines
             if (m := re.fullmatch(r'TP (\d+) stop \d+ (\d+) 0', line)) and m[2] in mapping]
    require([tag for tag, _ in marks] == [tag for tag, _ in events]
            and all(a[1] < b[1] for a, b in zip(marks, marks[1:])), 'PCM probe order')
    return [(tag, ns, data) for (tag, ns), (_, data) in zip(marks, events)]


def preroll_service(directory, folder, lines, events, image, reference):
    """Use the original terminal AVC checks, without assuming delayed XQD interrupts."""
    stage = service.stage
    cfg, _, report = stage.capture(directory, 'preroll', binary=EXPECTED['preroll'])
    build = cfg['build']
    units = stage.expected_access_units(reference, report['frames'])
    readback = stage.ledger(lines, report['frames'], report['banks']['terminal_sync_ns'], units)
    native = events('stage')
    pipeline = stage.staging(native, (folder/'stage.264').read_bytes(), units,
                             stage.device_descriptors(lines), build)
    times = stage.native_times(lines, native, build)
    require(readback['measurement'] == 'PASS' and report['publication'] == 'FAIL'
            and len(report['frames']) == 63 and pipeline['published'] == list(range(1, 61))
            and pipeline['container_count'] == pipeline['container_success'] == report['movie']['coded'] == 60
            and times['stage'][-1] < times['tail'][0] < times['writer'][-1] < times['queued'][-1],
            'missing AVC terminal group')
    rows = service.observed_rows(lines, events('writer'), build)
    items, accepted = service.queue_identity(rows, [r[1:] for r in native if r[0] == 'writer'])
    request = service.STAGING_SITES['request'][int(build == 'C1.62')]
    requests = [int(m[1]) for line in lines if (m := re.fullmatch(rf'TP (\d+) stop \d+ {request} 0', line))]
    callers = service.original_routes(image, build)
    fate = service.disposition(rows, items, accepted, requests, callers)
    checks = service.service_rows(lines, events('service'), build)
    base, flags = service.replay(image, build)
    close = fate['fs_close_ns']
    require(close == report['observed']['fs_close'], 'different close')
    service.followup(checks, rows, close, callers['close_flush'], build)
    gate = service.readiness(checks, fate['groups'], base, flags, build, close)
    return dict(gate=gate, last=fate['groups'][-1], close=close, publication='FAIL')


def cuts(rows):
    def ticks(tag):
        pair, = [v for k, _, v in rows if k == tag]
        hi, lo, end_hi, end_lo = pair
        return (end_hi-hi)*2**32+end_lo-lo

    return ticks('head'), ticks('tail')


def operations(rows, build, data, blocks, tail):
    """Match native copies without treating in-order source packets as whole output chunks."""
    first = tail['gap']-4*24024
    head, end = cuts(rows)
    require(head in (295, 296) and tail['skip'] == head*48 and tail['stale'] == end*48,
            'producer timestamps do not explain PCM')
    addresses = [int(blocks[first+i*24024].address, 16) for i in range(5)]
    addresses[0] += head*192
    sizes = [CHUNK-head*192, CHUNK, CHUNK, CHUNK, end*192]
    flags = [0, 1, 1, 1, 2]
    pts = sites(build)
    callers = [pts['head']+47]+[pts['head']+159]*3+[pts['tail']+27]
    source = [(t, v) for k, t, v in rows if k == 'source']
    require(len(source) == 5, 'unexpected producer input count')
    queue = service.LAYOUT[build][0]+0x24
    offers = [(t, v) for k, t, v in rows if k == 'offer']
    sends = [(t, v) for k, t, v in rows if k == 'sent']
    require(len(offers) == len(sends) == 4, 'different number of writer chunks')
    destinations = [v[2] for _, v in offers]
    require(len(set(destinations)) == 4, 'unexpected PCM buffer reuse')
    copy_trace = iter((k, t, v) for k, t, v in rows if k not in ('offer', 'pushed', 'sent'))

    def take(name, value=None, after=0):
        k, t, obs = next(copy_trace, (None, None, None))
        require(k == name and t > after and (value is None or obs == value), 'invalid PCM '+name)
        return t

    head_ns = take('head')
    offset, prev = 0, head_ns
    complete = []
    for i, (ptr, size, kind, lr) in enumerate(zip(addresses, sizes, flags, callers)):
        if i == 4:
            take('branch', [1, addresses[3], CHUNK])
            take('tail')
        else:
            require(blocks[first+i*24024].done < source[i][0], 'late completed source')
        take('source', [ptr, size, kind, lr, digest(data[offset:offset+size])], prev)
        take('accepted', [1])
        while size:
            chunk, used = divmod(offset, CHUNK)
            count = min(size, CHUNK-used)
            part = digest(data[offset:offset+count])
            taken = take('copy', [destinations[chunk]+used, ptr, count, part])
            prev = take('copied', [part])
            ptr, size, offset = ptr+count, size-count, offset+count
            if offset % CHUNK == 0:
                complete.append(prev)
    require(offset == len(data)-tail['zeros']*4, 'unaccounted PCM')
    pad = len(data)-offset
    pad_ns = take('pad', [destinations[3]+offset%CHUNK, 0, pad, None])
    complete.append(take('padded', [digest(bytes(pad))]))
    take('drain', [1])
    drained = take('drain', [0])
    require(next(copy_trace, None) is None, 'additional producer operations')
    pushes = [(ns, v) for k, ns, v in rows if k == 'pushed']
    require(len(pushes) == 4, 'missing enqueue return')
    for i, ((offer_ns, offer), (sent_ns, sent), (ack, result)) in enumerate(zip(offers, sends, pushes)):
        sig = digest(data[i*CHUNK:(i+1)*CHUNK])
        ptr = destinations[i]
        require(complete[i] < offer_ns < ack < sent_ns and result == [1]
                and offer == [queue, 0, ptr, CHUNK, sig] and sent == [ptr, 4, 0, 24024, sig],
                'writer offer, submit or file mismatch')
    require(pushes[-1][0] < drained, 'premature producer drain')
    return dict(head_ticks=head, tail_ticks=end, source_ns=source[-1][0], copy_ns=taken,
                copied_ns=prev, pad_ns=pad_ns, padded_ns=complete[-1], pushed_ns=pushes[-1][0],
                drained_ns=drained, submitted_ns=sends[-1][0])


def compare_prior(directory, build, path, data):
    """Compare #102 with another guest; never splice the two timelines."""
    h = markers.handoff
    cfg, lines, *_, movie = h.active.evidence(directory, markers.EXPECTED)
    require(cfg['build'] == build and service.host_status(cfg) == 'PASS', 'different #102 build or host')
    prior = markers.audio(movie, 60)
    _, _, original = markers.source_window(prior, *markers.ledger(lines), first_index=903048)
    require(original['skip'] == 14160 and original['stale'] == {'C1.70': 2064, 'C1.62': 2016}[build]
            and original['fresh'] == 81936, 'wrong #102 baseline')

    def video(p):
        blob = p.read_bytes()
        packets, _ = h.avc.tracks(p, True)
        return [digest(blob[int(pkt['pos']):int(pkt['pos'])+int(pkt['size'])]) for pkt in packets]

    current = video(path)
    require(len(current) == 60 and current == video(movie), 'different video packets')
    delta = [i for i in range(len(data)//4) if data[4*i:4*i+4] != prior[4*i:4*i+4]]
    interval = {'C1.70': (83952, 84000), 'C1.62': (0, 83952)}[build]
    require(delta == list(range(*interval)), 'different #102 PCM delta')
    return dict(original=original, changed_interval=interval, equal_video=len(current))


def verify(directory, reference=None, previous=None):
    cfg, folder, lines = envelope(directory/'replay', directory.with_suffix('.log'))
    build = cfg['build']
    mode = 'preroll' if cfg['schedule'] == 'preroll' else 'handoff'
    require(cfg['binary'] == EXPECTED[mode] and service.host_status(cfg) == 'PASS', 'wrong ELF or host')
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        size = cold.graph.Graph(cold.graph.ROOT).nodes['claim.nikon-ddc']['runs'][build]['size']
        image = flash.read(size)

    def events(name):
        return list(map(json.loads, (folder/(name+'.jsonl')).read_text().splitlines()))

    result = dict(build=build, mode=mode, isolated=isolated(image, build), host='PASS')
    if mode == 'preroll':
        require(reference is not None, 'need same-build independent AVC reference')
        result['writer'] = preroll_service(directory, folder, lines, events, image, reference)
    else:
        h = markers.handoff
        _, _, jobs, writes, banks, nals, times, _, movie = h.active.evidence(directory, EXPECTED[mode])
        binding = h.bindings(lines, banks, nals)
        frames = h.active.chain(lines, jobs, writes, banks, nals, mode, times, binding)
        h.active.continuity(frames)
        h.check_pairs(binding, frames)
        media = h.avc.movie(movie, nals, frames)
        require(media['coded'] == 60 and media['clock'] == 'PASS', 'different handoff MOV')
    rows = timeline(lines, events('lifetime'), build)
    checks = service.service_rows(lines, events('service'), build)
    submits = [(ns, v) for tag, ns, v in checks if tag == 'submit']
    service_events = [(tag, ns, v) for tag, ns, v in checks if tag in ('audio', 'submit', 'returned')]
    require(submits == [(ns, v[:4]) for tag, ns, v in rows if tag == 'sent']
            and [k for k, _, _ in service_events] == ['audio', 'submit', 'returned']*4
            and all(v[0] == 1 and v[2] for _, _, v in service_events[::3])
            and all(v == [0] for _, _, v in service_events[2::3]), 'writer submission results')
    pushes = [ns for tag, ns, v in rows if tag == 'pushed']
    require(len(pushes) == 4 and len(submits) == 4 and all(
        pushed < peek for pushed, (_, peek, _) in zip(pushes, service_events[::3])),
        'PCM peek before successful enqueue')
    blocks, raw = markers.ledger(lines)
    by_index = {b.first: b for b in blocks}
    armed, cancelled = retirements(lines, by_index)
    path = folder/'DSC_0001.MOV'
    data = markers.audio(path, 60)
    _, _, tail = markers.source_window(data, blocks, raw, first_index=888888+cuts(rows)[0]*48)
    require((tail['gap'], tail['stale_index']) == (984984, 720720), 'different RX reuse')
    times = operations(rows, build, data, by_index, tail)
    gap = tail['gap']
    require(armed[gap] < by_index[gap].start < times['source_ns'] < times['copied_ns']
            < times['padded_ns'] < times['pushed_ns'] < cancelled[gap] < by_index[gap].end,
            'RX was not in flight through the final enqueue')
    if mode == 'preroll':
        writer = result['writer']
        require(writer['last']['enqueue_ns'] < times['source_ns'] and
                max(times['submitted_ns'], times['drained_ns'], cancelled[gap]) < writer['gate']['first_wait_ns'],
                'terminal writer and producer are not in the expected order')
    head, end = times['head_ticks'], times['tail_ticks']
    trial = result['isolated']['splits'][str(head)]
    require(trial[str(end)] == [[192*end, tail['zeros']*4]]
            and trial[str(head)] == [[192*head, 0]]
            and trial[str(head+1)] == [[192*head, 0], [192, CHUNK-192]],
            'native packing control differs from observed or predicted boundary')
    result['ticks_to_fifth'] = head+1-end
    if previous:
        require(mode == 'handoff', 'cannot use a handoff baseline for the pre-roll')
        result['prior'] = compare_prior(previous, build, path, data)
    result.update(times, tail=tail, armed_ns=armed[gap], start_ns=by_index[gap].start,
                  cancel_ns=cancelled[gap], due_ns=by_index[gap].end, movie=digest(path.read_bytes()),
                  log=digest(directory.with_suffix('.log').read_bytes()), continuity='FAIL')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--reference', type=Path)
    parser.add_argument('--previous', type=Path, help='same-build #102 marker handoff')
    print(json.dumps(verify(**vars(parser.parse_args())), indent=2))
