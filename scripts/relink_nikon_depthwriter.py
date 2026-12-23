"""Re-link the separate high-precision developer and route it to the diagnostic codec."""
from pathlib import Path
import shlex
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import relink_nikon_live as live
from relink_nikon_live import base, pre, sub

EXPECTED = '99a7aa1a3443b6f90436e1317ecc425b660f21ea85492abd9c62a013ef626ada'
SOURCE = 'c03a7ecbf03b88dfc1cdc4cc6e6209242efd305fe23d658acc6cd9ad928f5e8e'
DRIVER = 'b1585114ce40281102492048155d65c31a6edf285cee83dacf9586d1af4b9936'
DEPTH = br'''
extern int develop10_checked(const void *, const void *, void *);
static uint8_t words[2*(LY+LC)];
static void measure10(const char *event, int64_t ns, unsigned g)
{
    g_autofree char *hash = g_compute_checksum_for_data(G_CHECKSUM_SHA256, words, sizeof(words));
    fprintf(stderr, "D10 %s %lld %u %s\n", event, (long long)ns, g, hash);
}
'''


def args(command):
    parts = shlex.split(command)
    if parts[:3] == ['cc', '-o', 'qemu-system-arm']:
        parts.insert(3, str(base.OUT/'develop10.o'))
    return parts


def relink():
    with patch.object(base, 'relink'):
        live.relink()
    source = Path('/precision/develop10.c')
    base.pinned(source, SOURCE)
    base.pinned(source.with_name('nikon_precision10.c'), DRIVER)
    subprocess.run(['cc', '-std=c11', '-O2', '-fPIC', '-I../hw/arm', '-c', source,
                    '-o', base.OUT/'develop10.o'], check=True)
    iip = base.OUT/'hw/arm/expeed6_iip.c'
    data = sub(iip.read_bytes(), live.TAP, DEPTH+live.TAP)
    data = sub(data, b'    staged = g;', b'''    LOK(!develop10_checked(color, raw, words));
    measure10("stage", now, g);
    staged = g;''')
    iip.write_bytes(sub(data, b'    return parallel.frame;', b'''    measure10("take", now, staged);
    return words;'''))
    avc = base.OUT/'hw/arm/expeed6_h264.c'
    data = sub(avc.read_bytes(), b'g_bytes_new_static(nv12, 1920 * 1080 * 3 / 2)',
               b'g_bytes_new_static(nv12, 1920 * 1080 * 3)')
    avc.write_bytes(sub(data, b'"-pix_fmt", "nv12"', b'"-pix_fmt", "yuv420p10le"'))
    with patch.multiple(base, FILES=(*base.FILES, pre.series.live.MIPU, pre.HDMI),
                        EXPECTED=EXPECTED, shlex=SimpleNamespace(split=args)):
        base.relink()


if __name__ == '__main__':
    relink()
