"""Verify retained W8 pool membership in existing paired offline captures."""

import argparse
import json
from pathlib import Path
from typing import NamedTuple

from check_nikon_cold import require
import check_nikon_fidelity as fidelity
import check_nikon_w8_source as source


KINDS = ('in-tail', 'in-head', 'tail', 'head', 'drop', 'pop', 'free',
         'shape', 'shape-alt', 'frame94', 'framea8')
SITES = {
    'C1.70': (0x1034bf6e, 0x1034bf3a, 0x1034bf9c, 0x1034bf6a, 0x1034c05c,
              0x1034c0b2, 0x1034c23e, 0x10308a2a, 0x10308ce4, 0x1026454e, 0x102645b2),
    'C1.62': (0x1034b04a, 0x1034b016, 0x1034b078, 0x1034b046, 0x1034b138,
              0x1034b18e, 0x1034b31a, 0x103081f2, 0x103084ac, 0x10264412, 0x10264476),
}
# Thumb return addresses classify the calls in this route, not every use of free.
CALLERS = {
    'C1.70': (0x102ce429, 0x102ce4fd, (0x10266ee1,)),
    'C1.62': (0x102ce075, 0x102ce149, (0x10266da5,)),
}
# Recorded before corruption in all three selected cold state fixtures.
FIXTURE_IMAGE_WORD = 0xedb82c00


class PoolEvent(NamedTuple):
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


def events(lines, build):
    result = []
    sites = dict(zip(KINDS, SITES[build]))
    for index, line in enumerate(lines):
        if line.startswith('PB error'):
            raise ValueError('pool trace register unavailable')
        if line.startswith('PB '):
            fields = line.split()
            require(len(fields) == 10, 'incomplete pool event')
            _, core, kind, *registers = fields
            cpu = int(core)
            values = [int(value, 16) for value in registers]
            require(cpu in (0, 1) and sites.get(kind) == values[0] and
                    all(0 <= value <= 0xffffffff for value in values),
                    'invalid pool checkpoint for selected build')
            result.append(PoolEvent(index, cpu, kind, *values))
    require(result, 'no pool-provenance events')
    return result


def membership(rows, header, descriptor, copied_at, copy_stack, copy_lr):
    """Use the immediate native return and one uninterrupted list-node episode."""
    by_index = {event.index: event for event in rows}
    pop = by_index.get(copied_at-1)
    require(pop is not None and pop.kind == 'pop' and pop.node and
            (pop.header, pop.descriptor, pop.stack+0x10, pop.lr) ==
            (header, descriptor, copy_stack, copy_lr), 'copy has no matching list head pop')
    history = [event for event in rows if event.node == pop.node and event.index < pop.index]
    require(len(history) >= 2, 'missing node insertion or removal')
    inserted, dropped = history[-2:]
    require(inserted.kind == 'tail' and (inserted.header, inserted.descriptor) == (header, descriptor) and
            dropped.kind == 'drop' and dropped.header == header and dropped.index == pop.index-1 and
            dropped.cpu == pop.cpu and dropped.stack+0x10 == pop.stack,
            'pop did not remove the same retained node')
    entry = by_index.get(inserted.index-1)
    require(entry is not None and entry.kind == 'in-tail' and
            (entry.header, entry.descriptor, entry.cpu, entry.stack) ==
            (header, descriptor, inserted.cpu, inserted.stack+0x10), 'missing insertion caller')
    return entry, inserted, dropped, pop


def selected_copy(lines, build, row):
    """Locate the copy consumed by the proven publisher, not a later equal-valued copy."""
    _, _, copy_pc, callback, _, mmio_pc = source.SITES[build]
    offset = 0x2220+0x40*row['row']
    prefix = f'RP {row["set_ns"]} {offset:x} {row["value"]:08x} {mmio_pc:08x} '
    writes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    require(len(writes) == 1, 'missing or ambiguous selected MMIO write')
    published_at = writes[0]
    turn = dict(turn=row['turn'], row=row['row'], w8_set=row['set_ns'], w8=row['value'], wrote=False)
    candidates = []
    for index, line in enumerate(lines[:published_at]):
        if not line.startswith(f'RU {copy_pc:08x} '):
            continue
        r = [int(value, 16) for value in line.split()[2:]]
        if (r[0], r[1], r[2], r[4], r[8]) == (
                row['descriptor'], row['staging_word']-0x2c, callback, row['pool'], row['job']):
            # The upstream verifier owns the builder → shadow → MMIO join.
            # Removing only its actual input copy removes that selected witness.
            try:
                source.publication(lines[:index] + lines[index+1:], build, turn, require_allocator=True)
            except ValueError as exc:
                if str(exc) != 'no matching upstream copy and shadow store in this publication':
                    raise
                candidates.append((index, r[13], r[14]))
    require(len(candidates) == 1, 'no unique copy consumed by the selected publication')
    return *candidates[0], published_at


def lifetime(lines, rows, build, row):
    descriptor, word = row['descriptor'], row['descriptor_word']
    copied_at, stack, lr, published_at = selected_copy(lines, build, row)
    entry, pushed, removed, popped = membership(rows, row['pool']+0x90, descriptor, copied_at, stack, lr)
    enqueue_lr, frame_lr, release_lrs = CALLERS[build]
    require(entry.lr == enqueue_lr, 'unexpected W8 enrollment caller')

    writes = []
    for index, line in enumerate(lines[:copied_at]):
        if line.startswith('RW '):
            _, cpu, pc, location, size = line.split()
            address, width = int(location, 16), int(size)
            if address < word+4 and word < address+width:
                writes.append((index, int(cpu), int(pc, 16), address, width))
    require(writes and writes[-1][1:] == (0, row['allocator']['pc'], word, 4), 'different latest overlapping store')
    allocator_at = writes[-1][0]

    generation = [event for event in rows if event.descriptor == descriptor and event.index < copied_at]
    shapes = [event for event in generation if event.kind in ('shape', 'shape-alt')]
    require(shapes, 'missing image descriptor programming')
    shape = shapes[-1]
    require(shape.kind == 'shape' and shape.cpu == pushed.cpu and shape.index < entry.index and
            shape.stack+0x50 == pushed.stack and shape.value == FIXTURE_IMAGE_WORD and
            (shape.index+1, shape.cpu, shape.pc, word, 4) in writes and
            not any(shape.index+1 < i < pushed.index for i, *_ in writes),
            'enrollment is missing its matching image field store')

    frames = [event for event in generation if event.kind in ('frame94', 'framea8') and
              pushed.index < event.index < removed.index]
    require(len(frames) == 1 and frames[0].kind == 'frame94' and frames[0].lr == frame_lr and
            frames[0].cpu == pushed.cpu and frames[0].value != 0, 'missing or ambiguous frame+0x94 assignment')
    frame = frames[0]
    require(frame.stack == pushed.stack+0x40, 'frame assignment has a different enrollment stack')
    frame_pop = next((event for event in generation if event.index == frame.index-1), None)
    require(frame_pop is not None and frame_pop.kind == 'pop' and frame_pop.node and
            frame_pop.header == row['pool']+0x50 and frame_pop.cpu == frame.cpu and
            frame_pop.stack+0x28 == frame.stack, 'frame assignment has no matching pool+0x50 pop')
    frees = [event for event in generation if event.kind == 'free' and pushed.index < event.index]
    releases = [event for event in frees if event.lr in release_lrs and frame.index < event.index < allocator_at]
    require(len(releases) == 1 and allocator_at < removed.index,
            'no unique observed release call while the W8 node was retained')

    return dict(turn=row['turn'], descriptor=descriptor, word=word, node=pushed.node,
                frame=frame.value, shape=shape._asdict(), enqueue=entry._asdict(), insert=pushed._asdict(),
                frame_pop=frame_pop._asdict(), frame_assignment=frame._asdict(), release_call=releases[0]._asdict(),
                other_free_calls=[event._asdict() for event in frees if event != releases[0]],
                allocator_index=allocator_at, remove=removed._asdict(), pop=popped._asdict(),
                copy_index=copied_at, publication_index=published_at, set_ns=row['set_ns'],
                job=row['job'], row=row['row'], value=row['value'])


def replay(capture, baseline):
    report = source.replay(capture, baseline, require_allocator=True)
    _, _, lines = fidelity.envelope(capture/'replay', capture.with_suffix('.log'))
    build = report['build']
    rows = events(lines, build)
    return dict(build=build, host=report['host'],
                failures=[lifetime(lines, rows, build, row) for row in report['rows'] if row['allocator']],
                controls=[row for row in report['rows'] if row['wrote_W1']])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture', type=Path)
    cli.add_argument('baseline', type=Path)
    args = cli.parse_args()
    try:
        report = replay(args.capture, args.baseline)
    except (OSError, ValueError, KeyError, IndexError, StopIteration) as exc:
        cli.exit(1, f'W8 lifetime verification failed: {exc}\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
