"""Reconstruct the native +0x70 queue and join it to the two accepted W1 publications."""

import argparse
from collections import deque
import json
from pathlib import Path
import re
from typing import NamedTuple

from check_nikon_cold import require
import check_nikon_fidelity as fidelity
import check_nikon_w1_route as route


TARGETS = {
    'C1.70': (0xC235EC80, (48, 56), (0xC2D15CA0, 0xC2D2DB08)),
    'C1.62': (0xC235C040, (20, 28), (0xC2D0DA78, 0xC2D28BC8)),
}
KINDS = ('in-tail', 'in-head', 'tail', 'head', 'drop', 'pop',
         'free', 'shape', 'shape-alt', 'frame94', 'framea8')
PCS = {
    'C1.70': (0x1034BF6E, 0x1034BF3A, 0x1034BF9C, 0x1034BF6A, 0x1034C05C, 0x1034C0B2,
              0x1034C23E, 0x10308A2A, 0x10308CE4, 0x1026454E, 0x102645B2),
    'C1.62': (0x1034B04A, 0x1034B016, 0x1034B078, 0x1034B046, 0x1034B138, 0x1034B18E,
              0x1034B31A, 0x103081F2, 0x103084AC, 0x10264412, 0x10264476),
}
CALLERS = {
    'C1.70': (0x102CE411, 0x102CE41B, 0x102CE4DD, 0x102CE4FD),
    'C1.62': (0x102CE05D, 0x102CE067, 0x102CE129, 0x102CE149),
}


class Event(NamedTuple):
    index: int
    cpu: int
    kind: str
    pc: int
    header: int
    descriptor: int
    node: int
    value: int
    stack: int
    lr: int


class Visit(NamedTuple):
    entry: Event
    insert: Event
    remove: Event
    order: tuple
    pop: Event


def events(lines, build):
    sites = dict(zip(KINDS, PCS[build]))
    for index, line in enumerate(lines):
        if not (line == 'PB' or line.startswith('PB ')):
            continue
        _, *fields = line.split()
        require(len(fields) == 9, f'incomplete pool event at line {index+1}')
        cpu, kind, *registers = fields
        require(cpu.isdecimal() and all(re.fullmatch(r'[0-9a-fA-F]{8}', r) for r in registers),
                f'invalid pool registers at line {index+1}')
        event = Event(index, int(cpu), kind, *[int(r, 16) for r in registers])
        require(sites.get(kind) == event.pc, f'wrong pool probe PC at line {index+1}')
        yield event


def reconstruct(rows, header):
    """Match committed node mutations from the first observed insertion onward."""
    queue = deque()
    entries, removals = {}, {}
    visits = []
    for row in rows:
        if row.header != header:
            continue
        if row.kind in ('in-tail', 'in-head'):
            key = row.cpu, row.stack
            require(key not in entries, 'unfinished insertion on same CPU and stack')
            entries[key] = row
        elif row.kind in ('head', 'tail'):
            entry = entries.pop((row.cpu, row.stack + 0x10), None)
            require(entry is not None and entry.kind == 'in-' + row.kind
                    and entry.descriptor == row.descriptor and row.descriptor and row.node,
                    'missing matching insertion call')
            require(all(other.node != row.node for _, other in queue), 'node already in queue')
            if row.kind == 'head':
                queue.appendleft((entry, row))
            else:
                queue.append((entry, row))
            require(row.value == len(queue), 'insertion count disagrees with queue')
        elif row.kind == 'drop':
            require(queue and queue[0][1].node == row.node, 'removal did not take current head')
            order = tuple(other.descriptor for _, other in queue)
            entry, inserted = queue.popleft()
            require(row.value == len(queue), 'removal count disagrees with queue')
            key = row.cpu, row.stack + 0x10
            require(key not in removals, 'unfinished removal on same CPU and stack')
            removals[key] = entry, inserted, row, order
        elif row.kind == 'pop':
            record = removals.pop((row.cpu, row.stack), None)
            require(record is not None and (row.descriptor, row.node) ==
                    (record[1].descriptor, record[1].node), 'pop did not return removed descriptor')
            visits.append(Visit(*record, row))
    require(visits and not entries and not removals, 'missing or interrupted pool history')
    return visits


def selected(lines, visits, build, publication):
    header = TARGETS[build][0]
    queued, returned = route.SITES[build][-2:]
    index = publication['pop_index']
    require(index is not None and publication['pool_route'] == ('pool+70', header-0x70),
            'publication did not use measured list')
    tag, pc, *regs = lines[index].split()
    regs = [int(field, 16) for field in regs]
    require(tag == 'RU' and int(pc, 16) == queued and len(regs) == 15 and regs[0] == header,
            'missing exact list call')
    stack = regs[13]
    descriptor = publication['descriptor']
    # The next RU at either of these sites on this frame closes the call;
    # neither a repeated address nor another task's same-header pop can do so.
    end = None
    for pos in range(index+1, len(lines)):
        fields = lines[pos].split()
        if len(fields) != 17 or fields[0] != 'RU' or int(fields[1], 16) not in (queued, returned):
            continue
        if int(fields[15], 16) == stack:
            require(int(fields[1], 16) == returned and int(fields[7], 16) == descriptor
                    and int(fields[6], 16) == header-0x70, 'list call did not return selected descriptor')
            end = pos
            break
    require(end is not None, 'interrupted list call')
    matching = [visit for visit in visits if index < visit.remove.index < visit.pop.index < end
                and visit.pop.stack + 0x10 == stack]
    require(len(matching) == 1 and matching[0].pop.descriptor == descriptor,
            'no unique native pop for exact W1 list call')
    entry, insert, remove, order, pop = matching[0]
    drained = max((visit.remove.index for visit in visits if not visit.remove.value
                   and visit.remove.index < remove.index), default=-1)
    cohort = sorted((visit for visit in visits if drained < visit.remove.index <= remove.index),
                    key=lambda visit: visit.remove.index)
    return dict(turn=publication['turn'], descriptor=descriptor, node=pop.node,
                caller=entry.lr, insert=insert._asdict(), remove=remove._asdict(),
                pop=pop._asdict(), dequeue_order=sum(visit.remove.index <= remove.index for visit in visits),
                dequeues_since_empty=[visit.pop.descriptor for visit in cohort],
                enqueue_indices=[visit.insert.index for visit in cohort],
                removal_indices=[visit.remove.index for visit in cohort],
                earlier_uses=[dict(insert_index=visit.insert.index, pop_index=visit.pop.index,
                                   node=visit.pop.node)
                              for visit in visits if visit.pop.descriptor == descriptor
                              and visit.pop.index < pop.index],
                queue_at_removal=order, call_index=index, return_index=end)


def upstream(rows, header, build, take):
    """Observe the selected descriptor's refill, not just another use of its address."""
    source, companion = header-0x60, header-0x20
    ready = take['insert']
    native = [row for row in rows if row.cpu == ready['cpu'] and
              (row.header in (source, companion, header) or row.kind == 'framea8')]
    at = next(i for i, row in enumerate(native) if row.index == ready['index'])
    require(at >= 7 and at+3 < len(native), 'interrupted upstream refill')
    refill = native[at-7:at+4]
    (drop, pop, rotate_entry, rotate, companion_entry, paired, ready_entry,
     appended, paired_drop, paired_pop, frame) = refill
    require(tuple((r.kind, r.header) for r in refill) ==
            (('drop', source), ('pop', source), ('in-tail', source), ('tail', source),
             ('in-tail', companion), ('tail', companion), ('in-tail', header), ('tail', header),
             ('drop', companion), ('pop', companion), ('framea8', 0)),
            'no continuous source rotation and companion path')
    descriptor = take['descriptor']
    staged_nodes = {rotate.node, paired.node, appended.node}
    # Other CPUs may mutate the source queue between removal and rotation.
    intervening = [r for r in rows if drop.index < r.index < rotate.index
                   and r.header == source and r.kind in ('head', 'tail', 'drop')]
    count = drop.value
    for r in intervening:
        count += -1 if r.kind == 'drop' else 1
        require(r.value == count, 'source count discontinuity')
    require(all(r.descriptor == descriptor for r in
                (pop, rotate_entry, rotate, companion_entry, paired, ready_entry, appended, paired_pop, frame))
            and rotate.node != pop.node and rotate.value == count+1
            and drop.node == pop.node and paired.node == paired_drop.node == paired_pop.node
            and len(staged_nodes) == 3 and 0 not in staged_nodes
            and drop.stack+0x10 == pop.stack == rotate.stack == paired.stack
            and rotate_entry.stack == companion_entry.stack == pop.stack+0x10
            and appended.stack == rotate.stack+0x18 and ready_entry.stack == appended.stack+0x10
            and paired_drop.stack+0x10 == paired_pop.stack == appended.stack
            and frame.stack == appended.stack+0x28 and frame.value != 0
            and frame.index < take['pop']['index']
            and (rotate_entry.lr, companion_entry.lr, ready_entry.lr, frame.lr) == CALLERS[build],
            'source rotation or frame assignment does not match selected generation')
    # Calls are local to a CPU/stack, but committed queue membership is shared.
    companion_visits = reconstruct(rows, companion)
    require(any((visit.entry, visit.insert, visit.remove, visit.pop) ==
                (companion_entry, paired, paired_drop, paired_pop) for visit in companion_visits),
            'companion pop did not return the same insertion generation')
    prior = [row for row in rows if row.index < drop.index and row.header == source
             and row.node == drop.node and row.kind in ('head', 'tail', 'drop')]
    require(prior and prior[-1].kind in ('head', 'tail') and prior[-1].descriptor == descriptor,
            'source pop is missing its original node insertion')
    inserted = prior[-1]
    callers = [row for row in rows if row.index < inserted.index and row.cpu == inserted.cpu
               and row.stack == inserted.stack+0x10 and row.kind in ('in-tail', 'in-head')]
    require(callers and callers[-1].kind == 'in-' + inserted.kind
            and (callers[-1].header, callers[-1].descriptor) == (source, descriptor),
            'source insertion missing its caller')
    return dict(source_insert=inserted._asdict(), source_caller=callers[-1].lr,
                source_pop=pop._asdict(), source_rotate=rotate._asdict(),
                companion_tail=paired._asdict(), companion_pop=paired_pop._asdict(), frame=frame._asdict())


def replay(capture, baseline):
    result = route.replay(capture, baseline, require_pool_list=True, include_pop_index=True)
    build = result['build']
    header, turns, descriptors = TARGETS[build]
    publications = result['before'], result['after']
    require(tuple(p['turn'] for p in publications) == turns and
            tuple(p['descriptor'] for p in publications) == descriptors, 'unexpected target turns or objects')
    _, _, lines = fidelity.envelope(capture/'replay', capture.with_suffix('.log'))
    rows = list(events(lines, build))
    by_index = {row.index: row for row in rows}
    visits = reconstruct(rows, header)
    takes = [selected(lines, visits, build, publication) for publication in publications]
    require(takes[0]['pop']['index'] < takes[1]['pop']['index'], 'reversed target dequeues')
    for take in takes:
        indices = take['enqueue_indices']
        require(indices == sorted(indices) and
                [(by_index[i].kind, by_index[i].value) for i in indices] ==
                [('tail', count) for count in (1, 2, 3, 4)] and
                [by_index[i].value for i in take['removal_indices']] == [3, 2, 1, 0],
                'selected publication is not the fourth dequeue of its tail cohort')
        take['upstream'] = upstream(rows, header, build, take)
    start = min(take['enqueue_indices'][0] for take in takes)
    first, last = (take['remove']['index'] for take in takes)
    result.update(header=header, queue_removals=len(visits), takes=takes,
                  operations=[r._asdict() for r in rows if
                              r.header == header and r.kind in ('head', 'tail', 'drop', 'pop')
                              and start <= r.index <= takes[-1]['pop']['index']],
                  intervening=[pop.descriptor for _, _, removal, _, pop in visits if first < removal.index < last])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('baseline', type=Path)
    args = parser.parse_args()
    try:
        result = replay(args.capture, args.baseline)
    except (OSError, ValueError, StopIteration, KeyError) as error:
        parser.exit(1, f'W1 queue FAIL: {error}\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
