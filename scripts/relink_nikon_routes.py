"""Passive register/word witnesses on #113; only the synthetic sink varies."""
from pathlib import Path
import sys
from unittest.mock import patch

import relink_nikon_display as display

# Each new site uses the existing decision observer. Do not introduce guest stops.
EXTRA = (
    (0x10657c24, 0x10657cf6, 0x10657d1e, 0x10657d7c, 0x1063a336,
     0x103d8f9a, 0x103d8fa4, 0x103d8eac, 0x103d8eb0,
     0x1035514a, 0x103d9180, 0x103d9184, 0x103d91b2, 0x103d91b6, 0x10355a04,
     0x10315f70, 0x10315f96, 0x10315fb2, 0x10634e98, 0x10635176),
    (0x1065a974, 0x1065aa46, 0x1065aa6e, 0x1065aacc, 0x1063e85e,
     0x103d816a, 0x103d8174, 0x103d807c, 0x103d8080,
     0x1035420e, 0x103d8350, 0x103d8354, 0x103d8382, 0x103d8386, 0x10354ac8,
     0x103155fc, 0x10315622, 0x1031563e, 0x10639418, 0x106396fa),
)

# Additional passive sites for tracing the actual upstream component writer.
SOURCE = (
    (0x103d9528, 0x103d930a, 0x103d9424, 0x103d9428, 0x103d911c,
     0x104acc6a, 0x106360d4, 0x10634d8c, 0x10634d9e, 0x10634e18,
     0x10623508, 0x10639dd6, 0x10623440, 0x106238f0),
    (0x103d86f8, 0x103d84da, 0x103d85f4, 0x103d85f8, 0x103d82ec,
     0x106375b2, 0x1063a5fc, 0x1063930a, 0x1063931c, 0x10639396,
     0x106239b8, 0x1063e2fe),
)


# The probe captures only RAM sourced by the actual guest at the listed sites.
# At call/return, preserve the two words covering offsets 1a..1d (50a..50d).
def samples(source=False):
    watch = (
        ('r[1]+0x1a', 'r[1]+0x1a'), ('r[1]', 'r[0]'), ('r[5]+0x1a', 'r[4]+0x1a'),
        ('r[5]+0x174', 'r[4]+0x1a'), ('r[1]+0x1a', 'r[0]+0x1a'),
        ('r[5]+0x1a', 'r[5]+0x1a'), ('r[1]+0x1a', 'r[0]+0x1a'),
        ('r[5]+0x1a', 'r[5]+0x1a'), ('r[4]+0x50a', 'r[4]+0x50a'),
        ('r[7]+0x68c', 'r[4]+0x50a'), ('r[13]+0x1e', 'r[4]+0x50a'),
        ('r[13]+0x1e', 'r[4]+0x50a'),
    )
    cases = []
    for (a, b), (src, dst) in zip(zip(*[lane[6:18] for lane in EXTRA]), watch):
        cases.append(f'case {a:#x}: case {b:#x}: p={src}; q={dst}; break;')
    if source:
        cases.append("case 0x103d9428: case 0x103d85f8: p=q=r[5]+0x1a; break;")
    return ('''
        {
            uint32_t p, q;
            switch (site) {
            ''' + '\n            '.join(cases) + '''
            default: p=q=0; break;
            }
            if (site == 0x10634e98 || site == 0x10639418 ||
                site == 0x10635176 || site == 0x106396fa ||
                site == 0x10634902 || site == 0x10638e92 ||
                site == 0x10542a50 || site == 0x1053eed8) {
                uint32_t out = older ? 0xc181b21c : 0xc181b47c;
                fprintf(stderr, "DS39 %x %x %x %x %x %x %x %x %x %x %x\\n",
                        site, RD(older ? 0xc255e9b8 : 0xc2561664), RD(out), RD(out+4),
                        RD(out+28), RD(out+32), RD(out+36),
                        RD(older ? 0xc181c764 : 0xc181c9c4) & 255,
                        RD(older ? 0xc20cfe38 : 0xc20d2a78) & 255, RD(0xc1808910) & 255,
                        RD(older ? 0xc255e780 : 0xc256142c));
            }
            if (p && q) {
                fprintf(stderr, "RC39 %x %x %x %x %x\\n", site, p, RD(p), q, RD(q));
            }
        }
''').encode()


def header(vic):
    source = (Path('../hw/arm')/'nikon_edid.h').read_text()
    raw = bytearray(map(int, source.split('{')[1].split('}')[0].split(',')))
    if len(raw) != 256 or raw[132:134] != bytes([65, 34]) or vic not in (34, 32):
        raise ValueError('bad control')
    raw[133] = vic
    raw[-1] = -sum(raw[128:-1]) % 256
    return 'static const uint8_t nikon_edid[256] = {' + ','.join(map(str, raw)) + '};\n'


def build(mode):
    probe = display.cadence.probe
    stock = probe.instrument
    def instrument():
        stock()
        path = probe.base.OUT / probe.HDMI
        path.with_name('nikon_edid.h').write_text(header(32 if mode in ('32', 'source32') else 34))
    if mode == 'control':
        with patch.object(probe, 'instrument', instrument):
            display.relink()
        return
    points = tuple(a+b for a, b in zip(probe.POINTS, EXTRA))
    if mode in ('source', 'source32'):
        points = tuple(a+b for a, b in zip(points, SOURCE))
    extra = probe.edit(probe.sample(), b'        return;', samples(mode in ('source', 'source32'))+b'        return;')
    with patch.multiple(probe, POINTS=points, sample=lambda: extra, instrument=instrument), \
         patch.object(display, 'EXPECTED', HASH[mode]):
        display.relink()


HASH = {'source32': '3dcbf6711b67a14c1c8a18ab48f98cc55c6407c1246d79f46c8cde24bb31c333',
        '34': '7a06e677914f2a7cc119125ecfda708127cc0ad585b85d9ccff1b66989e9f395',
        '32': '94c7f13f453bcf1e67dc8d480bd1f9a9ee49a66378f6bc7c0a991970afd49958',
        'source': '30d08de33bed91e8c5a7d8076a51cd516e0982692f57844743047cf0ccce09fe'}
if __name__ == '__main__':
    build(sys.argv[1])
