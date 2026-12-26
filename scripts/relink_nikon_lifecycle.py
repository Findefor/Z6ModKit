"""One private reverse-HPD observer for sham, 22 s and 36 s. No guest changes."""
from unittest.mock import patch

import relink_nikon_reverse as reverse
from relink_nikon_reverse import base

EXPECTED = 'ed359ed1831477e93af4594c6526adaf9076607bc51c9f9d2d69ab08e2092238'
WINDOWS = br'''
            /* Read back the entire padded window at its last 32-bit store.
             * A hash identifies the resulting contents, not a transfer count. */
            if (o >= 0x3900 && o <= 0x42b8 && (o - 0x3900) % 416 == 408) {
                unsigned i = (o - 0x3900) / 416;
                const uint8_t *start = (const uint8_t *)s->regs[ch] + o - 408;
                g_autofree char *hash = g_compute_checksum_for_data(G_CHECKSUM_SHA256,
                                                                     start, 412);
                fprintf(stderr, "RGB33 %lld %d %u %u %s\n",
                        (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), ch, i, size, hash);
            }
'''


def relink():
    with patch.object(base, 'relink'):
        reverse.relink()
    hdmi = base.OUT / reverse.HDMI
    mip = base.OUT / reverse.series.live.MIPU
    timer = b'lab_edge, s), 36000);'
    store = b'            s->regs[ch][o / 4] = val;'
    if hdmi.read_bytes().count(timer) != 1 or mip.read_bytes().count(store) != 1:
        raise ValueError('unexpected measurement sites')
    hdmi.write_bytes(hdmi.read_bytes().replace(
        timer, b'lab_edge, s), getenv("LAB_EARLY_HPD") ? 22000 : 36000);'))
    mip.write_bytes(mip.read_bytes().replace(store, store + WINDOWS))
    with patch.multiple(base, FILES=(*base.FILES, reverse.series.live.MIPU, reverse.HDMI),
                        EXPECTED=EXPECTED):
        base.relink()


if __name__ == '__main__':
    relink()
