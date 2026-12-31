"""Audit one sealed manual STOP. Requests are not inferred from W2 alone."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct

import check_nikon_movie49_epochs as epochs
from check_nikon_movie49_epochs import check

BUILDS = {'C1.70': 0x1024736f, 'C1.62': 0x10247233}
COUNTS = (99, 100, 101)


def read_bound(folder, name, *manifests):
    data = (folder/name).read_bytes()
    check(all(sha256(data).hexdigest() == m[name] for m in manifests), 'changed '+name)
    return data


def session(ui, witness, build, expected):
    check(len(ui) == 16448 and len(witness) % 256 == 0, 'short UI or witness')
    header, *events = struct.iter_unpack('<16I', ui)
    n, old, restored, status, calls, error, banks, total = header[:8]
    check(old == restored == BUILDS[build] and calls and not (status or error or banks)
          and total == expected and 0 < n <= 256, 'unclean menu or wrong counter')
    events = events[:n]
    kinds = [e[0] for e in events]
    check(31 not in kinds, 'BACKLOG mark 31: not a manual STOP')
    check(kinds == [10, 11, 12, 13, 20]+[14]*expected+[10, 11, 21, 22],
          'not a single manual session')
    start, opening, ready, expose = events[:4]
    stop, dispatch, closed, idle = events[-4:]
    check(all(a[1] <= b[1] for a, b in zip(events, events[1:])) and
          not any(e[14] for e in events) and all(e[12] == 1 for e in events[2:]),
          'UI order, error or session mismatch')
    check(start[2:6] == (0, 1, 0, 1) and opening[2] == 1 and
          ready[2:6] == (2, 2, 0, 2) and expose[2:6] == (2, 3, 0, 2) and
          stop[2:6] == (2, 3, 0, 2) and dispatch[2:6] == (2, 3, 1, 3) and
          closed[2:6] == (3, 4, 1, 3) and idle[2:6] == (0, 6, 1, 1),
          'not a user STOP and clean close')
    check(all(e[8:12] == (expected,)*4 and e[13] == expected+3 for e in events[-4:]),
          'undrained queue or wrong observation count')
    check(ready[7] == expose[7] == start[7]+1 and stop[7] == dispatch[7] == start[7]+expected+3
          and stop[7] <= closed[7] <= idle[7], 'wrong wait count at button')
    state, *rows = struct.iter_unpack('<64I', witness)
    check(len(rows) >= expected and not any(witness[(expected+1)*256:]), 'extra or missing witness')
    rows = rows[:expected]
    check(not any(state[:8]+state[13:]) and
          state[8:13] == (2*expected, 0x42192c02, rows[-1][46], 0, 4),
          'terminal NEF count')
    for j, (marker, row) in enumerate(zip(events[5:-4], rows), 1):
        check(marker[2:6] == (2, 3, 0, 2) and marker[7] == row[23] == start[7]+3+j
              and marker[8:12] == (j,)*4 and marker[13] == j+3 and row[0] == j
              and row[22] == 1 and start[1] < row[4] <= row[5] < row[6] < row[7] <= row[20]
              <= marker[1] < stop[1], 'missing or early request, late publication')
    return start, stop, dispatch, closed, idle, rows


def trace(lines):
    raw, iip, output, waits, edges = {}, {}, {}, [], []
    emit = None
    recording = False
    for line in lines:
        if line.startswith('Case: '):
            recording = line.strip().endswith(' record')
        if not recording:
            continue
        if line.startswith('expeed6.keys: movie-record '):
            edges.append(line.split()[2:5])
        elif line.startswith('TP '):
            words = line.split()
            if words[2] == 'raw':
                ns, fe = int(words[1]), int(words[3])
                check(fe == len(raw)+1 and (not raw or ns-raw[fe-1] in (40002224, 39989168)),
                      'RAW gap or reordered generation')
                raw[fe] = ns
            elif words[2] == 'iip':
                iip[len(iip)+1] = int(words[1])
        elif line.startswith('D47 emit '):
            check(emit is None, 'duplicate emit')
            _, _, dev, y, c = line.split()
            emit = int(dev), int(y, 16), int(c, 16)
        elif line.startswith('R47 run '):
            v = line.split()
            if v[3:5] == ['54', '2'] and emit is not None:
                stamp, y, c = int(v[2]), int(v[6], 16), int(v[7], 16)
                check(stamp == iip[len(iip)] and len(iip) not in output and
                      emit[1:] == (y, c) and c-y == 0x33b900 and
                      v[5] == '0' and list(map(int, v[8:15])) == [2880,1080,2880,2880,1080,1080,0],
                      'incomplete W2')
                output[len(iip)] = (stamp, emit[0], y, c)
                emit = None
        elif line.startswith('P49 ') and ' resume49 ' in line:
            v = line.split()
            if v[5] == '15':
                waits.append((int(v[1]), int(v[3], 16), int(v[4], 16)))
    check(not emit and len(edges) == 4, 'unfinished emit or missing button')
    times = []
    for down, up in zip(edges[::2], edges[1::2]):
        check(down[:2] == ['down', 'at'] and up[:2] == ['up', 'at'], 'not a manual press')
        ms = int(down[2].replace('.', ''))
        check(int(up[2].replace('.', '')) == ms+100, 'bad release')
        times.append(ms)
    return raw, output, waits, times


def audit(folder, seal, build, expected):
    check(expected in COUNTS, 'expected 99, 100 or 101')
    report = epochs.audit(folder, seal, build)
    seals = epochs.hashes(folder/'seals.sha')
    boot = epochs.hashes(folder/'boot.sha')
    ui = read_bound(folder, 'ui.bin', boot)
    witness = read_bound(folder, 'witness.bin', boot, seals)
    data = read_bound(folder, 'completion.bin', boot)
    start, stop, dispatch, closed, idle, rows = session(ui, witness, build, expected)
    with (folder/'points.log').open() as lines:
        raw, output, resumed, times = trace(lines)
    check(all(0 <= edge[1]-ms*48000 < 480000 for edge, ms in zip((start, stop), times)),
          'unmatched button dispatch')
    active = [fe for fe, stamp in raw.items() if start[1] < stamp*48//1000 < stop[1]]
    check(active == [fe for fe, stamp in raw.items() if times[0]*1000000 < stamp < times[1]*1000000]
          and len(active) == expected+3 and active[0] > 1 and active[-1] < len(raw),
          'wrong RAW interval')
    waits = [struct.unpack_from('<16I', data, 4096+64*i) for i in range(report['waits'])]
    check(len(resumed) == len(waits) and 0 < start[7] < stop[7] < len(waits) and
          not report['gaps'] and not report['unmatched'] and
          report['endpoints'] == {True: report['queue'][1]} and
          report['r12_match'] == report['queue'][1], 'incomplete returned waits')
    for event in (start, stop, closed, idle):
        index = event[7]
        check(index < len(waits) and waits[index-1][7] <= event[1] < waits[index][7],
              'unbracketed UI wait count')
    events = []
    for j, fe in enumerate(active+[active[-1]+1]):
        index = start[7]+3+j
        check(index <= len(waits), 'lost wait')
        w = waits[index-1]
        tick = w[1]
        epoch = report['ticks'][tick]
        stamp, dev, y, c = output[tick]
        ns, frame, seq = resumed[index-1]
        check(w[0] == index and w[2:4] == (frame, seq) and w[8] == y and
              w[5:7] == (0x80800000, 1) and w[4] & w[5] == 0x800000 and
              w[14:] == (0x10000, 5) and raw[fe] < stamp and
              stamp*48//1000 < w[7] <= ns*48//1000 and
              epoch['fe'] == fe and epoch['dev'] == dev and epoch['wait'] == [index] and
              epoch['w8'] == hex(w[9]) and epoch['seq'] is not None and
              epoch['endpoint_match'] and epoch['r12_match'], 'wrong FE, W2, wait or epoch')
        if j:
            prev = waits[index-2]
            check(prev[1]+1 == tick and prev[3]+1 == seq and prev[8] != y and
                  prev[7] < stamp*48//1000, 'wrong successor')
        events.append(dict(fe=fe, raw_ns=raw[fe], w2_ns=stamp, wait=index, tick=tick,
                           work=seq, returned=w[7], resume_ns=ns, y=hex(y), uv=hex(c),
                           w8=epoch['w8'], epoch=epoch['seq']))
    for j, row in enumerate(rows):
        a, b = waits[row[23]-2:row[23]]
        check((row[1], row[2], row[3], row[56], row[57], row[58]) ==
              (b[1], b[8], b[9], b[3], a[3], a[8]) and
              b[7] <= row[4] and a[7]//48000 <= row[59] <= b[7]//48000,
              'wrong request or copy before N+1')
    tail = events[expected:expected+3]
    for i, event in enumerate(tail, expected):
        successor = events[i+1]
        event.update(w2_before_stop=event['w2_ns']*48//1000 < stop[1],
                     wait_before_stop=event['returned'] < stop[1],
                     successor_fe=successor['fe'], successor_wait=successor['wait'],
                     successor_returned=successor['returned'],
                     successor_before_stop=successor['returned'] < stop[1],
                     queued=False, taken=False, published=False)
    check(not any(item['successor_before_stop'] for item in tail), 'unexplained pending request')
    return dict(status='PASS', build=build, expected=expected, seal=seal, buttons_ms=times,
                stop_reason='USER', backlog_marks=0, stop_wait=stop[7], close_wait=closed[7],
                rec=start[1], stop=stop[1], dispatch=dispatch[1], close=closed[1], idle=idle[1],
                first_fe=active[0], last_published_fe=active[expected-1],
                observed=stop[13], issued=stop[8], taken=stop[9], produced=stop[10],
                consumed=stop[11], legacy_guard_would_block=expected > 100,
                legacy_first_blocked_work=rows[100][57] if expected > 100 else None, tail=tail)


def counter_control(original, variant):
    """Run only the queue test up through mark(31), return or first witness store.

    Thumb offsets apply to the pinned *offline guest* binaries, not Nikon ROM.
    Do not infer the result from a previously recorded STOP.
    """
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
    from unicorn.arm_const import UC_ARM_REG_R7, UC_ARM_REG_PC, UC_ARM_REG_R0
    import check_nikon_movie49 as movie
    results = {}
    for kind, blob, pin, start, empty, saved in (
            ('original', original, movie.RUNS['170Long'][1], 0x43cc, 0x43ee, 0x4416),
            ('ring', variant, movie.RING170, 0x43dc, 0x44d2, 0x4406)):
        check(sha256(blob).hexdigest() == pin, 'wrong menu image')
        findings = []
        for n, pending in ((98, 1), (99, 1), (100, 0), (100, 1), (110, 1)):
            uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
            base = 0xd1000000
            uc.mem_map(base, 0x10000)
            uc.mem_write(base, blob)
            uc.mem_write(base+0x1920, struct.pack('<3I', n, n+pending, n))
            uc.reg_write(UC_ARM_REG_R7, base+0x18f0)
            blocked = kind == 'original' and n >= 100 and pending
            end = 0x43fc if blocked else saved if pending else empty
            uc.emu_start(base+start+1, base+end, count=32)
            check(uc.reg_read(UC_ARM_REG_PC) == base+end, 'unexpected branch')
            reason, = struct.unpack('<I', uc.mem_read(base+0x1900, 4))
            freeze, = struct.unpack('<I', uc.mem_read(base+0x1918, 4))
            journal = bytes(uc.mem_read(base+0x7000, 0x6f00))
            expected = bytearray(len(journal))
            if blocked:
                check(reason == 11 and uc.reg_read(UC_ARM_REG_R0) == 31, 'not BACKLOG')
            else:
                check(not reason, 'spurious STOP')
                if pending:
                    struct.pack_into('<I', expected, 256*(1+n%110), n+1)
            check(journal == expected and freeze == int(pending and not blocked), 'wrong journal store')
            findings.append((n, pending, reason, freeze))
        results[kind] = findings
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--seal', required=True)
    parser.add_argument('--build', choices=BUILDS, required=True)
    parser.add_argument('--expected', type=int, choices=COUNTS, required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.folder, args.seal, args.build, args.expected), sort_keys=True))
