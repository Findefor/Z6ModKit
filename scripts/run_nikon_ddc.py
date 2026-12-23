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


# R4 at the W8 pool branch and R4/R10 before the constructor restores its caller.
W8_GATE = (0x103087ee, 0x10307fb6)
STATE_OBSERVERS = ('state', 'geometry', 'layout', 'rec', 'decision')
DDC_OBSERVERS = ('ddc', 'path', 'fields', *STATE_OBSERVERS)
W8_SITES = {'pool': (0x10266d00, 0x10266bc4), 'w8': (0x10308a46, 0x1030820e)}


SCHEDULES = dict(normal=full.RECORD, before='v@23,r@25,r@28', stop_32='v@20,r@25,r@32',
                 rec_first='v@18,r@21,r@28', preview='v@20',
                 lever_21='v@21,r@25,r@28', before_late='v@23,r@26,r@29',
                 stop_12='v@20,r@25,r@28.12', stop_23='v@20,r@25,r@28.23',
                 stop_17='v@20,r@25,r@28.17', stop_33='v@20,r@25,r@28.33',
                 stop_63='v@20,r@25,r@28.63', stop_73='v@20,r@25,r@28.73',
                 stop_83='v@20,r@25,r@28.83', cycle_112='v@16,v@18,v@20,r@25,r@29.12',
                 stop_42='v@20,r@25,r@28.42',
                 cycle_12='v@16,v@18,v@20,r@25,r@28.12',
                 cycle_half='v@16,v@18,v@20,r@25,r@28.5', half='v@20,r@25,r@28.5',
                 cycle_stop='v@16,v@18,v@20,r@25,r@29', rec_21='v@20,r@21,r@28',
                 rec_late='v@20,r@26,r@29', cycle='v@16,v@18,v@20,r@25,r@28')
LONG_KEYS = dict(after_wide='v@20,r@35,r@38', hold_wide='v@20,r@25,r@38',
                 simultaneous_short='v@22,r@35,r@37.8',
                 simultaneous='v@22,r@35,r@38', simultaneous_early='v@22,r@25,r@28',
                 simultaneous_hold='v@22,r@25,r@38', simultaneous_preview='v@22',
                 late_short='v@20,r@35,r@37.8', simultaneous_third='v@22,r@25,r@38,r@41')
EXTENDED_ENDS = {}  # Only an explicitly registered schedule may extend the trace.
SCHEDULES.update(LONG_KEYS)
SCHEDULES['live_color'] = 'v@20,r@35'
REC_SITES = {
    # Two Thumb paths to intent; address pairs checked on the individual masters.
    'notice': (0x1045b1e4, 0x1045a310), 'precheck': (0x1045b870, 0x1045a99c),
    'cached': (0x1045b8d2, 0x1045a9fe), 'commit': (0x10459e28, 0x10458f54),
    'inhibit': (0x10459d9c, 0x10458ec8), 'tested': (0x10459da8, 0x10458ed4),
    'dispatch': (0x103ed65a, 0x103eed7e), 'decision': (0x103ed666, 0x103eed8a),
    'alternative': (0x103f176a, 0x103f2e8e), 'mode': (0x103f1780, 0x103f2ea4),
    'test': (0x103f17a4, 0x103f2ec8), 'queue': (0x103f40de, 0x103f5802),
    'action': (0x103f4072, 0x103f5796), 'available': (0x103f4084, 0x103f57a8),
    'reserve': (0x103f40d4, 0x103f57f8), 'command': (0x10247314, 0x102471d8),
    'key': (0x1024736e, 0x10247232), 'can': (0x1024737e, 0x10247242),
    'flags': (0x1024738a, 0x1024724e), 'check': (0x10247242, 0x10247106),
    'busy': (0x1024724c, 0x10247110), 'derived': (0x10247258, 0x1024711c),
    'permission': (0x10247268, 0x1024712c), 'allowed': (0x1024726e, 0x10247132),
    'condition': (0x1024727e, 0x10247142), 'result': (0x10247284, 0x10247148),
}


BRANCH_SITES = {
    # Before the snapshot byte loads, admission format tests and mask materialization.
    'depth_message': (0x1045b19a, 0x1045a2c6), 'log_message': (0x1045b1a2, 0x1045a2ce),
    'hlg_message': (0x1045b1aa, 0x1045a2d6), 'depth_bit': (0x1045c174, 0x1045b2a0),
    'log_bit': (0x1045c17c, 0x1045b2a8), 'hlg_bit': (0x1045c184, 0x1045b2b0),
    'tone_check': (0x10459bb2, 0x10458cde), 'log_mask': (0x10459bc6, 0x10458cf2),
    'hlg_mask': (0x10459bcc, 0x10458cf8), 'masked': (0x10459bd4, 0x10458d00),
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

                if '0x168c' in state:
                    state['snapshot_tone'] = list(bytes(cpu.read_memory(snapshot+0x3d, 3)))

                def reg(num):
                    return int(gdb.parse_and_eval('$r%d' % num)) & 0xffffffff

                if self.tag.endswith('_message'):
                    state['message'] = [mem(r0+i) for i in (0, 4, 8, 12)]
                    state['base'] = reg(8)
                elif self.tag.endswith('_bit'):
                    state['prefix'] = reg(4)
                elif self.tag in ('commit', 'inhibit', 'tested', 'tone_check', 'masked', 'log_mask', 'hlg_mask'):
                    state['dest'] = reg(9)
                    state['pair'] = [reg(4), reg(5)]
                    state['source'] = reg(7)
                    state['mode'] = reg(8)
                    state['words'] = [mem(reg(7)+k) for k in range(0, 0xcc, 4)]
                elif self.tag == 'pool':
                    frame = reg(4)
                    state['mode'] = mem(frame+0xd, 1)
                    state['video'] = list(bytes(cpu.read_memory(mem(frame+0x144)+0x4d4, 3)))
                    if 'w8_gate' in sites:
                        state['cfg'] = mem(frame+0x144)
                elif self.tag == 'w8_gate':
                    cfg = reg(5)
                    state['cfg'] = cfg
                    state['slot'] = reg(4)
                    state['mode'] = reg(10)
                    state['path'] = mem(cfg+4)
                    state['flags'] = mem(cfg+0xac, 1)
                    state['depth'] = mem(cfg+0x46c, 1)
                    state['video'] = list(bytes(cpu.read_memory(cfg+0x4d4, 3)))
                elif self.tag == 'w8':
                    state['mode'] = reg(10)
                    state['slot'] = reg(4)
                    state['descriptor'] = bytes(cpu.read_memory(reg(4)+0x18, 28)).hex()
                elif self.tag == 'cached':
                    state['cache'] = [reg(4), mem(reg(4)), mem(reg(4)+4)]
                elif self.tag == 'notice':
                    state['dest'] = reg(8)+0x168
                elif self.tag in ('key', 'check'):
                    state['lr'] = int(gdb.parse_and_eval('$lr')) & 0xffffffff
                    if self.tag == 'key':
                        state['args'] = list(bytes(cpu.read_memory(state['r1'], 2)))
                elif self.tag in ('base', 'cta'):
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
    if observer not in ('stock', *DDC_OBSERVERS):
        raise ValueError('plain observation requires record medium and identical timed inputs')
    return medium


def host_status(config, case='record'):
    """Classify process evidence separately from guest output."""
    cases = ['defaults', case]
    barriers = config.get('qmp_barriers')
    exits = config.get('qemu_exit')
    if config.get('quit_resets') != []:
        return 'FAIL'
    if 'qmp_barriers' not in config:
        return 'FAIL' if 'qemu_exit' in config else 'BLOCKED'
    if barriers != [[name, 'paused'] for name in cases]:
        return 'FAIL'
    if 'qemu_exit' not in config:
        return 'BLOCKED'
    if exits == [[name, 0] for name in cases] and all(type(row[1]) is int for row in exits):
        return 'PASS'
    return 'FAIL'


class ProcessWitness:
    """Observe the driver-owned QEMU exit, not the status of an unrelated subprocess."""
    def __init__(self, module):
        self.module = module
        self.guests = []

    def __getattr__(self, name):
        return getattr(self.module, name)

    def Popen(self, cmd, *args, **kwargs):
        process = self.module.Popen(cmd, *args, **kwargs)
        if isinstance(cmd, list) and '-qmp' in cmd:
            self.guests.append(process)
        return process

    def exit_code(self):
        if len(self.guests) != 1 or self.guests[0].returncode is None:
            raise ValueError('missing QEMU process status')
        return self.guests[0].returncode


def launch(build, master, upstream, output, arm, medium, inputs, preflight=False, factory=None,
           observer='ddc', schedule='normal', end_at=34):
    case_name = observer_case(medium, observer)
    # Keep the original state probes for the one-variable W8 STOP controls.
    long_observer = observer in ('state', 'rec', 'decision', 'fields') and end_at == EXTENDED_ENDS.get(schedule, 48)
    if (schedule == 'live_color' or end_at == 36) and not (
            schedule == 'live_color' and end_at == 36 and observer == 'rec'):
        raise ValueError('live_color requires the 36 s REC observer')
    if schedule in LONG_KEYS and not long_observer:
        raise ValueError('late keys require their registered observation interval')
    delayed_state = long_observer or (schedule in ('half', 'stop_32', 'preview') and observer == 'state')
    if schedule != 'normal' and observer not in ('rec', 'decision') and not delayed_state:
        raise ValueError('schedule requires REC observer')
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
    if observer in ('path', 'fields', *STATE_OBSERVERS):
        sites.update({tag: pcs[index] for tag, pcs in PATH_SITES.items()})
    if observer in ('fields', *STATE_OBSERVERS):
        # PC immediately after the final store to R1+6; R0 and R1 are
        # still the original converter arguments. No injected return.
        sites.pop('convert')
        sites.update(fields=(0x10274b4a, 0x10274a0e)[index],
                     intent=(0x103ec07c, 0x103ed7a0)[index],
                     transition=(0x103ec0ac, 0x103ed7d0)[index])
        if observer in STATE_OBSERVERS:
            sites.pop('fields')  # no per-conversion stops
    if observer in ('geometry', 'layout'):
        sites.update({k: v[index] for k, v in W8_SITES.items()})
    if observer == 'layout':
        sites['w8_gate'] = W8_GATE[index]
    if observer in ('rec', 'decision'):
        cells['0x168c'] = full.CELLS[index][1]
        sites.update({k: v[index] for k, v in REC_SITES.items()})
        if observer == 'decision':
            sites.update({k: v[index] for k, v in BRANCH_SITES.items()})
    sink, snapshot = SINK[index], full.CELLS[index][2]
    script = inspect.getsource(observe_ddc) + f'\nobserve_ddc({sites!r}, {cells!r}, {sink}, {snapshot})\n'
    compile(script, 'ddc-gdb', 'exec')
    config = dict(build=build, case=case_name, observer=observer, pin=full.PIN, master=full.MASTERS[build], arm=arm,
                  medium=medium, settings=inputs, cells=cells, sites=sites if observer in DDC_OBSERVERS else {},
                  sink=sink, snapshot=snapshot)
    if preflight:
        if factory:
            config['journal'] = audit_journal(st, layout, image, factory, settings, inputs)
        return config
    if sys.platform != 'linux' or not os.getenv('QEMU'):
        raise ValueError('requires the isolated Linux runner and explicit QEMU path')
    config['binary'] = sha256(Path(os.environ['QEMU']).read_bytes()).hexdigest()

    if 'LAB_LANE' in os.environ:
        if os.environ['LAB_LANE'] != build.replace('C', '').replace('.', ''):
            raise ValueError('wrong lane probe build')
        config['lane'] = os.environ['LAB_LANE']

    def saved(*_):
        return drive, st, layout, settings, frames

    def media(case):
        card(case)
        # full.run restores the defaults script for every cold guest.
        if observer in DDC_OBSERVERS:
            drive.MASTER_GDB += '\n' + script

    # The pinned drive waits for VTIME-END before issuing quit. A reset
    # while reading JUST that reply must remain visible as a host failure;
    # let its finally block reap QEMU before reading the guest-created FAT.
    qmp = drive.qmp
    config['quit_resets'] = []

    def final_reply(channel, command, **options):
        # Opt-in host-only round trip after VTIME-END. Drain pending QMP
        # events before quit; never turn a failed quit into a successful one.
        if command == 'quit' and os.getenv('LAB_QMP_BARRIER') == '1':
            reply = qmp(channel, 'query-status').get('return', {})
            status = reply.get('status') if reply.get('running') is False else None
            config.setdefault('qmp_barriers', []).append([Path.cwd().name, status])
        try:
            answer = qmp(channel, command, **options)
            if command == 'quit' and 'return' not in answer:
                raise ValueError('QMP rejected quit')
            return answer
        except ConnectionResetError:
            if command != 'quit':
                raise
            config['quit_resets'].append(Path.cwd().name)

    main = drive.main
    if not long_observer and end_at not in (34, 36) and (end_at != 42 or observer != 'rec'):
        raise ValueError('unexpected observer or duration')
    bars = os.environ.get('LAB_BARS')
    if bars:
        if bars not in ('1', 'invert') or os.getenv('LAB_BYTES') != '1' or 'LAB_LATE_CLOCK' in os.environ:
            raise ValueError('use direct/inverse bars, byte observer and the original clock')
        config.update(bars=bars, dump_w1='LAB_W1' in os.environ)
    config['schedule'] = schedule

    def witnessed_main():
        if Path.cwd().name == case_name and (bars or observer in ('rec', 'decision')
                                              or (observer == 'stock' and os.getenv('LAB_PCM_LEDGER'))):
            # #59: fingerprint inputs BEFORE guest writes; never identify a run by its MOV alone.
            files = [Path('flash.img'), Path('../scene.bin'), Path('../defaults/factory.bin'),
                     *sorted(Path('exmcu').glob('*'))]
            if Path('card.img').exists():
                files.append(Path('card.img'))
            if end_at != 34:
                pos = sys.argv.index('--settle')+1
                if sys.argv[pos] != '24':
                    raise ValueError('unexpected driver settle interval')
                sys.argv[pos] = str(end_at-10)
                config['end_at'] = end_at
            config['initial'] = {str(f): checksum(f) for f in files if f.is_file()}
        if os.getenv('LAB_QMP_BARRIER') == '1':
            witness = ProcessWitness(drive.subprocess)
            with patch.object(drive, 'subprocess', witness):
                result = main()
            code = witness.exit_code()
            config.setdefault('qemu_exit', []).append([Path.cwd().name, code])
            return result
        return main()

    def checksum(f):
        h = sha256()
        with f.open('rb') as stream:
            for part in iter(lambda: stream.read(4 << 20), b''):
                h.update(part)
        return h.hexdigest()

    with patch.dict(full.KEYS, {case_name: SCHEDULES[schedule]}), patch.object(drive, 'main', witnessed_main), \
            patch.dict(os.environ, LAB_DDC=arm), patch.multiple(full, prepare=saved, card=media), \
            patch.object(drive, 'qmp', final_reply):
        full.run(build, master, upstream, output, [case_name])
    if 'initial' in config:
        case = output/case_name
        config['final'] = {f.name: checksum(f) for f in sorted(case.iterdir())
                           if f.suffix in ('.json', '.jsonl', '.MOV')}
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
        run.add_argument('--observer', choices=('stock', 'plain', *DDC_OBSERVERS), default='ddc')
        run.add_argument('--end-at', type=int, choices=(34, 36, 42, 48, *EXTENDED_ENDS.values()), default=34)
        run.add_argument('--schedule', choices=SCHEDULES, default='normal')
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
                        args.observer, args.schedule, args.end_at)
    print(json.dumps(result, sort_keys=True))
    if result.get('quit_resets'):
        raise SystemExit('host FAIL: QMP quit reset; check guest closure separately')
    if args.action == 'capture' and os.getenv('LAB_QMP_BARRIER') == '1':
        status = host_status(result, result['case'])
        if status != 'PASS':
            raise SystemExit(f'host {status}: check QMP barrier and QEMU exits separately from guest output')


if __name__ == '__main__':
    main()
