"""Join baseline AVC IDRs to the passive W1/W8 ledger in one guest boot.

Run observe once on the complete unfiltered record case. Pass that observer
to analyze for each independently bounded recording. No CPU event is inferred
from address reuse, a previous recording, or the diagnostic per-input runs.
"""
from bisect import bisect_right
from dataclasses import dataclass
from itertools import islice

from check_nikon_menu_media import guard_limit
import check_nikon_ownership44 as ownership
import check_nikon_quartet44 as quartet
import check_nikon_session as session
from check_nikon_cold import require
from check_nikon_packet_order import inlet, match_descriptors, controller, sites, witnesses, Ledger


PASSIVE = ('LE ', 'LS ', 'FC ', 'RU ')


@dataclass(frozen=True)
class Observer:
    build: str
    raw: list
    evidence: object


def observe(raw, build, image):
    """The caller authenticates the raw boot log and the original master."""
    require(build in ('C1.70', 'C1.62') and raw and raw[0] == f'Case: {build} record'
            and sum(s.startswith('Case: ') for s in raw) == 1
            and raw.count('  VTIME-END') == 1, 'wrong or interrupted record case')
    quartet.supply.verify_master(image, build)
    present = {s[:3] for s in raw if s.startswith(PASSIVE)}
    require(not present or present == set(PASSIVE), 'incomplete passive observer')
    return Observer(build, raw, quartet.observe(raw, build, image) if present else None)


def bind_section(measure, lines, history):
    """Require the exact projection, including the sensor prefix of this same boot."""
    require(lines and len(history) >= len(lines) and history[-len(lines):] == lines,
            'missing current section')
    projected = (s for s in measure.raw if not s.startswith(PASSIVE))
    prefix = []
    prefix_len = len(history)-len(lines)
    for line in projected:
        if len(prefix) == prefix_len and line == lines[0]:
            break
        if not (line.startswith(('TP ', 'PX ', 'VF ')) and line.split()[2] in ('sync', 'read', 'nal')):
            prefix.append(line)
    else:
        raise ValueError('missing section in record case')
    require(prefix == history[:-len(lines)]
            and list(islice(projected, len(lines)-1)) == lines[1:], 'foreign section or sensor history')


def verdict(owner):
    """Descriptor lifetime, live command and W1 rotation are separate from pixel credit."""
    if owner is None:
        return dict(copy='BLOCKED', live='BLOCKED', w1_rotation='BLOCKED')
    successor = owner['next_rotation']
    rotation = 'BLOCKED' if successor is None else 'PASS' if successor > owner['ack'] else 'FAIL'
    w8 = owner['w8']
    if not w8:
        return dict(copy='BLOCKED', live='BLOCKED', w1_rotation=rotation)
    intact = w8['disposition'] == 'intact' and w8['same_word'] and w8['same_store']
    return dict(copy='PASS' if intact else 'FAIL', live='PASS' if w8['selected'] else 'FAIL',
                w1_rotation=rotation)


def assessment(packets):
    """Distinguish a measured failure from a missing CPU join."""
    values = {p[k] for p in packets for k in ('copy', 'live', 'w1_rotation')}
    complete = bool(packets) and 'BLOCKED' not in values
    status = 'FAIL' if 'FAIL' in values else 'PASS' if complete else 'BLOCKED'
    return dict(status='PASS' if complete else 'BLOCKED', ownership=status)


def bind_builders(lines, entries, i):
    """Reconstruct FIFO and descriptor state for High, including the late pop race.

    A new recording can start with old descriptors. They are never used as
    inputs: both banks must be rebuilt from this section's successful pops.
    An enqueue snapshot can already reflect the immediately following pop.
    Accept that observation only if the next witnessed pop reproduces it.
    """
    tags = {sites(i)[name]: name for name in ('offer', 'pop', 'encode', 'reuse')}
    steps = dict(entries)
    for hit in witnesses(lines, tags):
        if hit['tag'] in tags.values():
            steps[hit['pos']] = hit
    fifo = Ledger()
    initial = next(iter(entries.values()))['groups']
    banks = list(initial)
    batches, popped, races = [], [], []
    pending = None
    for pos, item in sorted(steps.items()):
        if pos in entries:
            require(pending is None and item['groups'] == banks, 'descriptor snapshot disagreement')
            expected = fifo.ring+[fifo.offered % 30, fifo.taken % 30]
            if item['ring'] != expected:
                pending = item
            else:
                fifo.accept(item)
            continue
        r, tag = item['regs'], item['tag']
        require(item['cpu'] == 1 and tag != 'reuse' and (pending is None or tag == 'pop'),
                'foreign CPU, fallback or unresolved ring snapshot')
        state = controller(lines, item, i)
        if tag == 'offer':
            require(r[2] == (0xc1d41ca8, 0xc1d3f228)[i] and r[14] == (0x104a43e7, 0x104a3517)[i],
                    'foreign adapter')
            fifo.transfer(r[1], r[3])
        elif tag == 'pop':
            require(r[4] == 1 and r[7] == len(popped) and item['ptr'] == r[13]+0x30
                    and r[14] == (0x103deb65, 0x103ddc8d)[i], 'failed or misplaced pop')
            fifo.pop(r[4], item['data'])
            popped.append((r[13], fifo.items[fifo.taken-1]))
            if pending is not None:
                # The read cursor can advance before the last words are cleared.
                # Preserve the snapshot; compare its exact prefix/suffix against
                # the completed pop without turning it into an atomic state.
                offset = 5*(fifo.taken % 30)
                ring = pending['ring']
                require(ring[-2:] == [fifo.offered % 30, fifo.taken % 30]
                        and ring[:offset] == fifo.ring[:offset]
                        and ring[offset+5:-2] == fifo.ring[offset+5:]
                        and pending['ordinal'] == len(fifo.items)+1, 'different interleaved ring')
                partial = ring[offset:offset+5]
                cleared = [n for n in range(6) if partial == [0]*n+item['data'][n:]]
                require(len(cleared) == 1, 'different or ambiguous popped words')
                fifo.items.append(pending)
                require(fifo.balance()[0] <= 60, 'outer overflow')
                races.append(dict(q=pending['q'], pop=fifo.taken, cleared=cleared[0]))
                pending = None
        else:
            data = item['data']
            require(r[:3] == [3110400, 1920, 3] and item['ptr'] == r[3] == r[13]+4
                    and len(data) == 9 and len(popped) == 3 and all(sp == r[13] for sp, _ in popped),
                    'incomplete descriptor')
            ordered = match_descriptors([entry for _, entry in popped], data)
            bank, other, count = state[-3:]
            require(bank == len(batches)%2 and other == int(bool(batches) and not bank)
                    and count == fifo.taken-3, 'wrong controller bank or count')
            banks[bank] = [3]+data+[0]
            batches.append((pos, bank, ordered))
            popped.clear()
    require(pending is None and not popped and fifo.offered == len(fifo.items), 'incomplete FIFO')
    return batches, races, initial


def analyze(lines, rows, events, build, result, history, *, measure):
    """Associate only real PX reads with queue episodes, not DI taps or P_SKIP."""
    require(measure.build == build and result.get('build', build) == build, 'foreign build')
    bind_section(measure, lines, history)
    if result['media']['status'] != 'PASS':
        return dict(status='BLOCKED', ownership='BLOCKED', reason='no closed file', packets=[])
    reg, times = result['registration'], result['times']
    jobs, writes, reads, nals = session.fidelity.traffic(history, False, long_session=True, unbound=[])
    session.audit.stable_inputs(history, writes, reads)
    taps, loads = session.media.trace(lines, nals, False)
    banks, _ = session.media.avc.inputs.batches(lines, build, events, nals, True)
    i = int(build == 'C1.62')
    entries = inlet(lines, events, rows, build, i, end_ns=guard_limit(rows))
    require(all(v['enqueue'] < reg['release'] for v in entries.values()), 'enqueue after release')
    builders, races, initial = bind_builders(lines, entries, i)
    if len(history) == len(lines):
        require(not any(any(group) for group in initial), 'nonempty initial descriptor banks')
    require(len(builders) == len(banks), 'missing descriptor batches')
    for index, ((_, bank, ordered), slots) in enumerate(zip(builders, banks)):
        require(bank == index % 2 and [v['q'] for v in ordered] == [s['enqueue'] for s in slots],
                'descriptor and live bank differ')
    by_queue = {p['q']: p for p in entries.values()}
    turns = ownership.rows_for_job(history, reg, build, jobs, writes)
    clocks = [t['ns'] for t in turns]
    completed = {t['ns']: t for t in turns if t['completed']}
    sources = result['sources']
    require(sources and [s['index'] for s in sources] == sorted(reads) == sorted(loads)
            and [s['index']+1 for s in sources] == result['media']['idrs'], 'missing or extra IDR')
    offset = bisect_right(clocks, reads[0]['time'])-3
    require(offset >= 0, 'not enough IIP history')
    packets = []
    for source in sources:
        k = source['index']
        read = reads[k]
        sample = result['timeline'][k]
        slot = banks[k//3][k%3]
        packet = by_queue[slot['enqueue']]
        require(sample['kind'] == 'I_PCM' and sample['sample'] == sample['source_read'] == k+1
                and sample['slice'] == nals[k][1] and source['digest'] == taps[k][6]
                and sample['ns'] == read['time'] == source['load']
                and times['start'] < read['time']
                and (read['time'] < times['key'] or
                     (not source['verified'] and result['worker'].get('after_key') == [k+1]
                      and times['stop'] < packet['enqueue']))
                and reg['publish'] < packet['refresh'] < packet['enqueue'] < read['time'] < reg['release']
                and slot['slot'] == read['slot'] and tuple(read['pair']) == slot['pair']
                and packet['pair'] == [int(x, 16) for x in slot['pair']]
                and slot['program_ns'] == [p[0] for p in read['programmed']]
                and read['time'] < slot['bank_ack_ns'] and source['writer'] == read['writer']
                and source.get('packet', packet['q']) == packet['q'], 'detached IDR, queue or DI')
        target = turns[offset+packet['q']-1]
        require(target['job9'] and target['ns'] < read['time'], 'missing chronological turn')
        actual = None
        if read['writer'] is not None:
            w = writes[read['writer']]
            require(w['time'] == source['w1'] and w['develop'] == source['dev']
                    and w['planes'] == read['planes'] and w['pair'] == read['pair'], 'wrong W1 bytes')
            actual = completed.get(w['time'])
            if actual is None:
                require(w['time'] < reg['f1'] and not source['verified'], 'foreign W1 episode')
            else:
                require(actual['w1'][1] == read['pair'][0] and actual['dev'] == w['develop'],
                        'different completed W1')
        if source['verified']:
            require(actual and actual['status'] == 'matched_scope'
                    and actual['fe'] == source['raw'] == read['generation'], 'missing verified writer')
        packet = dict(packet, pair=read['pair'], load=read['time'], ack=slot['bank_ack_ns'])
        owner = measure.evidence(packet, target, int(reg['job'], 16)) if measure.evidence else None
        packets.append(dict(sample=k+1, q=packet['q'], load=read['time'], shown=source['shown'],
                            target_turn=target['turn'], relative_row=target['row']%4,
                            consumed_turn=actual['turn'] if actual else None, same_write=actual is target,
                            same=source['verified'] and actual is target, verified=source['verified'],
                            status=source.get('status', 'verified'), raw=source['raw'],
                            latest=source['verified'] and source['raw'] == read['latest_raw'],
                            last_w1=read['writer'] is not None and read['writer'] == read['write_index'],
                            owner=owner, **verdict(owner)))
    return dict(**assessment(packets), packets=packets, build=build, registration=reg, times=times,
                initial_groups=initial, pop_interleavings=races)
