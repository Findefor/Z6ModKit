"""Bound the observed lifetime of one W1 Y/C pair in each marked model trace."""

import argparse
import json
from pathlib import Path

from check_nikon_cold import require
import check_nikon_fidelity as fidelity
from check_nikon_owner import receipt
import check_nikon_w1_next as history
from check_nikon_w1_route import publication
from check_w8_pixel_audit import plane_ranges
from check_w8_row_selection import program

DRAIN_LR = {'C1.70': 0x102CE109, 'C1.62': 0x102CDD55}
OBSERVERS = ('5a752e4011d021363ebf0618e7637c9cbe898610be519dc8897cc56ac3123dbe',
             '4df1371ea28149b5d0a447b63e746f4daf953995f15d9754dbe07c9f2e0335f9')


def overlaps(a, b):
    shape = (1920, 1080, 1920, 1920)
    return any(lo < other_hi and other_lo < hi
               for lo, hi in plane_ranges(*a, *shape)
               for other_lo, other_hi in plane_ranges(*b, *shape))


def plane_epoch(writes, reads, index):
    """Use actual plane writes, including partial aliases, not row notifications."""
    read = reads[index]
    pair, when = read['pair'], read['time']
    writer = writes[read['writer']]
    require(all(a['time'] < b['time'] for a, b in zip(writes, writes[1:])), 'ambiguous W1 clock')
    traffic = [w for w in writes if overlaps(pair, w['pair'])]
    prior = [w for w in traffic if w['time'] < when]
    later = [w for w in traffic if w['time'] >= when]
    require(prior and prior[-1] == writer and writer['status'] == 'matched_scope' and
            read['generation'] is not None and writer['marker'] == read['generation'] and
            writer['pair'] == pair and writer['planes'] == read['planes'], 'different loaded generation')
    require(later and later[0]['time'] > when, 'no ordered subsequent write')
    overwrite = later[0]
    require(overwrite['pair'] == pair and all(a != b for a, b in zip(overwrite['planes'], read['planes'])),
            'first overlap is not a changed write to both selected planes')
    require(not any(when < r['time'] <= overwrite['time'] and overlaps(pair, r['pair'])
                    for r in reads.values()), 'later observed overlapping AVC read before overwrite')
    return writer, read, overwrite


def bank_observation(rows, nals, index):
    group = index // 3
    sequence = str(3 * (group + 1))
    selected = [(i, row) for i, row in enumerate(rows) if row[:1] == ['OW'] and row[3:4] == [sequence]]
    deadline = nals[3 * (group + 1)][0]
    ack_ns = receipt(group, nals[3 * group + 2][0], deadline, [row for _, row in selected])
    (status_index, status), (ack_index, _) = selected
    return {'sequence': int(sequence), 'bank': group % 2, 'status_ns': int(status[1]),
            'status_word': int(status[4]), 'status_index': status_index,
            'ack_ns': ack_ns, 'ack_index': ack_index}


def drain_observation(events, source, descriptor, lr, after, before):
    """Bind a stock drain call entry; do not infer allocator or AVC completion."""
    candidates = [i for i, row in enumerate(events) if after < row.index < before and
                  row.kind == 'free' and (row.descriptor, row.lr) == (descriptor, lr)]
    require(len(candidates) == 1 and candidates[0] >= 2, 'no unique source drain/free entry')
    pos = candidates[0]
    drop, pop, free = events[pos-2:pos+1]
    require((drop.kind, pop.kind) == ('drop', 'pop') and drop.header == pop.header == source and
            drop.cpu == pop.cpu == free.cpu and drop.stack + 0x10 == pop.stack == free.stack - 0x10 and
            drop.node != 0 and drop.node == pop.node and pop.descriptor == descriptor and
            after < drop.index < pop.index < free.index < before, 'unbound source drain call')
    mutations = [r for r in events[:pos-2] if r.header == source and r.node == drop.node and
                 r.kind in ('head', 'tail', 'drop')]
    require(mutations and mutations[-1].kind in ('head', 'tail') and mutations[-1].descriptor == descriptor,
            'source drain did not match the live node insertion')
    return {k: v._asdict() for k, v in zip(('insertion', 'drop', 'pop', 'helper_entry'),
                                         (mutations[-1], drop, pop, free))}


def publication_at_write(lines, rows, build, write):
    """Replay the current row on this local epoch (the turn counter can restart)."""
    takes = [(i, row) for i, row in enumerate(rows) if row[:2] == ['RS', 'take']
             and len(row) >= 4 and int(row[2]) == write['time'] and int(row[3]) == 0]
    require(takes, 'missing row take for first subsequent write')
    require(len(takes) == 1, 'ambiguous row takes for first subsequent write')
    (i, take), = takes
    require(len(take) == 11, 'incomplete row take for first subsequent write')
    turn, slot = map(int, take[4:6])
    require(turn > 0 and turn == write['bus']['turn'] and slot == (turn-1) % 8,
            'later W1 output disagrees with local turn or row')
    regs = {}
    previous = 0
    for j, row in enumerate(rows):
        if row[:2] in (['RS', 'set'], ['RS', 'take']):
            require(len(row) >= 4 and 0 < int(row[2]) and previous <= int(row[2]),
                    'nonpositive or reversed RS clock')
            previous = int(row[2])
        if j < i and row[:2] == ['RS', 'set']:
            program(regs, row)
    y = int(write['pair'][0], 16)
    require((slot, 1) in regs and int(regs[slot, 1][1], 16) == int(take[6], 16) == y,
            'later W1 output disagrees with active row')
    require((slot, 8) in regs and
            int(regs[slot, 8][1], 16) == int(take[10], 16) == int(write['bus']['base'], 16),
            'later W8 input disagrees with active row or bus')
    programmed, _ = regs[slot, 1]
    report = publication(lines, build, dict(turn=turn, row=slot, programmed=programmed, y=y),
                         include_pop_index=True)
    return i, report


def verify_inputs(capture):
    config, folder, lines = fidelity.envelope(capture/'replay', capture.with_suffix('.log'))
    # The card and flash were writable model state; their initial hashes are in
    # the fixture. The remaining files still exist in their original form.
    for name, digest in config['initial'].items():
        if name not in ('flash.img', 'card.img'):
            require(fidelity.digest((folder/name).read_bytes()) == digest, f'changed initial {name}')
    return config, lines


def replay(capture, baseline):
    config, lines = verify_inputs(capture)
    old, _ = verify_inputs(baseline)
    require((config['binary'], old['binary']) == OBSERVERS, 'expected queue and reason observers')
    build = config['build']
    require(config['bars'] == old['bars'] == '1' and build == old['build'], 'not the matched direct arm')
    queue = history.replay(capture, baseline)
    _, writes, reads, nals = fidelity.traffic(lines, False)
    rows = [line.split() for line in lines]
    index = queue['sample'] - 1
    writer, read, overwrite = plane_epoch(writes, reads, index)
    descriptor = queue['before']['descriptor']
    require(writer['bus']['turn'] == queue['before']['turn'] and
            writer['marker'] == queue['generation'] and
            [int(v, 16) for v in read['pair']] == queue['codec_pair'], 'different W1/AVC join')
    bank = bank_observation(rows, nals, index)
    read_index, = (i for i, row in enumerate(rows) if row[:1] == ['PX'] and row[2:4] == ['read', str(index)])
    replacement_index, publication = publication_at_write(lines, rows, build, overwrite)
    (end_index, ended), = ((i, int(row[1])) for i, row in enumerate(rows)
                            if row[:1] == ['TP'] and row[2:5] == ['sync', str(len(nals)), '1'])
    require(read_index < bank['status_index'] < bank['ack_index'] < end_index < replacement_index and
            read['time'] < bank['status_ns'] < bank['ack_ns'] < ended < overwrite['time'],
            'unexpected read/notification/end/write order')
    recorded = list(history.events(lines, build))
    drain = drain_observation(recorded, queue['header']-0x60, descriptor, DRAIN_LR[build],
                              end_index, replacement_index)
    visits = history.reconstruct(recorded, queue['header'])
    reuse = history.selected(lines, visits, build, publication)
    free_index = drain['helper_entry']['index']
    require(end_index < reuse['pop']['index'] < replacement_index, 'not a new post-AVC publication')
    same_descriptor = build == 'C1.62'
    require((descriptor == publication['descriptor']) == same_descriptor and
            (reuse['pop']['index'] < free_index) == same_descriptor, 'changed reuse route or source drain ordering')
    # PB has no virtual-clock field; supply the adjacent TP observations as
    # log-order bounds rather than making up an exact time for the helper.
    before = next(int(row[1]) for row in reversed(rows[:free_index]) if row[:1] == ['TP'])
    after = next(int(row[1]) for row in rows[free_index+1:] if row[:1] == ['TP'])
    require(ended <= before <= after < overwrite['time'], 'invalid free-entry brackets')
    published = publication['set_ns']
    if same_descriptor:
        require(ended < published < before, 'same-descriptor row was not published before the drain')
    else:
        require(after < published < overwrite['time'], 'new-descriptor row did not follow the drain')
    return {'build': build, 'status': 'PASS', 'pair_return_hypothesis': 'open', 'pair_return': None,
            'sample': index + 1, 'source_descriptor': descriptor, 'pair': read['pair'],
            'write': {'turn': writer['bus']['turn'], 'generation': read['generation'], 'ns': writer['time']},
            'last_observed_avc_read': {'ns': read['time'], 'slot': read['slot'], 'index': read_index,
                                       'planes': read['planes']},
            'bank': bank, 'avc_end_ns': ended, 'source_drain': drain, 'free_entry_tp_bracket': [before, after],
            'first_observed_overwrite': {'ns': overwrite['time'], 'index': replacement_index, 'turn': publication['turn'],
                'row': publication['row'], 'develop': overwrite['develop'], 'source_status': overwrite['status'],
                'marker': overwrite['marker'], 'publication_ns': publication['set_ns'],
                'descriptor': publication['descriptor'], 'ready_pop_index': reuse['pop']['index'],
                'planes': overwrite['planes']},
            'model_pin': config['pin'], 'master_sha256': config['master'],
            'capture_elf_sha256': config['binary'], 'baseline_elf_sha256': old['binary'],
            'capture_log_sha256': fidelity.digest(capture.with_suffix('.log').read_bytes()),
            'baseline_log_sha256': fidelity.digest(baseline.with_suffix('.log').read_bytes())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('baseline', type=Path)
    args = parser.parse_args()
    try:
        report = replay(args.capture, args.baseline)
    except (OSError, ValueError, StopIteration, KeyError, AssertionError) as error:
        parser.exit(1, f'W1 return window FAIL: {error}\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
