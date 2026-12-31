"""Register operands, not an extra traversal of the IIP or guest memory."""
from pathlib import Path
import subprocess
from unittest.mock import patch

import build_nikon_avc46 as old

SITES = (
    ('clear47', 0x10309136, 0x103088fe),
    ('init47', 0x103086a2, 0x10307e6a),
    ('initB47', 0x10308bb4, 0x10308ac2),
    ('release47', 0x101170c4, 0x10117090),
    ('desc47', 0x10308eda, 0x103086a2),
    ('width47', 0x10308fa2, 0x1030876a),
    ('gate47', 0x102649d2, 0x10264896),
    ('port47', 0x10264c44, 0x10264b08),
    ('depth47', 0x10264b72, 0x10264a36),
    ('range47', 0x102ba644, 0x102ba290),
    ('side47', 0x10264dce, 0x10264c92),
    ('unit47', 0x102ba47e, 0x102ba0ca),
    ('slot47', 0x102bf7a4, 0x102bf3f0),
    ('bank47', 0x102bf070, 0x102becbc),
    ('open47', 0x105c1716, 0x105b7a86),
    ('write47', 0x105c181a, 0x105b7b8a),
    ('close47', 0x105c1748, 0x105b7ab8),
    ('drain47', 0x1044d916, 0x1044ca56),
    ('flush47', 0x105c13ce, 0x105b773e),
)
WATCH = r"""
    if (a >= 0x20102200 && a < 0x20102400) {
        fprintf(stderr, "R47 cpu %u %x %x %u\n", cpu, (unsigned)(uintptr_t)pc,
                (unsigned)a, 1u << qemu_plugin_mem_size_shift(info));
    }
"""


def source():
    with patch.object(old, 'EXTRA', old.EXTRA + SITES), patch.object(old, 'WITNESS', WATCH + old.WITNESS):
        return old.source()


if __name__ == '__main__':
    out = Path('/out')
    src = out/'route47.c'
    src.write_text(source())
    flags = subprocess.check_output(['pkg-config', '--cflags', '--libs', 'glib-2.0'], text=True).split()
    subprocess.run(['cc', '-Wall', '-Werror', '-fPIC', '-shared', '-O2', '-I/tools',
                    '-I/opt/qemu-9.1.0/include', str(src), '-o', str(out/'route47.so'), *flags], check=True)
