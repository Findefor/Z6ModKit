"""Private full-system replay. Requires pinned qemu-expeed, Linux and one stock master.

Run inside an isolated, networkless container. Each case boots a new machine,
never a snapshot of another case. Only the factory settings fixture is shared.
No host storage pass-through, guest method calls after power-on or lower OPEN.
"""
import argparse
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys

PIN = '663416a2eebf9ea67c6e4fd3bfe5e05606525975'
TOOLS = 'f3aa885eafe86857e2973849a5c16edecbe2134e52dca62f0336618a3361e925'
MASTERS = {
    'C1.70': 'bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4',
    'C1.62': 'cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b',
}
# The second column is a separate build, not a relocation of all sites.
PC = {
    'outer': (0x103f7d9a, 0x103e6202), 'expand': (0x1023fdac, 0x1023fc70),
    'append': (0x1023fdf8, 0x1023fcbc),
    'batch': (0x10289102, 0x10288f2c), 'rule': (0x1033aaba, 0x1033a146),
    'snapshot': (0x1045b17c, 0x1045a2a8), 'gate': (0x1045c158, 0x1045b284),
    'kind': (0x1049894a, 0x10497a7a), 'reply': (0x10509088, 0x1050572c),
    'space': (0x10477aba, 0x10476be6), 'slot': (0x10477af8, 0x10476c24),
    'request': (0x1045a618, 0x10459744), 'admit': (0x1045a69e, 0x104597ca),
    'start': (0x1045a89a, 0x104599c6), 'guard': (0x10488ca4, 0x10487dd4),
    'enqueue': (0x10488d0a, 0x10487e3a), 'stop': (0x1045b990, 0x1045aabc),
    'moov': (0x1053a050, 0x10536594), 'switch': (0x10469fb0, 0x104690dc),
    'fs_close': (0x104e1694, 0x104ddda4), 'join': (0x10468972, 0x10467a9e),
    'joined': (0x10469208, 0x10468334), 'close': (0x104738ec, 0x10472a18),
    'dispatch2': (0x103198be, 0x10318f4a),
}
CELLS = ((0xc253d804, 0xc253dab8, 0xc296e4c8), (0xc253ab5c, 0xc253ae10, 0xc296b808))
RECORD = 'v@20,r@25,r@28'
KEYS = dict(record=RECORD, absent=RECORD, unformatted=RECORD, full=RECORD,
            lever='v@20,v@25,v@29', still='', plain=RECORD)


# C1.70 only. Record the saved request and *separate* effective properties.
PROFILE_SITES = {'profile': 0x1035bebe, 'convert': 0x102747d0}
PROFILE_CASES = {'ordinary': 0, 'nlog_requested': 1}


def probes(sites, cells, ownership=None):
    """This function runs in the upstream GDB session. Only read state."""
    import gdb
    import json
    key, derived, snapshot = cells
    log = open('events.jsonl', 'w', buffering=1)

    def mem(address, size=4):
        return int.from_bytes(gdb.selected_inferior().read_memory(address, size), 'little')

    def reg(index):
        return int(gdb.parse_and_eval('$r%d' % index)) & 0xffffffff

    def emit(tag, *values):
        print(json.dumps([tag, *values]), file=log)

    def observe(tag):
        if 'profile' in sites and tag in ('profile', 'convert', 'admit', 'start', 'stop'):
            field = reg(1) if tag == 'profile' else mem(reg(0)+0x50, 2) if tag == 'convert' else 0
            emit('curve', tag, mem(0xc25730e8), mem(0xc253daa8), mem(0xc253db84), field)
            if tag in ('profile', 'convert'):
                return
        if tag in ('outer', 'batch'):
            for n in range(min(reg(2), 256)):
                if mem(reg(0)+4*n) == (3 if tag == 'outer' else 4):
                    emit(tag, n, reg(2), mem(reg(1)+4*n), reg(14))
        elif tag == 'expand':
            emit(tag, reg(0), reg(1))
        elif tag == 'append':
            emit(tag, reg(0), mem(reg(1)+0x7d4))
        elif tag == 'rule':
            emit(tag, *(mem(reg(1)+4*i) for i in range(8)))
        elif tag == 'snapshot':
            emit(tag, reg(0), reg(8), mem(key), mem(derived))
        elif tag == 'gate':
            emit(tag, reg(10), mem(snapshot+0x35, 1), mem(snapshot+0x18c, 1))
        elif tag == 'kind':
            emit(tag, reg(4))
        elif tag == 'reply':
            emit(tag, reg(7), reg(10))
        elif tag == 'space':
            emit(tag, reg(7), reg(0) | (reg(1) << 32))
        elif tag == 'slot':
            emit(tag, reg(7), reg(4), reg(9) | (reg(10) << 32))
        elif tag == 'request':
            emit(tag, reg(0), reg(14))
        elif tag == 'admit':
            emit(tag, mem(reg(6)), mem(reg(6)+4), mem(key), mem(derived),
                 mem(snapshot+0x35, 1), mem(snapshot+0x18c, 1),
                 mem(reg(4)+0x48, 1), mem(reg(4)+0x50, 8))
        elif tag == 'start':
            emit(tag, reg(7), mem(reg(7), 1))
        elif tag == 'guard':
            emit(tag, reg(0), reg(5))
        elif tag in ('enqueue', 'close', 'joined', 'stop', 'dispatch2'):
            emit(tag, reg(0))
            if tag == 'enqueue' and ownership:
                # Same stop after the stock queue call. Do not equate the
                # request pointer, its descriptor and the surface it names.
                ring, groups = ownership
                def words(p, n):
                    raw = bytes(gdb.selected_inferior().read_memory(p, n*4))
                    return [int.from_bytes(raw[i:i+4], 'little') for i in range(0, len(raw), 4)]
                desc, count, repeat = words(reg(8), 3)
                source = desc + 28*reg(6)
                emit('owner', reg(8), source, count, repeat, reg(6), reg(5),
                     words(source, 7), words(int(gdb.parse_and_eval('$sp')) & 0xffffffff, 8), words(ring, 152),
                     [words(groups + i*0x58, 11) for i in range(2)])
        else:
            emit(tag)

    class Probe(gdb.Breakpoint):
        def stop(self):
            try:
                observe(self.tag)
            except Exception as exc:
                emit('probe_error', self.tag, str(exc))
            return False

    class Change(gdb.Breakpoint):
        def stop(self):
            emit('key4', mem(key), reg(15), reg(0), reg(4))
            return False

    for tag, site in sites.items():
        hook = Probe('*%#x' % site, gdb.BP_HARDWARE_BREAKPOINT, internal=True)
        hook.tag = tag
    Change('*(unsigned int*)%#x' % key, gdb.BP_WATCHPOINT, wp_class=gdb.WP_WRITE, internal=True)


def scene(path):
    import numpy as np
    w, h = 6064, 4040
    x = np.arange(w)
    with path.open('xb') as f:
        f.write(b'NKSCENE1' + struct.pack('<II', w, h))
        for y in range(h):
            a = (x*8//w)*1024 + 1024 + ((y//400) % 2)*500 + (y % 2)*1200*(x % 2)
            f.write(a.astype('<u2').tobytes())


def prepare(tools, index, image):
    """Bind the upstream fixture builder to the correct per-build tables."""
    modules = ('make_flash_image param_flash synth_param_banks binstruct settings_region '
               'emu/drive_poweron emu/exmcu_replies emu/make_sd_image').split()
    launcher = (tools/'emu/run_emulator.sh').read_bytes()
    if hashlib.sha256(b''.join((tools/(p+'.py')).read_bytes() for p in modules)+launcher).hexdigest() != TOOLS:
        raise ValueError('unexpected upstream host tools, need '+PIN)
    sys.path[:0] = [str(tools), str(tools/'emu')]
    import param_flash as pf
    if index:
        pf.CRT_FILE, pf.HOLDERS_VA, pf.DESCS_VA = 0x23691d4, 0xc185e188, 0xc185e734
    import settings_region as st
    import drive_poweron as drive
    if index:
        st.RECORDS_VA, st.IMAGE_VA, st.STORE_VA = 0xc18734e8, 0xc255e838, 0xc253a000
        st.PAGES_VA, st.DESCS_VA = 0x118fe940, 0x118f3020
        drive.IDLE, drive.IDLE_REENTER, drive.DEVICE_STATE_OBJ = 0x10107040, 0x1010702c, 0xc1818980
        drive.MASTER_GDB = drive.MASTER_GDB.replace('0x10107070', '0x1010703c')
    if (struct.unpack_from('<II', image, drive.IDLE-4-0x10020000) != (0xe321f093, 0xe5958000)
            or struct.unpack_from('<I', image, 0x10204f64-0x10020000)[0] != drive.DEVICE_STATE_OBJ
            or [st.cell(image, k)[0] for k in (4, 0x168c)] != list(CELLS[index][:2])):
        raise ValueError('build mismatch at boot or property sites')
    st.records(image)  # all 94 records must tile this build's persistent image
    # Read the pinned launcher's existing default fixture and timed inputs as data.
    text = launcher.decode()
    clock = re.search(r'CLOCK_SETTINGS="([^"]+)"', text)[1]
    settings = clock + ' ' + re.search(r'\$CLOCK_SETTINGS ([^}]+)', text)[1]
    fixtures = [st.parse_setting(arg) for arg in settings.split()]
    frames = re.findall(r'--exmcu-frame "?([0-9][0-9a-fx.:=+]+)', text)
    if len(frames) != 7 or len(fixtures) != 16 or {key for key, _ in fixtures} & {3, 4, 0x168c, 0x1b0c}:
        raise ValueError('fixture drift')
    return drive, st, pf.Layout.from_image(image), fixtures, frames[1:]+frames[:1]


def card(case):
    import make_sd_image
    if case == 'absent':
        return
    path = Path('card.img').absolute()
    make_sd_image.build(str(path))
    if case == 'unformatted':
        with path.open('r+b') as f:
            f.write(bytes(512))  # erase MBR, keep identical size and device
    elif case == 'full':
        # The FAT and directory, not a substituted free-space result, enforce this limit.
        with open('filler', 'xb') as f:
            f.truncate(1017*1024*1024)
        subprocess.run(['mcopy', '-i', str(path)+'@@4194304', 'filler', '::/FILL.DAT'], check=True)
        Path('filler').unlink()
    os.environ['Z6II_XQD'] = str(path)


def run(build, master, upstream, output, cases):
    image = master.read_bytes()
    if hashlib.sha256(image).hexdigest() != MASTERS[build]:
        raise ValueError('wrong stock master')
    index = int(build == 'C1.62')
    if any(c in PROFILE_CASES for c in cases) and (index or not all(c in PROFILE_CASES for c in cases)):
        raise ValueError('use separate C1.70 runs for the saved-mode comparison')
    for key in list(os.environ):
        if key.startswith(('Z6II_', 'EXPEED_', 'EMU_')):
            del os.environ[key]
    drive, st, layout, settings, frames = prepare(upstream/'scripts', index, image)
    import exmcu_replies
    import make_flash_image
    import synth_param_banks
    if len(set(cases)) != len(cases):
        raise ValueError('duplicate cases')
    output.mkdir()
    scene(output/'scene.bin')
    os.environ.update(EXPEED_SCENE=str(output/'scene.bin'), Z6II_SENSOR_EXPOSURE='0.01,100',
                      EXPEED_IIP_PIXELS='1')
    original = drive.MASTER_GDB
    sites = {k: v[index] for k, v in PC.items()}
    if cases[0] in PROFILE_CASES:
        if [st.cell(image, key)[0] for key in (0x126e, 0x1688, 0x16bf)] != [
                0xc25730e8, 0xc253daa8, 0xc253db84]:
            raise ValueError('unexpected saved/effective property cells')
        sites.update(PROFILE_SITES)
    for case in ['defaults', *cases]:
        dest = output/case
        dest.mkdir()
        os.chdir(dest)
        print('Case:', build, case, flush=True)
        drive.MASTER_GDB = original
        os.environ.pop('Z6II_XQD', None)
        flags = ['0x39=01']
        flash = synth_param_banks.flash(layout)
        args = ['drive_poweron.py', '--vtime', '3']
        if case == 'defaults':
            args.extend(['--settle', '12', '--snap', f'20:{st.STORE_VA:#x}:0x6c000:factory.bin'])
        else:
            flags.append('0x0f=03')
            factory = (output/'defaults/factory.bin').read_bytes()
            extra = [(0x126e, PROFILE_CASES[case])] if case in PROFILE_CASES else []
            keys = RECORD if extra else KEYS[case]
            for a, contents in st.journal(layout, image, factory, settings+extra).items():
                flash.put_bank(a, contents)
            card(case)
            os.environ.update(EXPEED_H264='fe', EXPEED_H264_ENCODE='1', Z6II_KEYS=keys)
            args.extend(['--settle', '24'])
            if case != 'plain':
                owner = None
                if os.getenv('LAB_OWNER') == '1':
                    owner = ((0xc1d41ca8, 0xc1d4dfdc), (0xc1d3f228, 0xc1d4b55c))[index]
                drive.MASTER_GDB += '\n'+inspect.getsource(probes)+f'\nprobes({sites!r}, {CELLS[index]!r}, {owner!r})\n'
        make_flash_image.assemble('flash.img', image, flash.images())
        with open('flash.img', 'rb') as f:
            f.seek(0x20000)
            if f.read(len(image)) != image:
                raise ValueError('master bytes changed')
        exmcu_replies.write_reply_dir('exmcu', flags)
        os.environ.update(Z6II_FLASH=str(dest/'flash.img'), Z6II_EXMCU_REPLY_DIR=str(dest/'exmcu'))
        for frame in frames:
            args.extend(['--exmcu-frame', frame])
        for flag in flags:
            args.extend(['--status-field', flag])
        sys.argv = args
        if drive.main():
            raise RuntimeError(case)
        if case not in ('defaults', 'absent'):
            source = 'card.img@@4194304'
            listing = subprocess.check_output(['mdir', '-i', source, '-b', '-/', '::'], text=True)
            for entry in listing.splitlines():
                if entry.upper().endswith('.MOV'):
                    subprocess.run(['mcopy', '-n', '-i', source, entry, '.'], check=True)
        if case != 'defaults':
            events = [] if case == 'plain' else [json.loads(s) for s in Path('events.jsonl').read_text().splitlines()]
            result = dict(build=build, master=MASTERS[build], pin=PIN, case=case, keys=keys,
                          events=events, files=[[p.name, p.stat().st_size] for p in sorted(dest.glob('*.MOV'))])
            Path('run.json').write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=MASTERS)
    for name in ('master', 'upstream', 'output'):
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    parser.add_argument('cases', choices=[*KEYS, *PROFILE_CASES], nargs='+')
    opts = parser.parse_args()
    run(opts.build, opts.master, opts.upstream, opts.output, opts.cases)
