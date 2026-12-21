"""Re-link three observer objects in the private, pinned Linux build (no guest)."""
from hashlib import sha256
import json
from pathlib import Path
import shlex
import shutil
import subprocess


OUT = Path('/out')
CONTROL = 'e5544d171e522f6a27751c879c17253cf46c3adaa51108aaaee1dcbf15c92760'
EXPECTED = 'f71d53cc78dea91e132f5a2928911177c25816ce8355f1ba5888bebcac48ba61'
FILES = ('hw/arm/expeed6_iip.c', 'hw/arm/expeed6_h264.c', 'accel/tcg/cputlb.c')


def pinned(path, digest):
    data = Path(path).read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f'not the pinned {path}')
    return data


def prepare():
    pinned('qemu-system-arm', CONTROL)
    if any(OUT.iterdir()):
        raise ValueError('use a fresh /out (not the control or a guest directory)')
    for name in (*FILES, 'accel/tcg/trace.h'):
        (OUT/name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path('..')/name, OUT/name)
    owner = pinned('/owner/nikon-owner.patch', 'c1617d710bf532adca8f491799bc1505a8fa6582e02657c897de20709a518e59')
    pc = pinned('/owner/nikon-row-store-pc.patch', '30a431944f47e0d909015d0d1e9a883d1815729e150a39edb2815beb84f907f9')
    tap = pinned('/patch/nikon-avc-inputs.patch', '1476e66f2acf8378297bd3f4e93bd345c5c26491bcc4b8604c7d07dc87f27b4b')
    # #78 inserts LN between this store and the original channel loop.
    # Change trailing patch context only; reuse the #62 observer verbatim.
    a = owner.index(b'         for (int ch', owner.index(b'@@ -405'))
    b = owner.index(b'--- a/hw/arm/expeed6_h264.c')
    context = b'''         if (off == 0x2c && val == 8 && getenv("LAB_LANE")) {
             fprintf(stderr, "LN bus %lld", (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
'''
    for patch in (owner[:a]+context+owner[b:], pc, tap):
        subprocess.run(['patch', '-p1', '-F0'], cwd=OUT, input=patch, check=True)


def relink():
    commands = json.loads(Path('compile_commands.json').read_text())
    links = json.loads(subprocess.check_output(['ninja', '-t', 'compdb', '-x', 'c_LINKER_RSP']))
    link, = [c for c in links if c['output'] == 'qemu-system-arm']
    args = shlex.split(link['command'])
    if args[:3] != ['cc', '-o', 'qemu-system-arm']:
        raise ValueError('unexpected linker')
    args[2] = str(OUT/'qemu-system-arm')
    for name in FILES:
        comp, = [c for c in commands if c['file'] == '../'+name and c['output'] in args
                 and 'arm-softmmu' in c['output']]
        obj = comp['output']
        cc = shlex.split(comp['command'])
        dst = str(OUT/(Path(name).name+'.o'))
        if args.count(obj) != 1 or '-o' in cc[:cc.index('-MD')]:
            raise ValueError('ambiguous build command')
        subprocess.run(cc[:cc.index('-MD')]+['-I../'+str(Path(name).parent), '-o', dst,
                                            '-c', str(OUT/name)], check=True)
        args[args.index(obj)] = dst
    subprocess.run(args, check=True)
    pinned(args[2], EXPECTED)
    print(EXPECTED)


if __name__ == '__main__':
    prepare()
    relink()
