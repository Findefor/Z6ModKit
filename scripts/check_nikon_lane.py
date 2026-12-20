"""One marked cold guest: native lane request through the W8 and IIP format writers."""
import argparse
import json
from pathlib import Path
from typing import NamedTuple

from avc_w8_retire import SITES as POOL
from check_nikon_cold import require
from check_nikon_fidelity import envelope
from check_nikon_output import SITES
import check_nikon_w8_transition as transition
from run_nikon_ddc import request


# Caller LR and BL return (Thumb), not offsets into either master.
CALLERS = {'C1.70': (0x10543dbb, 0x10623409), 'C1.62': (0x10540243, 0x106238b9)}
LENGTH = dict(request=4, decision=4, wait=5, issue=4, api=5, callback=3, packet=4,
              update=3, template=6, stored=2, copy=4, copied=2, snapshot=7,
              bridge=9, gate=7, pool=6, desc=10, transfer=7, pack=2, commit=15, bus=13)


class Event(NamedTuple):
    tag: str
    args: tuple
    low: int
    high: int


def events(lines):
    """Bracket TCG helpers with guest clocks. Only the bus callback has exact time."""
    rows, clock, pending = [], 0, []
    for line in lines:
        if line in ('z6ii: EMU_PAUSE_AT: pausing at virtual 34000 ms',
                    'z6ii: EMU_PAUSE_AT: pausing at virtual 48000 ms'):
            line = 'TP '+line.split()[-2]+'000000'
        if not line.startswith(('LN ', 'TP ')):
            continue
        parts = line.split()
        bus = parts[:2] == ['LN', 'bus']
        if bus or parts[0] == 'TP':
            now = int(parts[2 if bus else 1])
            require(now >= clock, 'backwards virtual clock')
            rows.extend(Event(tag, args, clock, now) for tag, args in pending)
            pending.clear()
            clock = now
            if not bus:
                continue
        tag = parts[1]
        args = tuple(int(s, 16) for s in parts[3:])
        require(len(args) == LENGTH.get(tag), 'bad lane event: '+tag)
        if bus:
            rows.append(Event(tag, args, clock, clock))
        else:
            if tag == 'transfer' and parts[2] == '1':
                tag = 'refill'  # CPU1 recycling is not the CPU0 initial commit.
            require(int(parts[2], 16) == int(tag in ('callback', 'pack', 'commit', 'refill')), 'wrong lane CPU: '+tag)
            pending.append((tag, args))
    require(not pending, 'unbounded tail of lane trace')
    return rows


def producer(rows, build):
    """One outstanding mask-2 enable, checked separately from startup mask 1 and clear."""
    s = SITES[build]
    lr, ret = CALLERS[build]
    tags = 'api request decision callback packet update template api callback packet update template stored ' \
           'request decision wait wait issue api callback packet update template stored'
    indexes = [i for i, e in enumerate(rows) if e.tag in tags.split()]
    require([rows[i].tag for i in indexes] == tags.split(), 'missing, reordered or ambiguous producer')
    a = [rows[i].args for i in indexes]
    for group, enabled, mask in ((3, 1, 1), (8, 0, 2), (19, 1, 2)):
        cb, msg, update = a[group:group+3]
        entry = s.enable if enabled else s.disable
        require(cb[1] and msg[1] and cb == (enabled, cb[1], mask)
                and msg == (enabled, msg[1], entry | 1, mask)
                and update == (entry + (0xc1 if enabled else 0x53), mask, enabled),
                'callback, packet or update mismatch')
    require(a[0] == (1, ret+0x72, 1, 0, 0) and a[1] == (ret+0x78, 1, 1, a[1][3])
            and a[2] == (0, 1, 1, a[1][3]-16) and a[6] == (8, s.template, 1, 1, 0, 1)
            and a[7] == (0, ret+0x3c, 0, 1, 0) and a[11] == (10, s.template, 2, 0, 1, 1)
            and a[12] == (s.template, 1), 'startup mask/clear mismatch')
    sp = a[13][3]-16
    require(a[13] == (lr, 1, 1, sp+16) and a[14] == (1, 1, 1, sp)
            and a[15] == (27, 2, 0, sp, lr) and a[16] == (28, 1, a[16][2], sp, lr)
            and a[17] == (0, 1, 0, sp) and a[18] == (1, ret, 0, 1, 0), 'unbound native request')
    require(a[22] == (9, s.template, 2, 1, 1, 5) and a[23] == (s.template, 5), 'unconfirmed bit store')
    return dict(zip(('clear', 'request', 'enter', 'leave', 'issue', 'store', 'stored'),
                    (indexes[i] for i in (12, 13, 15, 16, 17, 22, 23))))


def previous(rows, end, predicate):
    for i in range(end-1, -1, -1):
        if predicate(rows[i]):
            return i
    raise ValueError('missing preceding producer')


def source(rows, end, cfg, signature, address):
    """Follow latest observed writes to the actual configuration, not equal flags elsewhere."""
    trail = [cfg]
    while True:
        i = previous(rows, end, lambda r:
                     (r.tag == 'bridge' and r.args[1] == cfg)
                     or (r.tag in ('copy', 'copied') and r.args[0] == cfg+0xac)
                     or (r.tag == 'snapshot' and r.args[1] == cfg))
        if rows[i].tag != 'bridge':
            break
        before, after = rows[i-1:i+1]
        src = after.args[2]
        require(before.tag == 'bridge' and before.args == (29, cfg, src, 0x2f90, *signature)
                and after.args == (30, cfg, src, after.args[3], *signature)
                and src != cfg and len(trail) < 3, 'incomplete config relocation')
        end, cfg = i-1, src
        trail.append(cfg)
    require(i >= 3 and [(r.tag, r.args) for r in rows[i-3:i+1]] == [
        ('copy', (cfg+0xac, address, 0x428, signature[0])),
        ('copied', (cfg+0xac, signature[0])),
        ('snapshot', (13, cfg, *signature)), ('snapshot', (14, cfg, *signature))],
        'no contiguous template, copy, pre/post-filter snapshot')
    return i-3, list(reversed(trail))


def channel(rows, i, build, flags, depth, *, previous_bus=None):
    """Walk one channel-8 write backwards, including the native descriptor-list staging."""
    words = rows[i].args
    wide = flags == 5 and depth == 0
    pitch = 3024 if wide else 2016
    require(words == (0x9010001 if wide else 0x9000201, 0x15500, 0, 0, pitch, pitch, 0, 0,
                      0x46a07de, 0, 1130*pitch, 0, 0), 'unexpected channel 8 words')
    j = i-1
    while j >= 0 and rows[j].tag == 'commit':
        j -= 1
    require(j >= 1 and j < i-1 and rows[j].tag == 'pack' and rows[j-1].tag == 'desc',
            'channel 8 missing pack or intent')
    node, window = rows[j].args
    require(node and window and all(r.args == (node, 0x20100000, *words) for r in rows[j+1:i]),
            'different channel 8 node or bus data')
    kind, ptr, win, *d = rows[j-1].args
    y, c = d[-2:]
    require(kind == 18 and win == window and y and c == y + pitch*1130
            and d[:5] == [(pitch << 16) | (0x201 if wide else 2), (2014 << 16) | pitch,
                          0x07de046a, 0x4046a, 4], 'incorrect IIP descriptor or geometry')
    k = previous(rows, j-1, lambda r: r.tag in ('transfer', 'refill') and r.args[2] == ptr-24)
    obj = rows[k].args[1]
    require(rows[k].tag == 'transfer' and rows[k].args == (21, obj, ptr-24, POOL[build].copy | 1, d[0], y, c), 'wrong staged W8')
    n = previous(rows, k, lambda r: (r.tag == 'desc' and r.args[1] == obj+24)
                 or (r.tag == 'gate' and r.args[0] == obj))
    require(rows[n].tag == 'desc' and rows[n].args == (17, obj+24, 26, *d)
            and n > 0 and rows[n-1].tag == 'gate', 'stale or different constructor return')
    cfg = rows[n-1].args[2]
    require(rows[n-1].args == (obj, 26, cfg, 0, flags, depth, 0x4040104), 'wrong live gate')
    pool = previous(rows, n-1, lambda r: r.tag == 'pool')
    frame, mode, _, _, _, _ = rows[pool].args
    require(frame and mode == (11 if wide else 10), 'wrong pool epoch')
    copy, trail = source(rows, n-1, cfg, (flags, 0, depth, 0x4040104, 1080), SITES[build].template)
    require(len(trail) == 3, 'missing a config relocation')
    if copy < pool:
        require(rows[pool].args[2:] == (cfg, flags, depth, 0x4040104), 'missing pool config handoff')
    elif previous_bus is not None and pool < previous_bus < copy and rows[pool].args[3] == flags:
        # A pool belongs to its original configuration. The new snapshot
        # may live in a different slot, with a separately verified gate.
        original = channel(rows, previous_bus, build, flags, depth)
        require(original['copy'] < pool < original['gate']
                and rows[previous_bus].tag == 'bus' and rows[previous_bus].args == words
                and (cfg == rows[pool].args[2] or
                     (original['y'], original['c']) == (hex(y), hex(c))),
                'different pool or commit format')
    else:
        require(flags == 5 and depth == 1 and rows[pool].args[2:] == (cfg, 1, 1, 0x4040104),
                'only the 8-bit control may reuse a narrow pool')
    return dict(flags=flags, depth=depth, pitch=pitch, mode=mode, reused_pool=pool < copy,
                trail=list(map(hex, trail)),
                object=hex(obj), staged=hex(ptr-24), y=hex(y), c=hex(c), attempts=i-j-1,
                copy=copy, gate=n-1, bus_ns=rows[i].low)


def trace(rows, build, recording, depth):
    p = producer(rows, build)
    buses = [i for i, r in enumerate(rows) if r.tag == 'bus' and r.args[8] == 0x46a07de]
    require(len(buses) == 1+int(recording), 'wrong FHD bus coverage')
    channels = []
    for i, flags in zip(buses, [1, 5] if recording else [5]):
        link = channel(rows, i, build, flags, depth)
        begin = link.pop('copy')
        gate = link.pop('gate')
        require((p['enter'] < begin < gate < i < p['leave']) if flags == 1
                else (p['stored'] < begin < gate < i), 'stale snapshot or wrong phase')
        link.update(copy_ns=rows[begin][2:], gate_ns=rows[gate][2:])
        channels.append(link)
    return dict(bounds_ns={k: rows[i][2:] for k, i in p.items()}, channels=channels)


def capture(directory, master, baseline=None):
    state = transition.capture(directory, master)
    cfg, folder, lines = envelope(directory/'replay', directory.with_suffix('.log'))
    require(state['binary'] == transition.LANE_ELF and state['observer'] == 'state'
            and state['bars'] == '1' and state['dump_w1'], 'not the lane observer')
    depth = int(state['settings'] == list(map(list, request(1, 8, 'off'))))
    arm = cfg['medium'], cfg['schedule']
    recording = arm == ('record', 'normal')
    require(recording or (not depth and arm in (('absent', 'normal'), ('record', 'preview'))),
            'unchecked contrast')
    lane = trace(events(lines), state['build'], recording, depth)
    bounds, channels = lane['bounds_ns'], lane['channels']
    if recording:
        transition.verify_recording_state(state, depth)
        if not depth:
            transition.verify_post_stop(state)
        require(state['movie'] and state['upper_request'] and state['avc_end']
                and bounds['enter'][1] < state['start']['time_ns'] < state['stop']['time_ns']
                < state['avc_end']['time_ns'] < bounds['leave'][0]
                and channels[0]['bus_ns'] < state['start']['time_ns']
                and state['record_stores'].keys() == {2016} and state['phase_counts']['record'].keys() == {2016}, 'wrong native recording phase')
    else:
        require(not any(state[k] for k in ('start', 'stop', 'avc_end', 'upper_request', 'movie'))
                and any(r['tag'] == 'handler' and r['state']['report'] == [1, 18] for r in state['timeline'])
                and any(r['tag'] == 'selector' and r['state']['value'] == depth for r in state['timeline']),
                'unexpected recording or missing HDMI state')
    jobs, stores, _, _ = transition.pitch_witness(lines, False)
    for idx, ch in enumerate(channels):
        until = channels[idx+1]['bus_ns'] if idx+1 < len(channels) else 2**64
        match = next((s for s in stores if ch['bus_ns'] <= s['time_ns'] < until
                      and s['pitch'] == ch['pitch'] and s['rows'] == [1130, 565]
                      and int(s['y'], 16) == int(ch['y'], 16) and int(s['c'], 16) == int(ch['c'], 16)), None)
        require(match and any(j['develop'] == match['develop'] and j['time_ns'] >= ch['bus_ns']
                              for j in jobs), 'no corresponding W8 job and full store')
        ch['store'] = match
    require(set(state['job_count']) == {c['pitch'] for c in channels}, 'unexpected FHD pitch')
    if baseline:
        control = transition.capture(baseline, master)
        require(control['binary'] == 'bf7d0e2dd8a624f0c53dbf3acff18011e93f180e7bbe999e3fcdcf283a8de5ae'
                and all(control[k] == v for k, v in state.items() if k not in ('binary', 'log_sha256', 'host')),
                'different baseline state, geometry or timeline')
        _, old, ref = envelope(baseline/'replay', baseline.with_suffix('.log'))
        require([r for r in lines if r.startswith(('TP ', 'VF ', 'BY '))] ==
                [r for r in ref if r.startswith(('TP ', 'VF ', 'BY '))]
                and sorted(f.read_bytes() for f in folder.glob('*.MOV')) ==
                sorted(f.read_bytes() for f in old.glob('*.MOV')), 'observer changed frame or movie trace')
        lane['baseline'] = control['log_sha256']
    return dict(lane=lane, **state)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--master', type=Path, required=True)
    parser.add_argument('--baseline', type=Path)
    args = parser.parse_args()
    print(json.dumps(capture(args.capture, args.master, args.baseline), indent=2))
