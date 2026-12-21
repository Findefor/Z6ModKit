"""Rebuild only the selected observer units against the read-only #66 Linux build."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shlex
import shutil
import subprocess


def relink(scope):
    out = Path('/out') / scope
    out.mkdir()  # never mix source variants or replace an accepted ELF
    units = ('hw/arm/expeed6_iip.c', 'hw/arm/expeed6_h264.c', 'hw/arm/expeed6_sio.c',
             'hw/arm/z6ii.c', 'hw/arm/z6ii_exmcu.c', 'target/arm/tcg/op_helper.c',
             'target/arm/tcg/translate.c')
    if scope in ('grid', 'waits', 'source', 'mask'):
        units += ('accel/tcg/tcg-accel-ops-rr.c',)
    for name in units:
        (out/name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(Path('..') / name, out/name)
    patches = ['hold-drain', 'hold-origin', 'exmcu-phase']
    if scope in ('depth', 'grid', 'waits', 'source', 'mask'):
        patches.append('exmcu-depth')
    if scope in ('grid', 'waits', 'source', 'mask'):
        patches.append('stage-grid')
    if scope in ('waits', 'source', 'mask'):
        patches.append('stage-waits')
    if scope in ('source', 'mask'):
        patches.append('ready-source')
    if scope == 'mask':
        patches.append('flag-result')
    for patch in patches:
        subprocess.run(['patch', '--batch', '-F0', '-p1', '-i', f'/patch/nikon-{patch}.patch'],
                       cwd=out, check=True)
    if sha256((out/units[0]).read_bytes()).hexdigest() != '68d08286c8cb0bfe50c2063ae2179d2184ab1974a999c061d910bd5513e37af4':
        raise ValueError('wrong parent IIP observer')
    commands = json.loads(Path('compile_commands.json').read_text())
    links = json.loads(subprocess.check_output(['ninja', '-t', 'compdb', '-x', 'c_LINKER_RSP']))
    link, = [row for row in links if row['output'] == 'qemu-system-arm']
    args = shlex.split(link['command'])
    if args[:3] != ['cc', '-o', 'qemu-system-arm']:
        raise ValueError('unexpected link command')
    args[2] = str(out/'qemu-system-arm')
    for unit in units:
        entry, = [row for row in commands if row['file'] == '../'+unit]
        obj = entry['output']
        flags = shlex.split(entry['command'])
        i = flags.index('-MD')
        if (flags[i:] != ['-MD', '-MQ', obj, '-MF', obj+'.d', '-o', obj, '-c', '../'+unit]
                or args.count(obj) != 1):
            raise ValueError('unexpected compile command or object')
        target = str(out/unit)+'.o'
        subprocess.run(flags[:i]+['-I../'+str(Path(unit).parent), '-o', target, '-c', str(out/unit)],
                       check=True)
        args[args.index(obj)] = target
    subprocess.run(args, check=True)
    print(scope, sha256(Path(args[2]).read_bytes()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scope', choices=('full', 'depth', 'grid', 'waits', 'source', 'mask'))
    relink(parser.parse_args().scope)
