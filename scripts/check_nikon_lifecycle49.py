"""Audit one two-signal preview, never splice its two FAT files."""
import argparse
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import struct

from check_nikon_cold import require
import check_nikon_nef48 as nef
import check_nikon_nef48_side as side
import check_nikon_route47_direct as direct
import check_nikon_nlc48 as nlc
from check_nikon_route47_samples import samples_many

MONITOR = '750320c0f6fcd7d02893e4d661c9c7341514d8fa24fcff9123e735a52d515dc8'
PLUGIN = 'cbda97d84209a156a9f22a0e92833cf3098b401e59720ad29fae2ec1593bcae3'
RUNNER = 'd9ba7dac1d17241b9c817ed4553c8ba744bb1a9324cc4a2d98043c0ef1669669'
CARD = 'c539cd620cb098fee064635763a42e688383bec51a46131a784715803d6bd0ce'
TASKS = {'C1.70': '5603db5cc9876fc7bbc2a1561638b45981631169aa2bb7fc96e214c251cbe970'}
FILES = (b'FIRST   NLC', b'SECOND  NLC')
SIGNALS = (34155000000, 35475000000)


def metrics(flags):
    runs = [len(list(g)) for ok, g in groupby(flags) if ok]
    return dict(count=sum(runs), longest=max(runs, default=0))


def valid(base):
    return 0x80000000 <= base < 0xf1000000 and base % 128 == 0


def epochs(lines, build, seen, first=11, last=128):
    """Turn numbers come from primary take, not the ordinal in a clip."""
    outputs, generations, _, _, _, selected, rejected = seen
    pubs = side.publication(lines, build, 34290000000)
    rows = []
    for tick, turn in pubs.items():
        dev, y, w = selected[tick]
        fe = generations[dev]
        slot = (fe-1) % 8
        require(fe == turn['turn'] and turn['base'] == 0x2200+0x40*slot and
                turn['words'][2] == y and turn['words'][8] == w, 'wrong bank, word or FE')
        if not first <= fe <= last:
            continue
        def interval(source):
            word = turn[source]
            end = word.get('end_ns')
            require(end is None or end > turn['stamp'], 'expired before selection')
            return [word['ns'], end]
        rows.append(dict(fe=fe, tick=tick, selected=turn['stamp'], slot=slot, y=y, w8=w,
                         w2_epoch=interval('dst'), w8_epoch=interval('src'),
                         outside=not direct.side_slot(y), bad=not valid(w),
                         full=tick in outputs and outputs[tick]['full'],
                         refusal=rejected.get(tick)))
    require([r['fe'] for r in rows] == list(range(first, last+1)), 'incomplete primary window')
    stats = []
    for k in range(4):
        subset = [r for r in rows if r['slot'] % 4 == k]
        stats.append(dict(total=len(subset), outside=sum(r['outside'] for r in subset),
                          bad=sum(r['bad'] for r in subset),
                          both=sum(r['bad'] and r['outside'] for r in subset)))
    return dict(positions=stats, rows=rows)


def sealed(folder, master, seal):
    data = (folder/'seals.sha').read_bytes()
    require(sha256(data).hexdigest() == seal, 'untrusted run')
    pairs = [s.split(maxsplit=1) for s in data.decode().splitlines()]
    names = ['points.log', 'witness.bin', 'receipt.bin', 'inputs.sha', 'boot.sha', 'recipe']
    require([Path(p).name for h, p in pairs] == names and
            all(nlc.digest((folder/names[i]).read_bytes()) == pairs[i][0] for i in (2, 5)),
            'foreign receipt or command')
    hashes = [pairs[i][0] for i in (0, 1, 3, 4)]
    def pins(build, _):
        require(build in TASKS, 'unverified two-signal task')
        return [('frame.bin', TASKS[build]), ('n48.so', PLUGIN), ('timed.py', RUNNER)]
    lines, image, cfg, witness, _ = nef.preview_boot(folder, master, hashes, monitor=MONITOR, pins=pins)
    require([s for s in lines if s.startswith('CARD49 ')] == ['CARD49 '+CARD], 'different initial FAT')
    # The independent owner checkers use the complete raw order. These tags
    # are not CPU pixel stores and removing them never joins DMA intervals.
    lines = [s for s in lines if not s.startswith(('T49 ', 'G49 ', 'L49 ', 'U49 '))]
    return lines, image, cfg, witness


def sessions(witness, receipt, early, count):
    require(len(witness) == 0x6f00 and len(receipt) == 128 and early in (0, 2, 3, 4)
            and count in (25, 100), 'journal bounds')
    signals = struct.unpack('<32I', receipt)
    require(signals[6] == signals[13] == signals[14] == 0 and signals[12] == 2, 'pending or duplicate signal')
    end = 0
    for i, (offset, capacity, command) in enumerate(((0, 9, early*256+7), (9, 102, 1024+count))):
        records = list(struct.iter_unpack('<64I', witness[256*offset:256*(offset+capacity)]))
        state, rows = records[0], records[1:]
        actual, armed = signals[18+2*i:20+2*i]
        if not i and not early:
            require(not (actual or armed or any(map(any, records))), 'unexpected early history')
            continue
        mode, limit = divmod(command, 256)
        n, cause = state[1], state[3]
        require(command == actual == state[0] and state[16] == i+1 and state[15] == armed and
                armed > end and SIGNALS[i]*48//1000 <= armed < state[17] and
                state[18] == 1 and not state[11], 'foreign or overlapping session receipt')
        require(n <= limit and cause in (1, 2, 3, 4) and (cause == 1) == (n == limit)
                and not any(map(any, rows[n+(n < limit):])), 'unexplained capture stop')
        require(state[4] == int(mode == 4 and n > 0) and not state[5] and
                (not state[4] or state[17] >= state[7] >= rows[n-1][20]), 'not closed')
        if n and mode >= 3:
            require(state[8:11] == (256*i+2*n, nef.OK, rows[n-1][46]), 'unsettled NEF')
        else:
            require(not any(state[8:11]), 'unexpected NEF')
        end = state[17]
        yield i, offset, mode, limit, state, rows


def check_directory(fs, file, state, rows, i):
    n = state[1]
    require(n and [tag for tag, args, tick in fs] == ['open47']+['write47']*n+['close47']
            and fs[0][1][:3] == [0xd100fc00+i*32, 0x302, 0x20] and
            fs[0][2] == rows[0][1] and all(args[0] == state[6] for _, args, _ in fs[1:]),
            'wrong session filename pointer, fd or lifecycle')
    packets = list(nlc.packets(file))
    require(len(packets) == n, 'incomplete publication')
    for (_, args, tick), r in zip(fs[1:-1], rows):
        require(args[1:3] == [nef.PACKET, r[13]] and r[1] <= tick <= r[21] and not r[18]
                and r[19] == r[13] and r[14] <= r[15] <= r[16] <= r[17] <= r[20], 'file write')
    return packets


def first_failure(state, rows, selected):
    n = state[1]
    if state[3] == 1:
        require(state[2] == rows[n-1][1], 'last tick')
        return None
    r = rows[n]
    _, y, w = selected[r[1]]
    require(r[:4] == (n+1, r[1], y, w) and not any(r[5:]) and
            (rows[n-1][20] if n else state[15]) <= r[4] <= (state[7] or state[17]), 'unbound refusal')
    skipped = n and r[1] != rows[n-1][1]+1
    cause = 2 if skipped else 3 if not valid(w) else 4 if not direct.side_slot(y) else 0
    require(state[3] == cause and state[2] == (rows[n-1][1] if skipped else r[1]), 'wrong guard')
    return dict(tick=r[1], y=y, w8=w, cause=cause, checked_w2=cause == 4)


def audit(folder, master, seal, model, scene):
    lines, image, cfg, witness = sealed(folder, master, seal)
    build = cfg['build']
    recipe = (folder/'recipe').read_text().split()
    mode, limit, early, horizon = map(int, recipe[1:5])
    require(mode == 4 and len(recipe) == 6 and horizon == cfg['end_at'] == (45 if limit == 100 else 39)
            and lines.count('  VTIME-AT 34.155') == int(bool(early))
            and lines.count('  VTIME-AT 35.475') == 1
            and lines.count(f'  VTIME-AT {horizon-1}.41') == 1, 'command history')
    seen = direct.frames(lines, folder, image, build)
    outputs, generations, planes, _, fs, selected, rejected = seen
    files = direct.root_files(folder/'card.img', nlc=True)
    jobs = nef.transactions(lines)
    for job in jobs:
        _, _, t, a, n, _ = job['out']
        require(lines.count(f'N48 range {t} {int(a, 16)} {n} 0 1') == 1, 'missing encoded store')
    raw, reads = {}, {}
    for line in lines:
        if line.startswith('TP ') and ' raw ' in line:
            _, ns, _, fe = line.split()
            require(int(fe) not in raw, 'duplicate RAW')
            raw[int(fe)] = int(ns)
        if line.startswith('I49 '):
            ns, out, win, calls, size = map(int, line.split()[1:])
            if (out, win) == (54, 2):
                require(ns not in reads, 'duplicate W2 read trace')
                reads[ns] = (calls, size)
    observed = []
    spans = []
    payloads = {}
    markers = [s for s in lines if s.startswith(('N48 cpu ', 'N48 range ', 'R47 run '))]
    receipt = (folder/'receipt.bin').read_bytes()
    for i, offset, mode, target, state, rows in sessions(witness, receipt, early, limit):
        n = state[1]
        first = next(g for g, ns in raw.items() if ns > SIGNALS[i])
        require(generations[selected[rows[0][1]][0]] == first and
                raw[first]*48//1000 > state[15], 'not first post-signal RAW')
        stop = first_failure(state, rows, selected)
        if stop:
            stop['fe'] = generations[selected[stop['tick']][0]]
        clip = files.pop(FILES[i]) if mode == 4 and n else None
        packets = []
        if clip is not None:
            packets = check_directory(fs[:n+2], clip, state, rows, i)
            del fs[:n+2]
            spans.extend(h[1] for h, _ in packets)
            decode = nlc.decoder()
        frames = []
        for j, r in enumerate(rows[:n]):
            tick, y, w = r[1:4]
            require(r[0] == j+1 and selected[tick][1:] == (y, w) and direct.side_slot(y)
                    and valid(w) and tick in outputs and tick not in rejected, 'not a valid turn')
            row = outputs[tick]
            dev = row['dev']
            fe = generations[dev]
            require(row['full'] and row['y'] == y and dev == selected[tick][0] and
                    state[15] < raw[fe]*48//1000 < r[4] <= r[20] <= state[17], 'source mismatch')
            nef.order(r, rows[j-1] if j else None)
            nef.lifetime(markers, offset+j+1, row, r)
            hashes = planes[dev, fe]
            f = dict(row, fe=fe, hashes=hashes, w8=w, request=r[0], raw_ns=raw[fe],
                     w2_read=reads[row['t']], copy_us=(r[7]-r[5])/48, total_us=(r[20]-r[4])/48)
            if mode != 2:
                streams = nef.frame_jobs(jobs, j, r, hashes, cookie_base=256*i)
                f.update(streams=streams, pair_us=(r[46]-r[29])/48, lengths=[r[36], r[52]])
                if packets:
                    require(fe not in payloads, 'reused source')
                    payloads[fe] = nef.decoded(packets[j], r, hashes, streams, decode)
                    f.update(write_us=(r[17]-r[16])/48, span=r[13])
            frames.append(f)
        if mode != 2:
            del jobs[:2*n]
        matched = direct.residency(lines, {r['count']: r for r in frames}, selected)
        for f in frames:
            f['current_w8'] = matched[f['count']]
        timing = direct.cadence(frames, lines, build) if frames else {}
        require(not frames or all(timing.values()), 'not consecutive')
        if stop and state[3] != 2:
            require(stop['fe'] == first+n, 'hidden gap before refusal')
        observed.append(dict(session=i+1, mode=mode, target=target, actual=n, signal=state[15],
            end=state[17], first=first, stop=stop, timing=timing, frames=frames,
            clip_sha256=nlc.digest(clip) if clip else None, size=len(clip) if clip else 0,
            published=len(packets), w8_valid=metrics([valid(f['w8']) for f in frames]),
            w8_current=metrics([f['current_w8'] for f in frames]),
            w2_intact=metrics([True]*n),
            # Count *all* iip_mem_read bytes during this W2 invocation,
            # even non-image fetches. Less than a luma plane rules out a
            # complete pair through that interface; more would require
            # an address-resolved audit, not a positive inference.
            w8_reads=metrics([False]*n) if all(0 <= f['w2_read'][1] < 2014*1130
                                               for f in frames) else None,
            result='PASS' if len(packets) == target else 'FAIL' if mode == 4 else 'control'))
    require(not files and not fs and not jobs, 'foreign file, call or NEF job')
    transfers = [(v[2], int(v[6 if v[2] == 'flush47' else 5], 16))
                 for s in lines if s.startswith('FC ') for v in [s.split()]
                 if v[2] in ('write47', 'drain47', 'flush47') and
                 (v[2] != 'write47' or v[4] == 'd2000000') and
                 int(v[6 if v[2] == 'flush47' else 5], 16) >= 2*518400]
    require(transfers == [(tag, size) for size in spans for tag in ('write47', 'drain47', 'flush47')],
            'unbound transfer')
    if payloads:
        proofs = samples_many(model, scene, folder, payloads, master=master)
        for session in observed:
            if session['published']:
                for f in session['frames']:
                    proof = proofs[f['fe']]
                    require(proof['status'] == proof['spatial'] == 'PASS' and
                            proof['develop'] == f['dev'] and proof['planes'] == f['hashes'] and
                            all(direct.exercised(v['low_nibble']) for v in proof['components'].values()),
                            'unproved samples')
                    f['proof'] = proof
    window = epochs(lines, build, seen)
    return dict(build=build, sessions=observed, window=window, exit=cfg['qemu_exit'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('folder', 'master', 'model', 'scene'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--seal', required=True, help='independently retained SHA-256 of seals.sha')
    print(json.dumps(audit(**vars(parser.parse_args())), sort_keys=True))
