"""Add read-only FE render parameters to the existing AVC-input observer."""
from pathlib import Path
from unittest.mock import patch

import relink_nikon_inputs as base

EXPECTED = '2915f58c949a06b5dd81a0ca62ccb74ef34a6e488bec1550b7abb70f8162c8e1'
MIPU = 'hw/arm/expeed6_mipu.c'
SOURCE = '0e7750ab376cd319db1203dcad1884ffca5d086121930de0c208f082af584570'
AFTER = b'    fe_render(&s_scene, &j, buf);\n'
OBSERVE = br'''    if (generation) {
        g_autofree char *compand = g_compute_checksum_for_data(G_CHECKSUM_SHA256,
                                                               (const uint8_t *)table, sizeof(table));
        fprintf(stderr, "LC fe %u %u %u %u %u %u %u %u %a %u %u %a %a %a %a %s %x %x %x %x\n",
                generation, j.in_w, j.in_h, j.out_w, j.out_h, j.depth, j.dpcm, j.pitch,
                j.exposure, FE_GET(fe, DGAIN1), FE_GET(fe, DGAIN2),
                j.dgain[0], j.dgain[1], j.dgain[2], j.dgain[3], compand,
                (unsigned)addr[0], (unsigned)addr[1], (unsigned)addr[2], (unsigned)addr[3]);
    }
'''


def relink():
    base.prepare()
    source = base.pinned(Path('..')/MIPU, SOURCE)
    if source.count(AFTER) != 1:
        raise ValueError('unexpected render site')
    (base.OUT/MIPU).write_bytes(source.replace(AFTER, AFTER+OBSERVE))
    with patch.multiple(base, FILES=(*base.FILES, MIPU), EXPECTED=EXPECTED):
        base.relink()


if __name__ == '__main__':
    relink()
