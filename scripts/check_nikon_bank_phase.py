"""Compare observed IIP row publications and AVC bank phases in #101 captures."""
import argparse
from bisect import bisect_left
from collections import Counter
import json
from pathlib import Path

import check_nikon_active as active
import check_nikon_avc_inputs as avc
import check_nikon_handoff as handoff
from check_nikon_cold import require
from relink_nikon_combined import EXPECTED as COMBINED
from relink_nikon_handoff import EXPECTED as HANDOFF


BINARIES = {'color': active.EXPECTED, 'bound': HANDOFF, 'combo': COMBINED}
CYCLE = 24  # Two AVC banks × three slots, jointly with the eight IIP rows.


def snapshots(lines, takes):
    """Keep earlier MMIO values, separate from the last word used by each take."""
    iip, previous, prior_take = {}, {}, {}
    slots, result = {}, {}
    for line in lines:
        if line.startswith('RS set '):
            _, _, _, offset, _, word = line.split()
            row, register = divmod(int(offset, 16)-avc.RING_BASE, avc.ROW_SIZE)
            if register == 4:
                previous[row] = iip.get(row)
                iip[row] = int(word, 16)
        elif line.startswith('TP '):
            r = line.split()
            if r[2:4] == ['slot', '1084']:
                slots[int(r[4])] = int(r[1]), int(r[5])
        elif line.startswith('RS take '):
            r = line.split()
            if r[3] == '0':
                stamp, row = int(r[2]), int(r[5])
                w1 = takes[stamp]['W1']
                require(iip.get(row) == (w1['value'] if w1 else None), 'IIP snapshot disagrees with take')
                result[stamp] = dict(iip=iip.copy(), slots=slots.copy(), previous_set=previous.get(row),
                                     previous_take=prior_take.get(row))
                prior_take[row] = iip.get(row)
    return result


def resident_y(entry, slots):
    pair = [slots.get(entry['slot']+j) for j in range(2)]
    if all(pair) and [word[0] for word in pair] == entry['program_ns']:
        require(tuple(word[1] for word in pair) == tuple(int(v, 16) for v in entry['pair']),
                'different slot words at take')
        return pair[0][1]
    return None


def compare_candidates(take, state, bank, following, slot_index):
    """Evaluate only words actually present at the IIP take; comparisons may overlap."""
    slot = bank[slot_index]
    target = int(slot['pair'][0], 16)
    original = state['iip'].get(take['row'])
    require(original is not None, 'W1 word missing for selected IIP row')
    opposite = (slot['slot']+32) % 64
    y = state['slots'].get(opposite)
    c = state['slots'].get(opposite+1)
    complete = y is not None and c is not None and c[1]-y[1] == 0x1ffe00

    def equal(word, expected):
        return word == expected if word is not None else None

    return dict(
        opposite_live=equal(y[1] if complete else None, original),
        next_group_live=equal(resident_y(following[slot_index], state['slots']), original),
        next_group_prev_slot=equal(resident_y(following[(slot_index-1) % 3], state['slots']), original),
        next_group_next_slot=equal(resident_y(following[(slot_index+1) % 3], state['slots']), original),
        active_prev_slot=equal(resident_y(bank[(slot_index-1) % 3], state['slots']), original),
        active_next_slot=equal(resident_y(bank[(slot_index+1) % 3], state['slots']), original),
        prev_same_row_set=equal(state['previous_set'], target),
        prev_same_row_take=equal(state['previous_take'], target),
        prev_iip_row=equal(state['iip'].get((take['row']-1) % avc.ROW_COUNT), target),
        next_iip_row=equal(state['iip'].get((take['row']+1) % avc.ROW_COUNT), target),
    )


def phase_report(frames):
    """Retain complete and partial cycles, and distinguish mixed W1/joint outcomes."""
    by_phase, w1 = {}, {}
    cycles = []
    for offset in range(0, len(frames), CYCLE):
        chunk = frames[offset:offset+CYCLE]
        classes = Counter(r['class'] for r in chunk)
        distinct = {r['phase'] for r in chunk if r['phase'] is not None}
        cycles.append(dict(first=offset+1, samples=len(chunk), phases=len(distinct), classes=classes))
        for r in chunk:
            if r['phase'] is not None:
                by_phase.setdefault(r['phase'], Counter())[r['class']] += 1
                w1.setdefault(r['phase'], Counter())['match' if r['w1_match'] else 'miss'] += 1
    return dict(cycles=cycles, by_phase=by_phase, w1_by_phase=w1,
                mixed_w1=sorted(k for k, counts in w1.items() if len(counts) > 1),
                mixed_joint=sorted(k for k, counts in by_phase.items() if len(counts) > 1))


def predict_phase(reference, observations):
    """Train on one complete cycle and never re-fit on a later or other boot."""
    first_cycle = {f['phase']: f for f in reference[:CYCLE]}
    require(len(first_cycle) == CYCLE and None not in first_cycle, 'incomplete first joint cycle')
    eligible = [f for f in observations if f['phase'] in first_cycle]
    return dict(eligible=len(eligible),
                w1_errors=[f['sample'] for f in eligible if f['w1_match'] != first_cycle[f['phase']]['w1_match']],
                joint_errors=[f['sample'] for f in eligible if f['class'] != first_cycle[f['phase']]['class']])


def observations(lines, takes, writes, banks, frames, times, jobs, resolved):
    state = snapshots(lines, takes)
    ticks = [int(r[1]) for line in lines if line.startswith('TP ') and (r := line.split())[2] == 'iip']
    targets = avc.histories(writes, {p['pair'] for bank in banks for p in bank})
    write_at = {w['time']: w for w in writes}
    generation_at_take = {r[0]: gen for gen, r in resolved.items()}
    samples = []
    for i, frame in enumerate(frames):
        group, index = divmod(i, 3)
        bank = banks[group]
        slot = bank[index]
        sync = frame['sync_ns']
        tick = ticks[bisect_left(ticks, sync)-1]
        take = takes.get(tick)
        take_write = write_at.get(tick)
        require(tick < sync and (take is not None or take_write is None), 'unwitnessed W1 take')
        target = slot['pair']
        window = avc.surface(target, targets[target], writes, sync)
        require((window['state'] == 'w1') == ('develop' in frame) and
                (window['state'] != 'w1' or window['dev'] == frame['develop']), 'read/resident W1 mismatch')
        after = window['next_overlap_ns']
        ack = slot['bank_ack_ns']
        read_index = window['writer']
        y = int(target[0], 16)
        w1_match = take is not None and take['W1'] is not None and take['W1']['value'] == y
        generation = generation_at_take.get(tick)
        w8_match = None
        if generation is not None:
            original_w8 = resolved[generation][2]
            w8_match = any(w['y'] == original_w8 for w in jobs[generation]['stores'])
        if take_write is None:
            dma = 'no_w1'
        elif tuple(take_write['pair']) != target:
            dma = 'other_pair'
        elif read_index is not None and writes[read_index] is take_write:
            dma = 'current_target'
        else:
            dma = 'target_overwritten'
        outcome = ('both_ok' if w1_match and w8_match else
                   'w8_only' if w1_match else 'w1_only' if w8_match else 'both_differ')
        phase = None if take is None else f'{slot["slot"]//32}:{index}:{take["row"]}'
        samples.append(dict(
            sample=i+1, take_ns=tick, sync_ns=sync, ack_ns=ack,
            phase=phase, w1_match=w1_match, w8_match=w8_match, dma=dma,
            original_y=take['W1']['value'] if take is not None and take['W1'] else None, target_y=y,
            target_programmed_at_take=take is not None and resident_y(slot, state[tick]['slots']) is not None,
            **{'class': outcome if w8_match is not None else 'unobserved_w8'},
            candidates=compare_candidates(take, state[tick], bank, banks[group+1], index)
            if take is not None else {},
            next_overlap_ns=after, after_read_before_ack=after is not None and after < ack,
            read_lag_ns=window.get('age_ns'), frame_status=frame['status'],
            drain=generation is not None and jobs[generation]['time'] > times['finished'],
        ))
    return samples


def tally(frames):
    misses = [f for f in frames if not f['w1_match']]
    tests = {}
    for f in misses:
        for name, result in f['candidates'].items():
            tests.setdefault(name, Counter())['unobserved' if result is None else 'hit' if result else 'miss'] += 1
    phase_gap = {}
    for label, scope in (('matched', (f for f in frames if f['w1_match'])), ('mismatched', misses)):
        gaps = [f['sync_ns']-f['take_ns'] for f in scope if f['phase'] is not None]
        if gaps:
            phase_gap[label] = [min(gaps), max(gaps)]
    return dict(classes=Counter(f['class'] for f in frames), mismatches=len(misses), on_miss=tests,
                target_late_program_count=sum(not f['target_programmed_at_take'] for f in frames),
                dma=Counter(f['dma'] for f in frames), dma_on_miss=Counter(f['dma'] for f in misses),
                take_to_sync_ns=phase_gap,
                overlap_after_read_before_ack=sum(f['after_read_before_ack'] for f in frames),
                drain=Counter(f['class'] for f in frames if f['drain']))


def analyze(capture, arm, reference=None):
    cfg, lines, jobs, writes, banks, nals, times, _, _ = active.evidence(capture, BINARIES[arm])
    require(arm != 'color' or not any(s.startswith(('AC bind ', 'WB ')) for s in lines),
            'color control has an intervention')
    mode = 'color' if arm == 'color' else 'handoff'
    active.profile_history(lines, {j['raw']: j for j in jobs.values()}, mode)
    dest = None if arm == 'color' else handoff.bindings(lines, banks, nals)
    frames = active.chain(lines, jobs, writes, banks, nals, mode, times, dest)
    if dest is not None:
        active.continuity(frames)
        handoff.check_pairs(dest, frames)
    takes = avc.row_sources(lines)
    resolved, _, _ = active.rows(lines, jobs, writes, mode, dest)
    details = observations(lines, takes, writes, banks, frames, times, jobs, resolved)
    summary = tally(details)
    summary['early_refills'] = sum(min(p['program_ns'][0] for p in bank) <= old[0]['bank_ack_ns']
                                   for old, bank in zip(banks, banks[2:]))
    summary['startup_takes_after_accept'] = sum(times['accepted'] < ns < details[0]['take_ns'] for ns in takes)
    summary['post_roll_takes'] = sum(ns > details[-1]['take_ns'] for ns in takes)
    log_sha256 = active.digest(capture.with_suffix('.log').read_bytes())
    report = dict(build=cfg['build'], arm=arm, log_sha256=log_sha256,
                  summary=summary, phase=phase_report(details), samples=details,
                  repeat=predict_phase(details, details[CYCLE:]))
    if reference is not None:
        control = json.loads(reference.read_text())
        require(control['build'] == cfg['build'] and control['log_sha256'] != log_sha256,
                'reference must be a distinct same-build capture')
        report['transfer'] = dict(reference_log_sha256=control['log_sha256'],
                                  **predict_phase(control['samples'], details))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--arm', choices=BINARIES, required=True)
    parser.add_argument('--reference', type=Path, help='report of a distinct same-build run')
    print(json.dumps(analyze(**vars(parser.parse_args())), indent=2, sort_keys=True))
