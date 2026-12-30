"""Read-only supplement to the ledger for the AVC input and working pools."""
from pathlib import Path
import subprocess
from unittest.mock import patch

import build_nikon_fence as fence

# Runtime PCs, EG master at 10020000; not file offsets.
EXTRA = (
    ('lookup46', 0x1029a400, 0x1029a1d4),
    ('buffers46', 0x104a756a, 0x104a669a),
    ('pool46', 0x10309942, 0x1030910a),
    ('seed46', 0x102ccc4a, 0x102cc896),
    ('split46', 0x104884a0, 0x104875d0),
    ('store46', 0x1051f25c, 0x1051b900),
    ('setup46', 0x104a4cd0, 0x104a3e00),
    ('ctor46', 0x104be39a, 0x104ba8de),
    ('builder46', 0x104d9cc4, 0x104d63d4),
    ('config46', 0x104be748, 0x104bac8c),
    ('preset46', 0x10523e22, 0x105204c6),
)
WITNESS = r"""
    if ((a & ~UINT64_C(0xfff)) == 0x24070000) {
        fprintf(stderr, "AV46 %u %x %x %u\n", cpu, (unsigned)(uintptr_t)pc,
                (unsigned)a & 4095, 1u << qemu_plugin_mem_size_shift(info));
    }
"""


def source():
    with patch.object(fence, 'SITES', fence.SITES + EXTRA):
        text = fence.source()
    key = '    if (!cell(a)) {'
    if text.count(key) != 1:
        raise ValueError('unexpected ledger')
    return text.replace(key, WITNESS + key)


if __name__ == '__main__':
    out = Path('/out')
    src = out/'avc46.c'
    src.write_text(source())
    flags = subprocess.check_output(['pkg-config', '--cflags', '--libs', 'glib-2.0'], text=True).split()
    subprocess.run(['cc', '-Wall', '-Werror', '-fPIC', '-shared', '-O2', '-I/tools',
                    '-I/opt/qemu-9.1.0/include', str(src), '-o', str(out/'avc46.so'), *flags], check=True)
