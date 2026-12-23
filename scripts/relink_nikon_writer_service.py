"""Inject an optional XQD interrupt delay in the pinned #101 drain ELF."""
from pathlib import Path
from unittest.mock import patch

from relink_nikon_drain import base, pre, relink as drain, replace_once

SOURCE = 'f459387eab06a72bf4bc4c47e886526fb5702272196f37fe3f7e94b669643443'
EXPECTED = '0290b27dc9ae01bef34b90304bc20c52088b6eb33f3de3410d689ddf040381d0'
TARGET = 'hw/arm/expeed6_pcie.c'


def relink():
    with patch.object(base, 'relink'):
        drain()
    data = base.pinned(Path('..')/TARGET, SOURCE)
    site = b'        timer_mod(h->msi_timer, qemu_clock_get_us(QEMU_CLOCK_VIRTUAL) + NPCIE_MSI_US);'
    data = replace_once(data, site, br"""        int64_t now = qemu_clock_get_us(QEMU_CLOCK_VIRTUAL);
        unsigned delay = NPCIE_MSI_US;
        if (now >= 40000000 && getenv("LAB_XQD_MS")) {
            const char *ms = getenv("LAB_XQD_MS");
            if (!strcmp(ms, "8")) {
                delay += 8000;
            } else if (strcmp(ms, "0")) {
                exit(1);
            }
            fprintf(stderr, "XQD wait %lld %u %u\n", (long long)now, h->msi_held, delay);
        }
        timer_mod(h->msi_timer, now + delay);""")
    site = b'    h->msi_held = 0;'
    data = replace_once(data, site, br"""    int64_t now = qemu_clock_get_us(QEMU_CLOCK_VIRTUAL);
    if (now >= 40000000 && getenv("LAB_XQD_MS")) {
        fprintf(stderr, "XQD done %lld %u\n", (long long)now, bits);
    }
""" + site)
    (base.OUT/TARGET).write_bytes(data)
    with patch.multiple(base, FILES=(*base.FILES, pre.series.live.MIPU, pre.HDMI, TARGET),
                        EXPECTED=EXPECTED):
        base.relink()


if __name__ == '__main__':
    relink()
