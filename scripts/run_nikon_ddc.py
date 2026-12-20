"""Prepare the pinned DDC board sources or run a fresh private XQD fixture.

Use in an isolated offline Linux environment for capture. No physical devices,
no supplied admission/OPEN, no writes to the original master. The preparation
command takes a local git mirror and creates a separate source directory.
"""
import argparse
from hashlib import sha256
import inspect
import json
import os
from pathlib import Path
import shutil
import subprocess
import struct
import sys
from unittest.mock import patch

import run_w8_full_movie as full

HERE = Path(__file__).resolve().parent
ARMS = ('low', 'pin', 'silent', 'partial', 'error', 'full', 'late', 'drop', 'sham')
LIVE = (0x161e, 0x1620, 0x1624, 0x16a5, 0x1688, 0x16bf, 0x1906)
# Both builds: registered interrupt, return from wait and completion callback.
SINK = (0xc1d01800, 0xc1cfed80)
TRANSPORT = ((0x10481968, 0x10471ac8, 0x10471cd2), (0x10480a98, 0x10470bf4, 0x10470dfe))


# Separate observer: preserve the historical probe sets as timing controls.
PATH_SITES = {
    'base': (0x10483690, 0x104827c0), 'cta': (0x104836b8, 0x104827e8),
    'handler': (0x104dfb4a, 0x104dc25a), 'profile': (0x1035bebe, 0x1035af6a),
    'convert': (0x102747d0, 0x10274694), 'selector': (0x106bf3c2, 0x106c20de),
    'trigger': (0x1045ab6c, 0x10459c98), 'ready': full.PC['gate'],
    'accepted': full.PC['start'], 'finished': full.PC['stop'],
}


def prepare_board(upstream, dest, edge=False):
    from check_nikon_joint import edid
    dest.mkdir()
    folder = dest/'qemu'
    folder.mkdir()
    # Export just the pin's top-level model sources/patches. Never edit the mirror.
    def git(*args):
        return subprocess.check_output(['git', '-C', upstream, *args])
    for name in git('ls-tree', '--name-only', full.PIN+':qemu').decode().splitlines():
        if '/' in name or name in ('.', '..') or not name:
            raise ValueError('invalid model entry')
        if git('cat-file', '-t', full.PIN+':qemu/'+name).strip() == b'blob':
            (folder/name).write_bytes(git('show', full.PIN+':qemu/'+name))
    fix = HERE.parent/'patches/hdmi-663416a2-ddc.patch'
    subprocess.run(['patch', '-F', '0', '-p1', '-i', fix], cwd=dest, check=True, stdout=sys.stderr)
    if edge:
        overlay = fix.with_name('hdmi-663416a2-edge.patch')
        subprocess.run(['patch', '-F', '0', '-p1', '-i', overlay], cwd=dest, check=True, stdout=sys.stderr)
    shutil.copyfile(HERE/'nikon_ddc.h', folder/'nikon_ddc.h')
    (folder/'nikon_edid.h').write_text('static const uint8_t nikon_edid[256] = {' +
                                        ','.join(map(str, edid(True))) + '};\n')
    script = folder/'apply_and_build.sh'
    text = script.read_text()
    if text.count('--disable-docs --disable-werror') != 1:
        raise ValueError('unexpected build recipe')
    script.write_text(text.replace('--disable-docs --disable-werror',
                      '--disable-docs --disable-werror --disable-tools --disable-guest-agent '
                      '--disable-sdl --disable-gtk --disable-strip --disable-download --disable-debug-info')
                      .replace('ninja -C build qemu-system-arm', 'ninja -j6 -C build qemu-system-arm'))
    subprocess.run(['bash', '-n', script], check=True)
    return dict(pin=full.PIN, files={f.name: sha256(f.read_bytes()).hexdigest()
                                    for f in sorted(folder.iterdir()) if f.is_file()})


def request(dimension, depth, tone):
    if dimension not in (1, 2) or depth not in (8, 10) or tone not in ('off','nlog','hlg'):
        raise ValueError('unreviewed profile')
    return [(0xc01, dimension), (0xc02, 4), (0xc1e, 1), (0xc1f, 0),
            (0x126d, int(depth == 8)), (0x126e, int(tone == 'nlog')), (0x12a4, int(tone == 'hlg'))]


def observe_ddc(sites, cells, sink, snapshot):
    """Injected in the same read-only observation session as the existing card probes."""
    import gdb
    import hashlib
    import json
    log = open('ddc.jsonl', 'w', buffering=1)

    class Observe(gdb.Breakpoint):
        def stop(self):
            try:
                cpu = gdb.selected_inferior()
                r0 = int(gdb.parse_and_eval('$r0')) & 0xffffffff
                state = {key: int.from_bytes(cpu.read_memory(address, 4), 'little')
                         for key, address in cells.items()}
                state['sink'] = int.from_bytes(cpu.read_memory(sink, 1), 'little')
                state['snapshot168'] = int.from_bytes(cpu.read_memory(snapshot+0x168, 4), 'little')
                state['r1'] = int(gdb.parse_and_eval('$r1')) & 0xffffffff
                def mem(ptr, n=4):
                    return int.from_bytes(cpu.read_memory(ptr, n), 'little')

                if self.tag in ('base', 'cta'):
                    state['block'] = hashlib.sha256(cpu.read_memory(r0, 128)).hexdigest()
                elif self.tag == 'handler':
                    if not r0 or mem(r0+16) != 0x4206101e:
                        return False
                    payload = mem(r0+20)
                    state['report'] = [mem(payload), mem(payload+12)]
                elif self.tag in ('convert', 'fields'):
                    if self.tag == 'fields':
                        state['converted'] = list(bytes(cpu.read_memory(state['r1']+4, 3)))
                    state['preset'] = [mem(r0+0x50, 2), mem(r0+0x54)]
                    state['record'] = hashlib.sha256(cpu.read_memory(r0, 0x54)).hexdigest()
                elif self.tag in ('trigger', 'selector'):
                    ptr = int(gdb.parse_and_eval('$r4')) & 0xffffffff
                    state['value'] = mem(ptr + (1 if self.tag == 'trigger' else 0x44), 1)
                elif self.tag == 'admit':
                    record = int(gdb.parse_and_eval('$r4')) & 0xffffffff
                    state['inhibit'] = int.from_bytes(cpu.read_memory(record+0xa8, 4), 'little')
                print(json.dumps([self.tag, r0, state]), file=log)
            except Exception as error:
                print(json.dumps(['probe_error', self.tag, str(error)]), file=log)
            return False

    for tag, pc in sites.items():
        hook = Observe('*%#x' % pc, gdb.BP_HARDWARE_BREAKPOINT, internal=True)
        hook.tag = tag


def merge_settings(settings, inputs):
    # The pin launches at raw rate 5 (25p); replace, never duplicate, that key.
    overlap = [(k, v) for k, v in settings if k in dict(inputs)]
    if overlap != [(0xc02, 5)] or len(dict(inputs)) != len(inputs):
        raise ValueError('unexpected saved setting overlap')
    return [(k, v) for k, v in settings if k != 0xc02] + inputs


def audit_journal(st, layout, image, factory, settings, inputs):
    banks = st.journal(layout, image, factory.read_bytes(), settings)
    blob = next(iter(banks.values()))
    cursor = 0
    restored = bytearray()
    for index, (_, size) in enumerate(st.records(image)):
        if struct.unpack_from('<II', blob, cursor) != (index, size):
            raise ValueError('journal record mismatch')
        restored.extend(blob[cursor+8:cursor+8+size])
        cursor += 8 + ((size + 3) & ~3)
    if struct.unpack_from('<II', blob, cursor) != (st.ENDM, 0):
        raise ValueError('missing journal end')
    for key, value in inputs:
        address, size = st.cell(image, key)
        if size != 4 or struct.unpack_from('<I', restored, address-st.IMAGE_VA)[0] != value:
            raise ValueError('input not restored from journal')
    return dict(records=index+1, sha256=sha256(blob).hexdigest())


def observer_case(medium, observer):
    # #59: stops alone can change the observed producer phase. Reuse plain
    # (same keys and FAT as record) for the no-extra-breakpoints contrast.
    if observer == 'plain' and medium == 'record' and full.KEYS['plain'] == full.KEYS['record']:
        return 'plain'
    if observer not in ('stock', 'ddc', 'path', 'fields', 'state'):
        raise ValueError('plain observation requires record medium and identical timed inputs')
    return medium


def launch(build, master, upstream, output, arm, medium, inputs, preflight=False, factory=None,
           observer='ddc'):
    case_name = observer_case(medium, observer)
    index = int(build == 'C1.62')
    prepare, card = full.prepare, full.card
    image = master.read_bytes()
    if sha256(image).hexdigest() != full.MASTERS[build]:
        raise ValueError('unrecognized build')
    drive, st, layout, settings, frames = prepare(upstream/'scripts', index, image)
    cells = {}
    for key in [k for k, _ in inputs] + list(LIVE):
        address, size = st.cell(image, key)
        persistent = st.IMAGE_VA <= address and address + size <= st.IMAGE_VA + st.IMAGE_SIZE
        if size != 4 or persistent != (key not in LIVE):
            raise ValueError(f'wrong property scope for {key:#x}')
        cells[hex(key)] = address
    settings = merge_settings(settings, inputs)
    sites = dict(zip(('irq', 'after_wait', 'completion'), TRANSPORT[index]))
    sites['before_request'] = full.PC['request'][index]
    sites['admit'] = full.PC['admit'][index]
    if observer in ('path', 'fields', 'state'):
        sites.update({tag: pcs[index] for tag, pcs in PATH_SITES.items()})
    if observer in ('fields', 'state'):
        # PC immediately after the final store to R1+6; R0 and R1 are
        # still the original converter arguments. No injected return.
        sites.pop('convert')
        sites.update(fields=(0x10274b4a, 0x10274a0e)[index],
                     intent=(0x103ec07c, 0x103ed7a0)[index],
                     transition=(0x103ec0ac, 0x103ed7d0)[index])
        if observer == 'state':
            sites.pop('fields')  # no per-conversion stops
    sink, snapshot = SINK[index], full.CELLS[index][2]
    script = inspect.getsource(observe_ddc) + f'\nobserve_ddc({sites!r}, {cells!r}, {sink}, {snapshot})\n'
    compile(script, 'ddc-gdb', 'exec')
    config = dict(build=build, case=case_name, observer=observer, pin=full.PIN, master=full.MASTERS[build], arm=arm,
                  medium=medium, settings=inputs, cells=cells, sites=sites if observer in ('ddc', 'path', 'fields', 'state') else {},
                  sink=sink, snapshot=snapshot)
    if preflight:
        if factory:
            config['journal'] = audit_journal(st, layout, image, factory, settings, inputs)
        return config
    if sys.platform != 'linux' or not os.getenv('QEMU'):
        raise ValueError('requires the isolated Linux runner and explicit QEMU path')
    config['binary'] = sha256(Path(os.environ['QEMU']).read_bytes()).hexdigest()

    def saved(*_):
        return drive, st, layout, settings, frames

    def media(case):
        card(case)
        # full.run restores the defaults script for every cold guest.
        if observer in ('ddc', 'path', 'fields', 'state'):
            drive.MASTER_GDB += '\n' + script

    # The pinned drive waits for VTIME-END before issuing quit. A reset
    # while reading JUST that reply must remain visible as a host failure;
    # let its finally block reap QEMU before reading the guest-created FAT.
    qmp = drive.qmp
    config['quit_resets'] = []

    def final_reply(channel, command, **options):
        try:
            return qmp(channel, command, **options)
        except ConnectionResetError:
            if command != 'quit':
                raise
            config['quit_resets'].append(Path.cwd().name)

    with patch.dict(os.environ, LAB_DDC=arm), patch.multiple(full, prepare=saved, card=media), \
            patch.object(drive, 'qmp', final_reply):
        full.run(build, master, upstream, output, [case_name])
    (output/'fixture.json').write_text(json.dumps(config, indent=2)+'\n')
    return config


def preflight_grid(build, master, upstream, factory):
    """Check all saved journal contrasts, not boot success or effective live state."""
    from nikon_behavior import load
    from nikon_differentials import transport_cases
    rows = []
    for case in transport_cases(load(), build):
        dimension, depth_bit, tone = case['request']
        inputs = request(dimension, 8 if depth_bit else 10, tone)
        config = launch(build, master, upstream, None, 'full', 'record', inputs,
                        preflight=True, factory=factory)
        audit = config['journal']
        if audit['records'] != 94:
            raise ValueError('unexpected settings record count')
        rows.append(dict(request=case['request'], menu_negative=case['menu_negative'],
                         settings=config['settings'], journal=audit))
    if len(rows) != 12 or len({row['journal']['sha256'] for row in rows}) != 12:
        raise ValueError('missing or aliased journal')
    return dict(build=build, pin=full.PIN, master=full.MASTERS[build], journals=rows,
                factory_sha256=sha256(factory.read_bytes()).hexdigest(), cold_run='not_attempted')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    paths = lambda p: Path(p).resolve()
    sub = parser.add_subparsers(dest='action', required=True)
    board = sub.add_parser('board')
    board.add_argument('upstream', type=paths)
    board.add_argument('dest', type=paths)
    board.add_argument('--edge', action='store_true', help='also support late/drop/sham HPD at 22 virtual s')
    for action in ('preflight', 'preflight-grid', 'capture'):
        run = sub.add_parser(action)
        run.add_argument('build', choices=full.MASTERS)
        run.add_argument('master', type=paths)
        run.add_argument('upstream', type=paths)
        if action == 'preflight-grid':
            run.add_argument('--factory', type=paths, required=True)
            continue
        if action == 'capture':
            run.add_argument('output', type=paths)
        else:
            run.add_argument('--factory', type=paths, help='previous local defaults store for journal readback only')
        run.add_argument('--medium', choices=('record', 'absent', 'unformatted', 'full'), default='record')
        run.add_argument('--observer', choices=('ddc', 'stock', 'plain', 'path', 'fields', 'state'), default='ddc')
        run.add_argument('--arm', choices=ARMS, default='full')
        run.add_argument('--size', choices=('1080','2160'), default='1080')
        run.add_argument('--depth', type=int, choices=(8,10), default=10)
        run.add_argument('--tone', choices=('off','nlog','hlg'), default='off')
    args = parser.parse_args()
    if args.action == 'board':
        result = prepare_board(args.upstream, args.dest, args.edge)
    elif args.action == 'preflight-grid':
        result = preflight_grid(args.build, args.master, args.upstream, args.factory)
    else:
        inputs = request(1 if args.size == '1080' else 2, args.depth, args.tone)
        result = launch(args.build, args.master, args.upstream, getattr(args,'output',None),
                        args.arm, args.medium, inputs, args.action == 'preflight', getattr(args, 'factory', None),
                        args.observer)
    print(json.dumps(result, sort_keys=True))
    if result.get('quit_resets'):
        raise SystemExit('host FAIL: QMP quit reset; check guest closure separately')


if __name__ == '__main__':
    main()
