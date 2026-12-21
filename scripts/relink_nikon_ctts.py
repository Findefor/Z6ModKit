"""Extend the pinned #83 relinker, preserving its unmodified three input taps."""
import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess

PINS = {
    'memory': '773ce333406f02a99cae621a815163bdfbb7864ea54f0069fac7b520e2df3697',
    'origin': '24141282c3c27ec2728242c30186669de27b813060306697c0587a93582fec30',
    'sample': 'f51f46c7ab994b3e1a29e39f9cce5a929fdd5fd18fb53198369062e24d0cf888',
}


if __name__ == '__main__':
    import relink_nikon_inputs as parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scope', choices=PINS)
    scope = parser.parse_args().scope
    if sha256(Path(parent.__file__).read_bytes()).hexdigest() != (
            'c34b8f863ae045e9fc5a96c033b4560196de8666aa3cff76522903f9d5264745'):
        raise ValueError('wrong #83 relinker')
    parent.FILES += ('target/arm/tcg/op_helper.c',)
    if scope in ('origin', 'memory'):
        parent.FILES += ('target/arm/tcg/translate.c',)
    if scope == 'memory':
        parent.FILES += ('hw/arm/z6ii.c', 'accel/tcg/cpu-exec.c', 'system/physmem.c',
                         'hw/arm/expeed6_idmac.c', 'hw/arm/expeed6_hdmac.c', 'hw/arm/expeed6_xdmac.c')
    parent.EXPECTED = PINS[scope]
    parent.prepare()
    if scope == 'memory':
        shutil.copyfile('../system/trace.h', parent.OUT/'system/trace.h')
    for layer in (('origin', 'memory') if scope == 'memory' else (scope,)):
        patch = Path(__file__).resolve().parents[1]/f'patches/nikon-ctts-{layer}.patch'
        subprocess.run(['patch', '-p1', '-F0'], cwd=parent.OUT, input=patch.read_bytes(), check=True)
    parent.relink()
