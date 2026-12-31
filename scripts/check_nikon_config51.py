"""Offline CONFIG chain and job-9 reader controls. No pixel or hardware inference."""
import argparse
from contextlib import redirect_stdout
from hashlib import sha256
import json
import sys
from pathlib import Path
from struct import unpack_from
from unittest.mock import patch

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

import check_nikon_packing as packing
import check_nikon_route47_side as side
from analyze_frame_producer import ARG, BUILDS, CFG, CTX, JOB
from check_nikon_producer50 import CODE, CONTROLS, require, stock
from check_nikon_iip_nibble import check as verify_ports
from check_nikon_w8_transition import correlate_stops, native_layout, pitch_witness
from trace_mipu_wait import PC, R4, R5, R7, ensure_page, word
from trace_mipu_surface import SITES, SurfaceTrace

BANK = 0x20380000
TARGET = 0xc3c5ade6
REQUEST = {'C1.70': 0xc235ef94, 'C1.62': 0xc235c354}
HELPER = {'C1.70': 0x102c1c88, 'C1.62': 0x102c18d4}
READ = {'C1.70': 0x102e81ba, 'C1.62': 0x102e7eae}
STORE = {'C1.70': 0x1036ea46, 'C1.62': 0x1036e24a}
REFRESH = {'C1.70': 0x102c1ea4, 'C1.62': 0x102c1af0}
SETUP = {'C1.70': 0x102c1e1e, 'C1.62': 0x102c1a6a}
ZERO = {'C1.70': 0x1035d2ec, 'C1.62': 0x1035c394}
HEADER = {6: 0, 7: 2, 10: 0, 11: 2, 21: 2}
RING = (0xedb82c00, 0xef5a6a00) * 2


def controls(image, build):
    """Use actual request header and section setter. Supply pointer and scratch RAM only."""
    t = SurfaceTrace(image, BUILDS[build][1])
    request, worker, task = ARG + 0x1000, ARG + 0x1800, ARG + 0x2000
    param = CFG + 0x93c
    section = param + 0x380
    t.put(task + 0xc, 'I', CTX)
    t.put(CTX + 0x144, 'I', CFG)
    t.put(CTX + 0x64, 'I', 1)
    header = CODE[build][5]
    ensure_page(t, word(t, header+0x208)-0x80)
    ensure_page(t, word(t, header+0x20c))
    for mode, value in HEADER.items():
        t.put(CTX + 0xd, 'B', mode)
        t.run(CODE[build][5], CTX, task, request)
        require(t.unpack(request + 0x35c, 'I') == (param,)
                and t.unpack(request + 0x384, 'B') == (value,), 'request header')
    bind = SITES[build].bind_section
    t.run(bind, stop=bind+12, regs=((R5, worker), (R7, param)))
    require(word(t, worker+0xa0) == section, 'section pointer')
    rows = []
    for value, expected in ((2, 1), (0, 0), (1, None), (3, None), (255, None)):
        t.put(request+0x384, 'B', value)
        t.put(section+0xea, 'B', 0x5a)
        stores = []

        def observe(cpu, _op, address, size, data, _arg):
            stores.append((cpu.reg_read(PC), address, size, data))

        hook = t.cpu.hook_add(UC_HOOK_MEM_WRITE, observe, begin=section+0xea, end=section+0xea)
        t.run(HELPER[build], request, worker)
        t.cpu.hook_del(hook)
        require(stores == ([] if expected is None else [(HELPER[build]+0x14, section+0xea, 1, expected)]),
                'section store')
        require(t.unpack(section+0xea, 'B') == (0x5a if expected is None else expected,), 'section value')
        rows.append([value, expected])
    t.put(worker+0xa0, 'I', 0)
    t.put(request+0x384, 'B', 2)
    t.run(HELPER[build], request, worker)
    require(t.unpack(section+0xea, 'B') == (0x5a,), 'null section')
    # A per-frame refresh and the initial serializer have different call lists.
    # The former only binds a section; the latter also executes the helper.
    t.put(worker+0xa0, 'I', section)
    t.put(section+0xea, 'B', 0)
    pc = SETUP[build]+0x6c
    t.run(pc, stop=pc+8, regs=((R4, worker), (R5, request)))
    require(t.unpack(section+0xea, 'B') == (1,), 'setup')
    # Isolate the byte cleared by the separate native clear trace.
    t.put(section+0xea, 'B', 0)
    t.run(SITES[build].bind_driver, worker, ARG+0x3000)
    t.put(worker, 'I', param)
    # Stop before the optional unrelated calibration service.
    t.run(REFRESH[build], request, worker, ARG+0x3000, stop=REFRESH[build]+0x32)
    require(word(t, worker+0xa0) == section and t.unpack(section+0xea, 'B') == (0,), 'refresh')
    return rows


def packing_fixture(image, build, mode):
    """Observe the inherited CONFIG-only fixture; no model DMA or image read."""
    events = []
    original = packing.owned_pool

    def observe(cpu, op, address, size, data, _arg):
        if address <= CFG+0xda6 < address+size:
            events.append((cpu.reg_read(PC), op, address, size, data, cpu.mem_read(CFG+0xda6, 1)[0]))

    def pool(t, *args):
        for op in (UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE):
            t.cpu.hook_add(op, observe, begin=CFG+0xda0, end=CFG+0xda7)
        return original(t, *args)

    with patch.object(packing, 'owned_pool', pool):
        part, writes = packing.live_ports(image, build, mode)
    value = int(mode == 7)
    require(events[-2:] == [(HELPER[build]+0x14, 17, CFG+0xda6, 1, value, 0),
                             (READ[build], 16, CFG+0xda6, 1, 0, value)], 'CONFIG byte provenance')
    offsets = (*CONTROLS, 0x488, 0x498, 0x4c8, 8, 0x10)
    selected = [(i, pc, off, v) for i, (pc, off, v) in enumerate(writes) if off in offsets]
    require([(pc, v) for pc, off, v in writes if off == 0xe14] == [(STORE[build], value)], 'E14')
    require(writes[-1] == (CODE[build][-1], 8, 1) and not part['dma_executed'], 'START')
    require(part['windows'][8]['words'][0] == (0x09010001 if value else 0x09000201), 'W8 word')
    return dict(writes=len(writes), selected=selected, field=events, window=part['windows'][8]['words'],
                table_stores=sum(0x3900 <= off <= 0x42b8 for _, off, _ in writes))


def job(image, build, flags, log, *, change=None):
    """Capture original builder outputs before parsing; keep the prior fixture intact."""
    result = {}
    builder = side.BUILDER[build]

    class BuilderEnd(Exception):
        pass

    class Observed(side.StreamTrace):
        def run(self, pc, *args, **kwargs):
            if pc == builder and change is not None:
                # Only this disposable builder call sees a crossed input.
                off, fmt, value = change
                self.put(JOB+off, fmt, value)
            super().run(pc, *args, **kwargs)
            if pc != builder:
                return
            nodes, count = self.unpack(args[1], 'IB')
            records = {self.unpack(a+2, 'B')[0]: word(self, a+12)
                       for a in range(nodes, nodes+count*16, 16)}
            reader, line = records[2], records[9]
            w8 = self.unpack(JOB+0x30, 'BB6H')
            limits = [self.unpack(records[n]+0x58, '3I')[::2] for n in (6, 14, 15, 16)]
            result.update(w8=w8, wide=word(self, JOB+0x7cc), code=self.unpack(records[1]+0x20, '3B'),
                          reader=reader, rows=[self.unpack(reader+o, f)[0] for o, f in
                                              ((0x160, 'B'), (0x16c, 'H'), (0x178, 'H'))],
                          widths=[self.unpack(reader+o, 'H')[0] for o in (0x16a, 0x176)],
                          line=line, packing=self.unpack(line+0x29, 'B')[0],
                          limits=limits, midpoint=word(self, records[5]+0x34),
                          nibble=[word(self, records[n]+0x68) >> 4 & 15 for n in (6, 14, 15, 16)])
            result['addresses'] = records
            result['bases'] = self.unpack(JOB+0x44, '2I')
            if change is not None:
                raise BuilderEnd

    assign = side.assign_channels

    def observe_channels(t, version, nodes, count, **kwargs):
        channels = assign(t, version, nodes, count, **kwargs)
        entry = next(a for a in range(nodes, nodes+16*count, 16)
                     if t.unpack(a+2, 'B') == (1,))
        result['input'] = side.write_terminal(t, entry)
        return channels

    with patch.object(side, 'StreamTrace', Observed), patch.object(side, 'assign_channels', observe_channels):
        try:
            summary = side.replay(image, build, flags, 0, log)
        except BuilderEnd:
            return result
    require(change is None, 'crossed input escaped builder')
    wide = int(flags == 5)
    limit = 4095 if wide else 255
    require(result['wide'] == result['packing'] == wide
            and result['rows'] == [104 if wide else 158]*3 and result['widths'] == [2048]*2
            and result['limits'] == [(limit, limit)]*4 and result['midpoint'] == (2048 if wide else 128)
            and result['nibble'] == [4*wide, 0, 4*wide, 4*wide], 'job 9 outputs')
    require(result['input'][0] == (0x09010001 if wide else 0x09000201), 'reader port')
    return dict(result, **summary)


def crossed(image, build):
    """Keep pitch 3024, addresses and geometry fixed; vary one original field."""
    result = []
    for off, fmt, value, wide, packing in ((0x7cc, 'I', 0, 0, 1),
                                           (0x31, 'B', 0, 1, 0), (0x30, 'B', 2, 1, 1)):
        row = job(image, build, 5, 1, change=(off, fmt, value))
        require(row['w8'][2:] == (3024, 3024, 2014, 1130, 2014, 1130)
                and row['bases'] == (0x60000000, 0x60000000+3417120)
                and row['code'] == (0, 2 if off == 0x30 else 0, packing)
                and row['wide'] == wide and row['packing'] == packing
                and row['rows'] == [104 if wide else 158]*3
                and row['limits'] == [(4095 if wide else 255,)*2]*4
                and row['nibble'] == [4*wide, 0, 4*wide, 4*wide], 'crossed builder')
        result.append(dict(offset=off, value=value, **row))
    return result


def events(lines):
    """Preserve file order; FC timestamps may slightly trail the MMIO stamp."""
    pending = None
    for line in lines:
        row = line.split()
        if not row:
            continue
        tag = row[0]
        if tag == 'T49':
            pending = int(row[1])
        elif tag == 'FC' and row[2].endswith('51') and pending is not None:
            require(len(row) == 18, 'short FC')
            yield row[2], pending, int(row[1]), tuple(int(n, 16) for n in row[3:])
            pending = None
        elif tag in ('S51', 'G51', 'M51', 'F51', 'RGB33', 'P49', 'VF'):
            if tag in ('P49', 'VF'):
                yield tag, int(row[1]), -1, row[2:]
            else:
                yield tag, int(row[1]), int(row[2]), row[3:]
        elif tag == 'U51':
            raise ValueError('unresolved address')


def access(row):
    pc, addr, size, value = row
    return int(pc, 16), int(addr, 16), int(size), int(value, 16)


def setup_rows(build, lines):
    rows = list(events(lines))
    mode, = [r for r in rows if r[0] == 'P49' and r[3][0] == 'start49' and r[3][3] == '15']
    require(int(mode[3][6], 16)+0xda6 == TARGET and mode[3][7:10] == ['5', '6', '10000'], 'mode')
    start = max(i for i, (k, t, _, r) in enumerate(rows)
                if k == 'req51' and t < mode[1] and r[0]+0x46a == TARGET)
    require(rows[start][2] == 0 and rows[start][3][4] == REQUEST[build], 'setup owner')
    return rows[start:]


def timeline(build, lines):
    """Join initial and refresh CONFIGs to CPU read→MMIO→develop, not to pixels."""
    rows = setup_rows(build, lines)
    request, header = REQUEST[build], CODE[build][5]
    first = rows[0][1]
    field, param, worker, device = None, None, None, None
    ptr, fmt, helper_read, setter, mmio = 0, 0, 0, 0, 0
    section = None
    reads, writes, frames, clears, tables, rgb = [], [], [], [], [], []
    regs, job_ids, calls = {}, [], {}
    current = None
    start_ns = None
    for tag, stamp, source, r in rows:
        # M51/F51 report the model instance and channel, not the guest CPU.
        # CPU provenance comes from paired FC and memory events.
        cpu = source if tag not in ('M51', 'F51', 'RGB33') else None
        calls[tag] = calls.get(tag, 0)+1
        if tag == 'req51':
            require(r[4] == request and cpu == int(stamp != first)
                    and r[0] in (0xc3c5a97c, 0xc3c5d97c, 0xc3c609bc), 'request')
            param = r[0]
            section = None
            current = None
        elif tag == 'sec51':
            require(r[3] == param+0x380 and r[9] == request and r[7] == param
                    and ptr == fmt == calls['req51'] and (worker is None or worker == r[5]), 'section')
            section = r[3]
            worker = r[5]
        elif tag == 'helper51':
            require((cpu, r[0], r[1]) == (0, request, worker), 'helper owner')
        elif tag == 'pick51':
            require((r[0], r[1]) == (request, param+0x380), 'helper section')
        elif tag == 'set51':
            require((r[0], r[1]) == (1, param+0x380), 'helper byte')
        elif tag == 'cfg51':
            require((cpu, r[1], r[2], r[3]) == (1, worker, int(device is None), 0)
                    and section == param+0x380 and (device is None or device == r[0])
                    and helper_read == setter == 1, 'CONFIG')
            device = r[0]
        elif tag == 'table51':
            require((cpu, r[0], r[1]) == (1, device, worker+0x618 if not tables else 0), 'table')
            tables.append(stamp)
        elif tag == 'secget51':
            require((cpu, r[4], r[5]) == (1, device, worker), 'read section')
        elif tag == 'read51':
            require((cpu, r[4]+6, r[5]) == (1, param+0x46a, device), 'read address')
        elif tag == 'write51':
            require((cpu, r[0], r[1], r[2], r[4]+6) ==
                    (1, 0, current, BANK+0xe14, param+0x46a), 'register writer')
            writes.append(stamp)
        elif tag == 'start51':
            require((cpu, r[0], r[1]+0x1c) == (1, device, worker), 'START owner')
        elif tag == 'arm51':
            require((cpu, r[0], r[1], r[2], r[4]) == (1, 1, 0, BANK+8, device), 'START bank')
        elif tag == 'S51':
            pc, addr, size, value = access(r)
            if addr == request+0x35c:
                require((pc, size, value, cpu) == (header+0x1e, 4, param, int(stamp != first)),
                        'request pointer')
                ptr += 1
            elif addr == request+0x384:
                require((pc, size, value, cpu) == (header+0xd0, 1, 2, int(ptr > 1)), 'format selector')
                fmt += 1
            elif addr <= TARGET < addr+size:
                field = (value >> (8*(TARGET-addr))) & 255
                if pc == HELPER[build]+0x14:
                    require((addr, size, value, cpu) == (TARGET, 1, 1, 0), 'setter')
                    setter += 1
                elif len(reads) < 2:
                    require((pc, addr, size, value, cpu) == (ZERO[build]+4*len(clears), TARGET-2,
                                                            4, 0, 0), 'covering clear')
                    clears.append(stamp)
            else:
                raise ValueError('unknown store')
        elif tag == 'G51':
            pc, addr, size, value = access(r)
            if pc == HELPER[build]+8:
                require((cpu, addr, size, value) == (0, request+0x384, 1, 2), 'request read')
                helper_read += 1
            else:
                require((cpu, pc, addr, size) == (1, READ[build], param+0x46a, 1), 'byte read')
                if len(reads) < 2:
                    require(addr == TARGET, 'unobserved initial byte')
                if addr == TARGET:
                    require(value == field, 'covering store changed')
                require(value == int(not reads), 'unexpected value')
                reads.append((stamp, addr, value))
                current = value
        elif tag == 'RGB33':
            require((source, int(r[0]), int(r[1])) == (0, len(rgb), 4), 'table bank/order')
            rgb.append(stamp)
        elif tag == 'M51':
            bank, offset, size, value = int(r[0]), int(r[1], 16), int(r[2]), int(r[3], 16)
            require((source, bank, size) == (1, 0, 4), 'MMIO bank or width')
            if offset == 8:
                require(start_ns is None and value == 1, 'START count')
                start_ns = stamp
            if offset == 0xe14:
                mmio += 1
                require(current == value and len(reads) == len(writes) == mmio, 'unpaired MMIO')
                require(stamp-reads[-1][0] == 40 and writes[-1]-stamp == 8,
                        'disconnected read and store')
            regs[offset] = value
        elif tag == 'F51':
            require((source, int(r[0]), int(r[2], 16)) == (1, 0, regs[0xe14]), 'develop state')
            require(tuple(regs[o] for o in CONTROLS[:-1]) == (2, 0, 0, 2)
                    and regs[0x4c8] == 3024 and tuple(regs[0x488+4*i] for i in range(4)) == RING
                    and tuple(regs[0x498+4*i] for i in range(4)) == tuple(a+3417120 for a in RING),
                    'wrong W8')
            frames.append((stamp, int(r[1]), regs[0xe14]))
        elif tag == 'VF' and r[0] == 'job':
            require(r[2:10] == ['0', '3040', '12', '4', '4', '2014', '1130', '3024'], 'job geometry')
            job_ids.append((stamp, int(r[1])))
    require(start_ns is not None and len(frames) >= 4 and len(reads) >= 2 and len(clears) == 2 and len(rgb) == 6
            and len(tables) == len(reads) == len(writes) == ptr == fmt == mmio, 'incomplete timeline')
    require(all(calls.get(k) == 1 for k in ('helper51', 'pick51', 'set51', 'start51', 'arm51'))
            and all(calls.get(k) == len(reads) for k in
                    ('req51', 'sec51', 'cfg51', 'table51', 'secget51', 'read51', 'write51')), 'call counts')
    require([d for _, d, _ in frames] == list(range(3, len(frames)+3))
            and [a for a, _ in job_ids] == [a for a, _, _ in frames]
            and [i for _, i in job_ids] == list(range(1, len(frames)+1)), 'job binding')
    require([f[2] for f in frames] == [1]*3+[0]*(len(frames)-3)
            and first < tables[0] < rgb[0] < rgb[-1] < reads[0][0] < start_ns < frames[0][0]
            < clears[0] < clears[1] < frames[1][0] < frames[2][0] < tables[1] < reads[1][0] < frames[3][0],
            'transition')
    return dict(setup=first, tables=len(tables), rgb=rgb, reads=reads[:2], start=start_ns,
                clear=clears[0], frames=frames[:4], jobs=len(frames), writes=len(writes))


def capture(build, root, seal):
    manifest = (root/'seals.sha').read_bytes()
    require(sha256(manifest).hexdigest() == seal, 'unverified seal')
    pins = {Path(path).name: digest for digest, path in
            (line.split(maxsplit=1) for line in manifest.decode().splitlines())}
    data = (root/'points.log').read_bytes()
    require(sha256(data).hexdigest() == pins['points.log'], 'changed log')
    lines = data.decode().splitlines()
    report = timeline(build, lines)
    count = 141 if build == 'C1.70' else 140
    require((report['jobs'], report['writes']) == (count, count-1), 'incomplete preview')
    jobs = {int(r[3]): r[-2] for r in map(str.split, lines) if r[:1] == ['VF'] and r[2] == 'job'}
    for generation in (75 if build == 'C1.70' else 74, 76):
        name = f'regs-{generation}.bin'
        snapshot = (root/name).read_bytes()
        require(sha256(snapshot).hexdigest() == pins[name] == jobs[generation]
                and len(snapshot) == 0x6000, 'unbound snapshot')
        require(tuple(unpack_from('<I', snapshot, o)[0] for o in CONTROLS) == (2, 0, 0, 2, 0),
                'snapshot control words')
    return report


def archive(build, root):
    """Recompute the original Off transition. A digest alone cannot expose +E14."""
    data = root.with_suffix('.log').read_bytes()
    report = json.loads(root.with_suffix('.json').read_bytes())
    fixture = json.loads((root/'replay/fixture.json').read_bytes())
    require(sha256(data).hexdigest() == report['log_sha256'] and fixture['build'] == build
            and fixture['master'] == BUILDS[build][0] and fixture['observer'] == 'layout', 'Off archive')
    lines = data.decode().splitlines()
    ddc = [json.loads(s) for s in (root/'replay/record/ddc.jsonl').read_text().splitlines()]
    trace = correlate_stops(lines, ddc, fixture['sites'])
    jobs, stores, _, _ = pitch_witness(lines, False)
    epochs = native_layout(trace, jobs, stores, True)['epochs']
    require([(r['pool']['mode'], r['pitch']) for r in epochs] == [(10, 2016), (11, 3024)], 'Off modes')
    return [dict(mode=r['pool']['mode'], jobs=r['jobs'], pitch=r['pitch'], inputs=r['inputs'],
                 planes=r['planes']) for r in epochs]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=CODE)
    parser.add_argument('master', type=Path)
    parser.add_argument('--capture', type=Path)
    parser.add_argument('--seal')
    parser.add_argument('--layout', type=Path, help='root of archived Off 10 to 11 run')
    args = parser.parse_args()
    image = args.master.read_bytes()
    build = args.build
    stock(build, image)
    with redirect_stdout(sys.stderr):
        verify_ports(build, image)
    report = dict(build=build, master=sha256(image).hexdigest(), controls=controls(image, build),
                  crossed=crossed(image, build),
                  fixtures={m: packing_fixture(image, build, m) for m in (6, 7)},
                  jobs=[job(image, build, f, l) for f, l in ((1, 0), (5, 0), (5, 1))])
    off, log = report['jobs'][1:]
    require([off['mode'], log['mode']] == [11, 21] and
            {k for k in off if off[k] != log[k]} == {'mode', 'log'}, 'unmatched wide controls')
    if args.capture:
        report['timeline'] = capture(build, args.capture, args.seal)
    if args.layout:
        report['archive'] = archive(build, args.layout)
    print(json.dumps(report))


if __name__ == '__main__':
    main()
