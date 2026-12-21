"""Extend #96's read-only LC sensor, row journal and W1 samples to a series."""
from pathlib import Path
from unittest.mock import patch

import relink_nikon_live_color as live
from relink_nikon_live_color import base

EXPECTED = '2da741f6f80bb5a43711c01e3c52b9fe3dae239902c7126816cf2e47bb7c9c8a'


def relink():
    base.prepare()
    mip = live.MIPU
    data = base.pinned(Path('..')/mip, live.SOURCE)
    if data.count(live.AFTER) != 1:
        raise ValueError('unexpected FE render')
    data = data.replace(live.AFTER, live.AFTER+live.OBSERVE)
    i = data.index(b'                    if (getenv("LAB_FIXTURE") && (g == 48')
    j = data.index(b'                    g_clear_pointer(&fe_bytes.copy', i)
    # The independent sensor/developer replay must reproduce the three
    # original PX/VF digests. Retain registers, not redundant scene copies.
    (base.OUT/mip).write_bytes(data[:i] + br'''                    if (getenv("LAB_FIXTURE") && g <= 128) {
                        g_autofree char *path = g_strdup_printf("/out/regs-%u.bin", g);
                        if (g_file_test(path, G_FILE_TEST_EXISTS) ||
                            !g_file_set_contents(path, (const char *)s->regs[ch], MIPU_REGS, NULL)) {
                            error_report("incomplete register series");
                            exit(1);
                        }
                    }
''' + data[j:])
    iip = base.OUT/'hw/arm/expeed6_iip.c'
    data = iip.read_bytes()
    i = data.index(b'    switch (d) {', data.index(b'static bool px_selected('))
    j = data.index(b'\n}', i)
    iip.write_bytes(data[:i]+b'    return d >= 4 && d <= 131;'+data[j:])
    with patch.multiple(base, FILES=(*base.FILES, mip), EXPECTED=EXPECTED):
        base.relink()


if __name__ == '__main__':
    relink()
