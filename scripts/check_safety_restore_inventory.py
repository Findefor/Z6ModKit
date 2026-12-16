"""L0 matching and L1 counterexamples, not a backup reader or restore tool."""

import argparse
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
import struct

from check_safety_recovery_scope import ROUTE, assess_route

ANALYSIS = Path(__file__).resolve().parents[1] / 'work' / 'analysis'
EX_REPORT = 'f1b89cf45cae6e6e1275a20f0d9e608f320f348626a43d69f684bd3fc7d392fb'
MODULES = '043b1dbcc2d58a6b52166cf304c9880a3deb86070f00b52edcbeb93cc47e9f7a'
EG, EX = 'eg1850_mas_01700', 'ex1850_012000.bi'
RAM, TABLE, WORK = 0x20000000, 0x2000e79c, 0x20038000
SIZE = 8192


def pinned(path, digest, size=None):
    if not path.is_file() or (size is not None and path.stat().st_size != size):
        raise ValueError(f'not a regular input of the required size: {size}')
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError('input SHA-256 mismatch')
    return data


@dataclass(frozen=True)
class View:
    number: int
    source: int
    start: int  # relative to the synthetic working span, not a file offset
    length: int
    refresh: bool

    @property
    def end(self):
        return self.start + self.length


def inputs():
    package, = (m for m in json.loads(pinned(ANALYSIS / 'modules.json', MODULES))['images']
                if m['name'] == 'Z6_2_0170.bin')
    modules = {m['name']: m for m in package['modules']}
    report = json.loads(pinned(ANALYSIS / 'ex_service.json', EX_REPORT))
    assert report['camera_io'] is False and report['ex_sha256'] == modules[EX]['sha256']
    rows = [View(r['id'], int(r['flash_source'], 16), int(r['ram_destination'], 16) - WORK,
                 r['length'], r['refresh_on_entry']) for r in report['region_table']]
    assert [r.number for r in rows] == list(range(9))
    return modules, report['initial_ram_sha256'], rows


def union_size(spans):
    """Interval union; count an overlapping source byte only once."""
    total = end = 0
    for start, stop in sorted(spans):
        assert 0 <= start < stop
        total += max(0, stop - max(start, end))
        end = max(end, stop)
    return total


def subsets(rows):
    # Compare source interval arithmetic to a separate destination bitmap.
    # Require the same byte correspondence, not merely equal union sizes.
    origins = {}
    masks = []
    for r in rows:
        assert 0 <= r.start < r.end <= SIZE
        for offset in range(r.start, r.end):
            source = r.source + offset - r.start
            assert origins.setdefault(offset, source) == source
        masks.append(((1 << r.length) - 1) << r.start)
    assert len(set(origins.values())) == len(origins) == SIZE
    results = []
    for bits in range(1 << len(rows)):
        selected = [r for r in rows if bits & (1 << r.number)]
        distinct = union_size((r.source, r.source + r.length) for r in selected)
        visible = 0
        for r in selected:
            visible |= masks[r.number]
        assert distinct == bin(visible).count('1')
        results.append(dict(ids=[r.number for r in selected], summed=sum(r.length for r in selected),
                            distinct=distinct, missing=SIZE - distinct))
    return results


def project(data, rows):
    return b''.join(data[r.start:r.end] for r in rows)


def blind_spans(rows):
    """Flip every synthetic byte in turn. Compare actual view bytes, not hashes."""
    children = [r for r in rows if r.refresh]
    parents = [r for r in rows if not r.refresh]
    original = fixture()
    before = project(original, children)
    assert project(original, parents) == original
    changed = bytearray(original)
    gaps = []
    for index in range(SIZE):
        changed[index] ^= 1
        assert project(changed, parents) != original
        if project(changed, children) == before:
            if not gaps or gaps[-1][1] != index:
                gaps.append([index, index])
            gaps[-1][1] += 1
        changed[index] ^= 1
    return gaps


def fixture():
    # Entirely synthetic, nonuniform; zero and all-ones are negative controls.
    return b''.join(sha256(struct.pack('<I', i)).digest() for i in range(SIZE // 32))


def refresh_views(rows, previous, backing):
    """Host projection of the six reported slices, NOT an EX execution."""
    observed = bytearray(previous)
    for r in rows:
        if r.refresh:
            observed[r.start:r.end] = backing[r.start:r.end]
    return bytes(observed)


@dataclass(frozen=True)
class Record:
    number: int
    data: bytes
    specimen: str = 'body-A'
    epoch: int = 1


def records(rows, data, epoch=1):
    return [Record(r.number, data[r.start:r.end], epoch=epoch) for r in rows]


def compare(rows, evidence, reference, epoch=1):
    """An independent, closed 8192-byte fixture only. No last-record-wins."""
    if len(reference) != SIZE:
        raise ValueError('incomplete independent reference')
    seen = {}
    for item in evidence:
        if (item.specimen, item.epoch) != ('body-A', epoch):
            return 'binding'
        if not 0 <= item.number < len(rows):
            return 'schema'
        view = rows[item.number]
        if len(item.data) != view.length:
            return 'length'
        for index, value in enumerate(item.data, view.start):
            if seen.setdefault(index, value) != value:
                return 'conflict'
    if any(reference[index] != value for index, value in seen.items()):
        return 'different'
    return 'exact' if len(seen) == len(reference) else 'incomplete'


def recovery_cases(rows):
    """Separate pre-cut copy, post-cut observation and availability of a route."""
    goal = fixture()
    visible = [r for r in rows if r.refresh]
    gap = bytearray(goal)
    gap[0] ^= 1
    inside = bytearray(goal)
    inside[16] ^= 1
    assert project(gap, visible) == project(goal, visible) != project(inside, visible)
    # A retained good shadow can hide a bad backing. The converse is also possible.
    bad_shadow = refresh_views(rows, gap, goal)
    good_shadow = refresh_views(rows, goal, gap)
    assert good_shadow == goal != bad_shadow and bad_shadow == gap
    cold_a = refresh_views(rows, bytes(SIZE), goal)
    cold_b = refresh_views(rows, bytes(SIZE), gap)
    assert cold_a == cold_b != goal
    aliases = records(rows, goal)
    child_only = records(visible, goal)
    bad_alias = records(visible, inside)[0]
    supply = dict(supply=True, entrypoint=True, writer=True, observer=True, main=False)
    dependent = dict(ROUTE, verify=('observer', 'main'))
    cases = {}

    def case(name, copy=aliases, medium=goal, shadow=None, closed=True, route=ROUTE,
             available=supply, guard=True, observation=None):
        reader = shadow is None
        if observation is None:
            observation = records(rows, medium if reader else shadow, epoch=2)
        before = compare(rows, copy, goal)
        after = compare(rows, observation, goal, epoch=2)
        path = assess_route(route, available)
        if before != 'exact' or guard is False or (reader and after not in ('exact', 'incomplete')):
            verdict = 'failed'
        elif path['verdict'] == 'blocked':
            verdict = 'blocked'
        elif not (closed and guard and reader and after == 'exact' and path['verdict'] == 'reachable'):
            verdict = 'unverified'
        else:
            verdict = 'fixture-match'
        cases[name] = dict(copy=before, post=after, independent=reader, closed=closed,
                           guard=guard, route=path['verdict'], medium_equal=goal == medium,
                           verdict=verdict)

    case('complete')
    case('child_only', copy=child_only)
    case('conflicting_alias', copy=aliases + [bad_alias])
    parents = [r for r in aliases if not rows[r.number].refresh]
    case('mixed_epoch', copy=[*parents[:-1], replace(parents[-1], epoch=2)])
    case('mixed_body', copy=[*parents[:-1], replace(parents[-1], specimen='body-B')])
    case('different_backing', medium=gap)
    case('visible_difference', medium=inside)
    case('retained_hides_change', medium=gap, shadow=good_shadow)
    case('retained_invents_change', shadow=bad_shadow)
    case('old_readback', observation=aliases)
    case('partial_readback', observation=records(visible, goal, epoch=2))
    case('unknown_inventory', closed=None)
    case('unverified_guard', guard=None)
    case('changed_neighbor', guard=False)
    case('dependent_observer', route=dependent)
    case('writer_unknown', available=dict(supply, writer=None))
    case('common_supply_lost', available=dict(supply, supply=False))
    return cases


def scatter(eg, ex, modules, expected, rows):
    """Observe only the seven original EX startup entries. No device peripherals."""
    from ex_inspect import ExFirmware, BASE, SHA256
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_PROT_READ, UC_PROT_EXEC, UcError, UC_ERR_WRITE_PROT
    from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                                   UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC)

    pinned(eg, modules[EG]['sha256'], modules[EG]['size'])  # provenance only
    assert modules[EX]['sha256'] == SHA256

    class MatchedEX(ExFirmware):
        def __init__(self):
            self.data = pinned(ex, SHA256, modules[EX]['size'])

    image = MatchedEX()
    standard = image.initial_ram()
    assert sha256(standard).hexdigest() == expected
    descriptors = b''.join(struct.pack('<5I', r.number, 0, 0, r.length, r.refresh) for r in rows)

    def replay(fill, protect=None):
        cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        cpu.mem_map(BASE, 0x81000)
        cpu.mem_write(BASE, image.data)
        cpu.mem_protect(BASE, 0x81000, UC_PROT_READ | UC_PROT_EXEC)
        cpu.mem_map(RAM, 0x40000)
        initial = bytes([fill]) * 0x40000
        cpu.mem_write(RAM, initial)
        if protect is not None:
            base, size = protect
            cpu.mem_protect(base, size, UC_PROT_READ)
        observations = []
        for address in range(0x080038cc, 0x0800393c, 16):
            src, dst, length, fn = image.words(address, 4)
            for reg, value in ((UC_ARM_REG_R0, src), (UC_ARM_REG_R1, dst),
                               (UC_ARM_REG_R2, length), (UC_ARM_REG_LR, 0x08010001),
                               (UC_ARM_REG_SP, 0x2003ff00)):
                cpu.reg_write(reg, value)
            try:
                cpu.emu_start(fn | 1, 0x08010000, count=300000)
            except UcError as error:
                if error.errno == UC_ERR_WRITE_PROT and protect is not None:
                    return len(observations) + 1, None
                raise
            assert cpu.reg_read(UC_ARM_REG_PC) == 0x08010000
            observations.append(dict(table_ready=cpu.mem_read(TABLE, 180) == descriptors,
                                     work_held=cpu.mem_read(WORK, SIZE) == bytes([fill]) * SIZE,
                                     next_zero=cpu.mem_read(WORK + SIZE, 0xc30) == bytes(0xc30)))
        final = bytes(cpu.mem_read(RAM, len(initial)))
        if fill == 0:
            assert final == standard
        assert final[TABLE-RAM:TABLE-RAM+len(descriptors)] == descriptors
        assert final[WORK-RAM:WORK-RAM+SIZE] == initial[WORK-RAM:WORK-RAM+SIZE]
        assert final[WORK-RAM+SIZE:WORK-RAM+SIZE+0xc30] == bytes(0xc30)
        return observations, final

    # Page protection catches even same-value stores without adding a write
    # hook to the Thumb scatter loops. Compare against an unguarded run.
    trials = {}
    for fill in (0, 0xa5, 0x5a):
        plain, after = replay(fill)
        guarded, held = replay(fill, (WORK, SIZE))
        assert after == held and plain == guarded
        assert all(obs['work_held'] for obs in plain)
        assert [obs['table_ready'] for obs in plain] == [False] + [True] * 6
        if fill:
            assert [obs['next_zero'] for obs in plain] == [False] * 6 + [True]
        trials[hex(fill)] = plain
    guards = {}
    for label, page in [('table_page', TABLE & ~0xfff), ('adjacent_page', WORK + SIZE)]:
        stopped, after = replay(0xa5, (page, 0x1000))
        assert after is None
        guards[label] = stopped
    assert guards == dict(table_page=2, adjacent_page=7)
    return dict(observations=trials, first_protected_write=guards)


def run():
    _, _, rows = inputs()
    samples = subsets(rows)
    complete = [s for s in samples if not s['missing']]
    false = [s for s in samples if s['missing'] and s['summed'] >= SIZE]
    witness = max(false, key=lambda s: s['summed'])
    gaps = blind_spans(rows)
    cases = recovery_cases(rows)
    return dict(subsets=len(samples), complete=len(complete), false_length_pass=len(false),
                largest_incomplete=witness, all_views=samples[-1], gaps=gaps,
                invisible=sum(end-start for start, end in gaps), cases=cases)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path, help='optional local C1.70 EG pair (hash only)')
    parser.add_argument('--ex-170', type=Path, help='optional local C1.70 EX pair (scatter only)')
    args = parser.parse_args()
    if not __debug__ or bool(args.master_170) != bool(args.ex_170):
        parser.error('enable assertions; supply both local modules or neither')
    report = run()
    if args.ex_170:
        report['scatter'] = scatter(args.master_170, args.ex_170, *inputs())
    print(json.dumps(report, indent=2, sort_keys=True))
