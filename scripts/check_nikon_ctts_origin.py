"""Compare CTTS call operands and prior count cells in lower OPEN and cold guests."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

PC = {
    'C1.70': (0x1053D3AA, 0x10624842, 0x10624888, 0x106248B4, 0x106248B8, 0x1053BCFA),
    'C1.62': (0x105398EE, 0x10624CD2, 0x10624D18, 0x10624D44, 0x10624D48, 0x1053823E),
}


def control(build, master):
    import check_nikon_wide as wide
    from unicorn import UC_HOOK_CODE
    from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4, UC_ARM_REG_R6,
                                   UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_SP)
    image = wide.load_master(master, build)
    records = []

    def observe(cpu, pc, width, unused):
        kind = PC[build].index(pc)+80
        read = cpu.reg_read
        def word(address):
            return int.from_bytes(cpu.mem_read(address, 4), 'little')
        ctx = read(UC_ARM_REG_R8 if kind == 80 else UC_ARM_REG_R4)
        one = read(UC_ARM_REG_R1)
        table = one if kind == 80 else word(ctx+0x26c)
        cell = read(UC_ARM_REG_R0) if kind in (82, 83) else table
        fields = (ctx, table, cell, word(cell), word(cell+4), word(ctx+0x268), read(UC_ARM_REG_R6),
                  one, read(UC_ARM_REG_R7), read(UC_ARM_REG_SP), word(table+8))
        records.append(f'CT {kind} 0 '+' '.join(f'{v:x}' for v in fields))

    class Observed(wide.Wide):
        def prepare(self, trace, version):
            for pc in PC[version]:
                trace.cpu.hook_add(UC_HOOK_CODE, observe, begin=pc, end=pc)
            return super().prepare(trace, version)

    with wide.library(wide.MODEL/'expeed6_h264.c') as lib, TemporaryDirectory() as folder:
        path = Path(folder)/'probe.MOV'
        run = wide.execute(image, build, lib, 'A', path, producer=Observed(image), fhd30=True)
        wide.check_movie(run)
        return records, path.read_bytes()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify(rows, stored, n, seed, cpu):
    """Match verbatim register operands and BE counters to serialized rows."""
    require(n > 0 and n % 3 == 0 and len(rows) == 3*n+2 and len(stored) == n//3*2,
            'missing observations or CTTS rows')
    allocation, *steps, header = rows
    ctx, table = allocation.ctx, allocation.table
    require(all(r.cpu == cpu and r.ctx == ctx != 0 and r.table == table != 0 and r.sp
                and (r.site in (82, 83) or r.cell == table) for r in rows), 'different CTTS object')
    require(all(p.sp == steps[0].sp for p in steps), 'different update stack')
    require(allocation.site == 80 and allocation.one == table and allocation.entries == 0
            and allocation.count == allocation.second == seed and header.site == 85, 'allocation/header')
    counts, offsets = [], []
    def check_head(p):
        require(p.entries == len(counts) and p.count == (counts[0] if counts else seed)
                and p.second == (counts[1] if len(counts) > 1 else seed)
                and (not offsets or p.offset == offsets[0]), 'counter snapshot')
    for i in range(n):
        start, op, done = steps[3*i:3*i+3]
        require(start.site == 81 and done.site == 84 and start.six == 1001
                and start.one == (3, 0, 0)[i % 3], 'wrong group or call order')
        check_head(start)
        value = start.six * start.one
        new = not offsets or offsets[-1] != value
        require(op.site == (82 if new else 83) and op.entries == len(counts)
                and op.six == value == done.six and op.offset == value, 'different offset or update')
        # RD(table+8) is present even in per-cell probes. When updating
        # row 1, RD(cell) and this independent read name the same word.
        require(op.second == (counts[1] if len(counts) > 1 else seed),
                'inconsistent second count at increment')
        if new:
            offsets.append(value)
            counts.append(seed)
        require(op.cell == table+8*(len(counts)-1) and op.count == counts[-1],
                'foreign count cell or stale seed')
        counts[-1] = (op.count+1) & 0xffffffff
        check_head(done)
    check_head(header)
    require(list(zip(counts, offsets)) == list(map(tuple, stored)), 'different serialized CTTS')
    return dict(samples=n, observations=len(rows), row_count=len(counts), group_ticks=[3003, 0, 0],
                initial_count=seed, first_group=counts[:2], new_rows=len(counts), repeats=n-len(counts),
                wrapped_increments=len(counts) if seed == 0xffffffff else 0, assigned=sum(counts),
                unassigned=n-sum(counts), first_two_snapshots=True)


def parse(lines):
    from collections import namedtuple
    point = namedtuple('Point', 'site cpu ctx table cell count offset entries six one seven sp second')
    def endian(v):
        return int.from_bytes(v.to_bytes(4, 'little'), 'big')
    rows = []
    for line in lines:
        tag, site, cpu, *words = line.split()
        require(tag == 'CT' and len(words) == 11, 'invalid CTTS record')
        values = [int(x, 16) for x in words]
        require(all(0 <= v < 2**32 for v in values), 'invalid word')
        for k in (3, 4, 5, 10):
            values[k] = endian(values[k])
        rows.append(point(int(site), int(cpu), *values))
    return rows


# Original #83 capture, not the diagnostic re-encode.
PINS = {
    ('C1.70', 'after_wide'): (
        '232a53436951337f58387384a6be43090a1857d3f4f010161430fd32ecdf940c',
        'dee077301e2a1a138f9a6de9fa56f40a505c8a74b048b3493a69a7fd72b88b80'),
    ('C1.62', 'after_wide'): (
        '7415bcf8bc193f14d1850dac3f1e76ed00e4eefffe0d95c0e03f46795606c308',
        '4956904e2b6cf259972f8ef026404a99cfb7204c60171bec7fd6d4e529b6874c'),
    ('C1.70', 'simultaneous'): (
        '49a674bd662797d112cd67be78e39487f22705841ef67f4831817b378ac4ba92',
        '7d32861f44267e20c685065aabd0fd4f7f3a687a7d659564c9b0742c2af74ed9'),
    ('C1.62', 'simultaneous'): (
        '97d51522cce41a926fe0c4688ad77904d83ed3a0a6180c1a5ee09da19f3b014e',
        'd80ac7703478db03fa2ea76d52f5412b74a23ba3358c4bb73b21b80392f28b56'),
}
MONITOR = '24141282c3c27ec2728242c30186669de27b813060306697c0587a93582fec30'
SAMPLE = 'f51f46c7ab994b3e1a29e39f9cce5a929fdd5fd18fb53198369062e24d0cf888'
PARENT = 'f71d53cc78dea91e132f5a2928911177c25816ce8355f1ba5888bebcac48ba61'
EARLY = '7ec1fb484ba994425ed741fa72146a6db01d53ded5c598a99a589efe12379e3b'


def snapshots(lines, stored):
    """C1.70 simultaneous: existing #83 taps, NOT an instruction trace."""
    require(list(map(tuple, stored)) == [(0, 3003), (1, 0)]*26, 'wrong sample table')
    words = [v for pair in stored for v in pair]
    sizes = []
    for line in lines:
        tag, site, cpu, count, *rest = line.split()
        n = int(count)
        require(tag == 'CS' and (int(site), int(cpu)) in {(31, 0), (11, 0), (19, 1), (16, 0), (18, 0)}
                and 0 <= n <= len(stored) and (not sizes or n > sizes[-1]), 'foreign or unordered snapshot')
        require([int(w, 16) for w in rest] == words[:2*n]+[0xffffffff]*(108-2*n),
                'changed CTTS prefix or unused tail')
        sizes.append(n)
    require(sizes[:2] == [0, 1] and sizes[-1] == len(stored), 'missing initial, first or final snapshot')
    return dict(samples=78, observations=len(lines), sampled_row_counts=sizes,
                initial_count=0xffffffff, row_count=len(stored), assigned=26, unassigned=52,
                scope='table snapshots only; intermediate increments not observed')


def cold(parent, capture, build, *, sample=False):
    require(not parent.samefile(capture), 'self-comparison')
    def load(directory, binary):
        raw = directory.with_suffix('.log').read_bytes()
        lines = raw.decode().splitlines()
        fixture = json.loads((directory/'replay/fixture.json').read_text())
        require(json.loads(lines[-1]) == fixture and fixture['binary'] == binary
                and fixture['build'] == build and not any(l.startswith('LN fault') for l in lines),
                'unbound observer')
        return sha256(raw).hexdigest(), lines[:-1], fixture
    pin, old, baseline = load(parent, PARENT)
    monitor, tag = (SAMPLE, 'CS ') if sample else (MONITOR, 'CT ')
    digest, new, actual = load(capture, monitor)
    schedule = baseline['schedule']
    if sample:
        require((build, schedule) == ('C1.70', 'simultaneous'), 'wrong sampler condition')
    expected, movie = PINS[build, schedule]
    require(pin == expected and dict(actual, binary=PARENT) == baseline and digest != pin,
            'wrong #83 run, inputs or outputs')
    def projection(lines):
        return [s for s in lines if not s.startswith(tag) and ' s of wall time for ' not in s]
    require(not any(l.startswith(tag) for l in old) and projection(old) == projection(new),
            'observer altered prior observations')
    data = (capture/'replay/record/DSC_0001.MOV').read_bytes()
    require(sha256(data).hexdigest() == movie == actual['final']['DSC_0001.MOV'], 'changed MOV')
    return [s for s in new if s.startswith(tag)], data, dict(
        parent=pin, capture=digest, observer=monitor, matched='PASS', schedule=schedule)


def analyze(lines, data, build, details):
    from check_nikon_mov_presentation import inspect
    movie = inspect(data)
    lower = details['schedule'] == 'lower_open'
    if lower:
        require(movie['sha256'] == EARLY and len(data) == 3281107, 'different early MOV')
    require(movie['timescale'] == 30000 and movie['ctts']['version'] == 0
            and list(map(tuple, movie['stts'])) == [(len(movie['samples']), 1001)], 'wrong cadence')
    if details.get('observer') == SAMPLE:
        require(len(movie['samples']) == 78, 'changed sampler frame count')
        result = snapshots(lines, movie['ctts']['rows'])
    else:
        result = verify(parse(lines), movie['ctts']['rows'], len(movie['samples']),
                        0 if lower else 0xffffffff, 0 if lower else 1)
    return dict(result, build=build, **details, movie=movie['sha256'],
                observations_sha256=sha256(('\n'.join(lines)+'\n').encode()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=PC)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--master', type=Path, help='lower OPEN replay only')
    mode.add_argument('--pair', nargs=2, type=Path, metavar=('ORIGINAL_83', 'OBSERVED'))
    mode.add_argument('--sample', nargs=2, type=Path, metavar=('ORIGINAL_83', 'SAMPLED_170_22'))
    args = parser.parse_args()
    if not __debug__:
        parser.error('assertions required')
    if args.master:
        records, data = control(args.build, args.master)
        details = dict(schedule='lower_open')
    else:
        records, data, details = cold(*(args.pair or args.sample), args.build, sample=bool(args.sample))
    print(json.dumps(analyze(records, data, args.build, details), indent=2))
